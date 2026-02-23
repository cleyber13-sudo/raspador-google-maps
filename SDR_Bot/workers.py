"""Worker de background para processar tarefas de scraping e enriquecimento."""

import os
import re
import time
import functools

# Fix #16: importações movidas para o topo (eram importações tardias dentro de funções)
from utils import normalize_lead
import supabase_client as supa
import database as db
from main import GoogleMapsScraper
from enrichment import (
    enrich_leads,
    discover_instagram,
    _try_discover_instagram_from_website,
    _try_discover_instagram_from_google,
    process_instagram_contact,
    _build_enrich_prompt,
    _call_openai,
)
from social_scraper import SocialScraper

print = functools.partial(print, flush=True)


def is_valid_contact(lead: dict) -> bool:
    """Valida se o lead possui um telefone válido."""
    phone = str(lead.get('telefone', '')).strip()
    return phone not in ("Não identificado", "None", "", "null")


def run_scraper_task(task_id: int, payload: dict, extraction_status: dict):
    """Executa uma tarefa de scraping do Google Maps."""
    nicho = payload.get('nicho')
    cidade_input = payload.get('cidade')
    bairros_input = payload.get('bairros', '')
    estado = payload.get('estado')
    volume = payload.get('volume', 20)
    delay = payload.get('delay', 2.0)
    modo_rapido = payload.get('modo_rapido', True)

    try:
        extraction_status["running"] = True
        cidades = [c.strip() for c in cidade_input.split(',') if c.strip()]
        bairros_raw = [b.strip() for b in bairros_input.split(',') if b.strip()]
        bairros = bairros_raw if bairros_raw else [""] # Pelo menos 1 iteração vazia se não houver bairros

        all_results = []
        total_steps = len(cidades) * len(bairros)
        current_step = 0

        for cidade in cidades:
            for bairro in bairros:
                current_step += 1
                
                if bairro:
                    city_prefix = f"[{current_step}/{total_steps}] {bairro}, {cidade}: "
                    query = f"{nicho} em {bairro}, {cidade} {estado}"
                else:
                    city_prefix = f"[{current_step}/{total_steps}] {cidade}: "
                    query = f"{nicho} em {cidade} {estado}"
                    
                bot = GoogleMapsScraper(nicho=nicho, cidade=cidade, estado=estado, headless=True)

                def scroll_cb(curr, tot):
                    base_p = ((current_step - 1) / total_steps) * 100
                    step_p = ((curr / tot) * 20) / total_steps
                    p = min(99, base_p + step_p)
                    msg = f"{city_prefix}Fase 1/3: Varredura ({int((curr / tot) * 100)}%)"
                    db.update_task(task_id, progress=int(p), status_message=msg)
                    extraction_status.update({"progress": int(p), "status_message": msg})

                def extract_cb(curr, tot):
                    base_p = ((current_step - 1) / total_steps) * 100
                    step_p = (20 + ((curr / tot) * 80)) / total_steps
                    p = min(99, base_p + step_p)
                    msg = f"{city_prefix}Fase 2/3: Extração ({curr}/{tot})"
                    db.update_task(task_id, progress=int(p), status_message=msg)
                    extraction_status.update({"progress": int(p), "status_message": msg})

                results = bot.run(
                    query,
                    scroll_times=max(5, volume // 5),
                    scroll_delay=delay,
                max_leads=volume,
                modo_rapido=modo_rapido,
                progress_callback=scroll_cb,
                extraction_callback=extract_cb
            )
                if results:
                    new_leads = [normalize_lead(res_lead) for res_lead in results]
                    all_results.extend(new_leads)
                    print(f"{city_prefix}Concluída com {len(new_leads)} leads novos. "
                          f"Total acumulado: {len(all_results)}")

        if all_results:
            valid_results = [lead for lead in all_results if is_valid_contact(lead)]
            if valid_results:
                supa.insert("leads", valid_results, upsert=True)
                print(f"Inseridos {len(valid_results)} leads válidos no Supabase.")
            else:
                print("Nenhum lead com telefone encontrado para inserir nesta etapa.")

        db.update_task(task_id, status='completed', progress=100,
                       status_message="Concluído!", results=all_results)

    except Exception as e:
        db.handle_task_failure(task_id, str(e))  # Fix #7
    finally:
        extraction_status["running"] = False


def run_fullflow_task(task_id: int, payload: dict, extraction_status: dict):
    """Executa o fluxo completo: Varredura → Instagram → IA Enriquecer."""
    try:
        # === FASE 1: Varredura ===
        db.update_task(task_id, status_message="[1/3] Iniciando varredura...")
        run_scraper_task(task_id, payload, extraction_status)

        task_data = db.get_task(task_id)
        if not task_data or task_data.get('status') == 'failed':
            return

        scraped_leads = task_data.get('results', [])
        if not scraped_leads:
            db.update_task(task_id, status='completed', progress=100,
                           status_message="Varredura não encontrou leads.", results=[])
            return

        # === FASE 2: Buscar Instagram ===
        db.update_task(task_id, status='running', progress=40,
                       status_message=f"[2/3] Buscando Instagram em {len(scraped_leads)} leads...")

        ig_user_env = os.getenv("INSTAGRAM_USER")
        ig_pw_env = os.getenv("INSTAGRAM_PW")
        s_scraper = SocialScraper(headless=True, user=ig_user_env, password=ig_pw_env)

        for idx, lead in enumerate(scraped_leads):
            lead = normalize_lead(lead)
            pct = 40 + int(((idx + 1) / len(scraped_leads)) * 20)
            db.update_task(task_id, progress=pct,
                           status_message=f"[2/3] Instagram ({idx + 1}/{len(scraped_leads)})...")
            _try_discover_instagram_from_website(lead)
            _try_discover_instagram_from_google(lead)
            process_instagram_contact(lead, s_scraper)
            
            if is_valid_contact(lead):
                supa.insert("leads", [lead], upsert=True)
                
            scraped_leads[idx] = lead
            time.sleep(1)

        s_scraper.close()

        # === FASE 3: IA Enriquecer ===
        db.update_task(task_id, status='running', progress=65,
                       status_message=f"[3/3] Enriquecendo {len(scraped_leads)} leads com IA...")

        batch_size = 5
        enriched_results = []
        leads_to_enrich = [
            l for l in scraped_leads
            if not l.get('decisor') or l.get('decisor') == 'Não identificado'
            or not l.get('dores') or len(l.get('dores', [])) == 0
        ]

        for i in range(0, len(leads_to_enrich), batch_size):
            batch = leads_to_enrich[i:i + batch_size]
            pct = 65 + int(((i + batch_size) / max(len(leads_to_enrich), 1)) * 35)
            db.update_task(task_id, progress=min(pct, 99),
                           status_message=f"[3/3] IA lote {i // batch_size + 1}...")

            prompt = _build_enrich_prompt(batch)
            batch_data = _call_openai(prompt)

            if batch_data:
                for enriched_lead in batch_data:
                    e_nome = str(enriched_lead.get('empresa', '')).lower().strip()
                    original_lead = next(
                        (l for l in batch
                         if str(l.get('empresa') or l.get('Empresa', '')).lower().strip() == e_nome),
                        {}
                    )
                    merged = normalize_lead({**original_lead, **enriched_lead})
                    enriched_results.append(merged)
                    
                    if is_valid_contact(merged):
                        supa.insert("leads", [merged], upsert=True)

        db.update_task(task_id, status='completed', progress=100,
                       status_message="Fluxo completo concluído!",
                       results=enriched_results or scraped_leads)

    except Exception as e:
        db.handle_task_failure(task_id, str(e))  # Fix #7
    finally:
        extraction_status["running"] = False


def worker_loop(extraction_status: dict):
    """Loop infinito que processa tarefas da fila."""
    print("DEBUG: Worker de background iniciado.")
    while True:
        try:
            task = db.get_pending_task()
            if task:
                task_id = task['id']
                t_type = task['type']
                payload = task['payload']
                db.update_task(task_id, status='running', status_message='Iniciando...')

                if t_type == 'scrape':
                    run_scraper_task(task_id, payload, extraction_status)
                elif t_type == 'enrich':
                    enrich_leads(task_id, payload)
                elif t_type == 'instagram':
                    discover_instagram(task_id, payload)
                elif t_type == 'fullflow':
                    run_fullflow_task(task_id, payload, extraction_status)

            time.sleep(2)
        except Exception as e:
            print(f"ERRO no worker_loop: {e}")
            time.sleep(5)
