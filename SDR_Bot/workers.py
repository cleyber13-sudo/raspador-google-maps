"""Worker de background para processar tarefas de scraping e enriquecimento."""

import time
import functools

# Fix #16: importações movidas para o topo (eram importações tardias dentro de funções)
from utils import normalize_lead, is_valid_phone
import supabase_client as supa
import database as db
from main import GoogleMapsScraper
from enrichment import (
    completion_message,
    discover_instagram,
    enrich_leads,
    enrich_with_ai,
    find_instagram,
)

print = functools.partial(print, flush=True)


def _scrape(task_id: int, payload: dict, extraction_status: dict,
            progress_span: int = 100) -> tuple[list, int]:
    """Varre o Maps e salva. Retorna os leads e quantos com telefone não foram salvos.

    Não encerra a tarefa e deixa os erros subirem: quem chama decide. `progress_span`
    é a fatia da barra de progresso que cabe à varredura.
    """
    nicho = payload.get('nicho')
    estado = payload.get('estado')
    volume = payload.get('volume', 20)

    cidades = [c.strip() for c in payload.get('cidade').split(',') if c.strip()]
    # Pelo menos 1 iteração vazia se não houver bairros
    bairros = [b.strip() for b in (payload.get('bairros') or '').split(',') if b.strip()] or [""]
    buscas = [(cidade, bairro) for cidade in cidades for bairro in bairros]
    all_results = []

    for step, (cidade, bairro) in enumerate(buscas):
        local = f"{bairro}, {cidade}" if bairro else cidade
        prefix = f"[{step + 1}/{len(buscas)}] {local}: "

        def report(fraction, msg):
            p = min(progress_span - 1, int((step + min(fraction, 1)) / len(buscas) * progress_span))
            db.update_task(task_id, progress=p, status_message=prefix + msg)
            extraction_status.update({"progress": p, "status_message": prefix + msg})

        bot = GoogleMapsScraper(nicho=nicho, cidade=cidade, estado=estado, headless=True)
        results = bot.run(
            f"{nicho} em {local} {estado}",
            scroll_times=max(5, volume // 5),
            scroll_delay=payload.get('delay', 2.0),
            max_leads=volume,
            modo_rapido=payload.get('modo_rapido', True),
            progress_callback=lambda curr, tot: report(
                curr / tot * 0.2, f"Fase 1/3: Varredura ({int(curr / tot * 100)}%)"),
            extraction_callback=lambda curr, tot: report(
                0.2 + curr / tot * 0.8, f"Fase 2/3: Extração ({curr}/{tot})"),
        )
        all_results.extend(normalize_lead(lead) for lead in results or [])
        print(f"{prefix}Concluída. Total acumulado: {len(all_results)}")

    with_phone = {l['telefone'] for l in all_results if is_valid_phone(l['telefone'])}
    unsaved = len(with_phone) - supa.upsert_leads(all_results) if with_phone else 0
    return all_results, unsaved


def run_scraper_task(task_id: int, payload: dict, extraction_status: dict):
    """Executa uma tarefa de scraping do Google Maps."""
    try:
        extraction_status["running"] = True
        results, unsaved = _scrape(task_id, payload, extraction_status)
        msg = "Concluído!"
        if unsaved:
            msg += f" Atenção: {unsaved} lead(s) não foram salvos no banco."
        db.update_task(task_id, status='completed', progress=100,
                       status_message=msg, results=results)
    except Exception as e:
        db.handle_task_failure(task_id, str(e))  # Fix #7
    finally:
        extraction_status["running"] = False


def run_fullflow_task(task_id: int, payload: dict, extraction_status: dict):
    """Executa o fluxo completo: Varredura → Instagram → IA Enriquecer.

    A tarefa só vira 'completed' no fim; qualquer falha vai para nova tentativa.
    """
    try:
        extraction_status["running"] = True
        db.update_task(task_id, status_message="[1/3] Iniciando varredura...")
        leads, _ = _scrape(task_id, payload, extraction_status, progress_span=40)
        if not leads:
            db.update_task(task_id, status='completed', progress=100,
                           status_message="Varredura não encontrou leads.", results=[])
            return

        leads = find_instagram(leads, lambda done, n: db.update_task(
            task_id, progress=40 + int(done * 25),
            status_message=f"[2/3] Instagram ({n}/{len(leads)})..."))

        leads, missed = enrich_with_ai(leads, lambda done, n: db.update_task(
            task_id, progress=65 + int(done * 35),
            status_message=f"[3/3] IA lote {n}..."))

        db.update_task(task_id, status='completed', progress=100, results=leads,
                       status_message=completion_message("Fluxo completo concluído!", missed))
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
