"""Worker de background: tira tarefas da fila, executa e registra o resultado."""

import functools
import time

import database as db
import supabase_client as supa
from enrichment import enrich_with_ai, find_contacts
from main import GoogleMapsScraper, MapsPageError
from public_data import list_bairros
from utils import is_valid_phone, normalize_lead

print = functools.partial(print, flush=True)

_MAX_FAILURES_IN_A_ROW = 3


def _split(text) -> list[str]:
    return [t.strip() for t in (text or '').split(',') if t.strip()]


def _scrape(task_id: int, payload: dict, collected: list, progress_span: int = 100,
            detailed: bool = False) -> list[str]:
    """Varre o Maps, salvando a cada busca, e acrescenta os leads em `collected`.

    Retorna avisos para o usuário. `progress_span` é a fatia da barra que cabe à varredura.
    """
    nicho, estado = payload.get('nicho') or '', payload.get('estado') or ''
    volume = max(1, int(payload.get('volume') or 20))
    modo_rapido = payload.get('modo_rapido', True) and not detailed
    auto = payload.get('bairros_auto') and not _split(payload.get('bairros'))
    cidades = _split(payload.get('cidade'))
    if not cidades or not nicho.strip():
        raise ValueError("Informe o nicho e pelo menos uma cidade.")

    seen, warnings = set(), []
    failures, in_a_row, unsaved, without_phone, closed = 0, 0, 0, 0, 0

    with GoogleMapsScraper() as bot:
        for city_idx, cidade in enumerate(cidades):
            if auto:
                db.report_progress(task_id, city_idx / len(cidades) * progress_span,
                                   f"Buscando a lista de bairros de {cidade}...")
                bairros = list_bairros(cidade, estado)
                if not bairros:
                    bairros = ("",)
                    warnings.append(f"O IBGE não tem a lista de bairros de {cidade}; busquei a cidade toda.")
            else:
                bairros = _split(payload.get('bairros')) or [""]
            city_total = 0

            for idx, bairro in enumerate(bairros):
                # Na divisão automática o volume é da cidade; na manual, de cada bairro
                wanted = volume - city_total if auto else volume
                if wanted <= 0:
                    break
                local = f"{bairro}, {cidade}" if bairro else cidade

                def report(fraction, message):
                    part = city_total / volume if auto else (idx + fraction) / len(bairros)
                    db.report_progress(task_id, (city_idx + min(part, 1)) / len(cidades) * progress_span,
                                       f"{local}: {message} ({len(collected)} leads até agora)")

                try:
                    found = bot.run(
                        f"{nicho} em {local} {estado}", max_leads=wanted, seen=seen,
                        scroll_delay=payload.get('delay', 2.0), modo_rapido=modo_rapido,
                        on_scroll=lambda done, total: report(0.2 * done / total, f"procurando {done}/{total}"),
                        on_detail=lambda done, total: report(0.2 + 0.8 * done / total,
                                                             f"abrindo empresa {done + 1}/{total}"))
                    in_a_row = 0
                except (db.TaskCancelled, MapsPageError):
                    raise
                except Exception as e:  # um bairro com problema não derruba os outros
                    print(f"[AVISO] Busca em {local} falhou: {e}")
                    failures, in_a_row = failures + 1, in_a_row + 1
                    if in_a_row >= _MAX_FAILURES_IN_A_ROW or len(cidades) * len(bairros) == 1:
                        raise
                    continue

                closed += len(bot.closed)
                supa.mark_closed(bot.closed)
                leads = [normalize_lead({"cidade": cidade.title(), "estado": estado.upper(), **lead,
                                         "nicho": nicho.title()}) for lead in found]
                phones = {l["telefone"] for l in leads if is_valid_phone(l["telefone"])}
                without_phone += sum(not is_valid_phone(l["telefone"]) for l in leads)
                unsaved += len(phones) - (supa.upsert_leads(leads) if phones else 0)
                collected.extend(leads)
                city_total += len(leads)

    if failures:
        if not collected:
            raise RuntimeError("Nenhuma busca funcionou.")
        warnings.append(f"{failures} busca(s) falharam.")
    if unsaved:
        warnings.append(f"Atenção: {unsaved} lead(s) não foram salvos no banco.")
    if closed:
        warnings.append(f"{closed} empresa(s) fechada(s) de vez foram descartadas.")
    if without_phone:
        warnings.append(f"{without_phone} empresa(s) sem telefone ficaram só nesta lista.")
    return warnings


def _missed_by_ai(missed: int) -> list[str]:
    return [f"{missed} lead(s) ficaram sem resposta da IA."] if missed else []


def _progress(task_id, start, end, label):
    """Callback de andamento que ocupa o trecho [start, end] da barra."""
    return lambda done, n: db.report_progress(task_id, start + done * (end - start), label.format(n=n))


def _run_scrape(task_id, payload, collected):
    warnings = _scrape(task_id, payload, collected)
    return collected, ["Concluído!" if collected else "A varredura não encontrou empresas."] + warnings


def _run_contacts(task_id, payload, _):
    leads = payload.get('leads', [])
    results = find_contacts(leads, _progress(task_id, 0, 100, f"Buscando contatos ({{n}}/{len(leads)})..."))
    return results, ["Busca de contatos concluída!"]


def _run_enrich(task_id, payload, _):
    results, missed = enrich_with_ai(payload.get('leads', []),
                                     _progress(task_id, 0, 100, "Enriquecendo lote {n}..."))
    return results, ["Enriquecimento concluído!"] + _missed_by_ai(missed)


def _run_fullflow(task_id, payload, collected):
    # As fases seguintes dependem do site, que só aparece no painel da empresa
    warnings = _scrape(task_id, payload, collected, progress_span=40, detailed=True)
    if not collected:
        return [], ["A varredura não encontrou empresas."] + warnings
    leads = find_contacts(collected, _progress(
        task_id, 40, 70, f"[2/3] Contatos ({{n}}/{len(collected)})..."))
    collected[:] = leads
    leads, missed = enrich_with_ai(leads, _progress(task_id, 70, 99, "[3/3] IA lote {n}..."))
    return leads, ["Fluxo completo concluído!"] + warnings + _missed_by_ai(missed)


_RUNNERS = {'scrape': _run_scrape, 'instagram': _run_contacts,
            'enrich': _run_enrich, 'fullflow': _run_fullflow}


def execute(task: dict):
    """Executa uma tarefa e registra o desfecho: concluída, cancelada ou falha."""
    task_id, collected = task['id'], []
    db.update_task(task_id, status='running', progress=0, status_message='Iniciando...')
    try:
        results, messages = _RUNNERS[task['type']](task_id, task['payload'] or {}, collected)
        db.update_task(task_id, status='completed', progress=100,
                       status_message=" ".join(messages), results=results)
    except db.TaskCancelled:
        db.update_task(task_id, status='cancelled', results=collected,
                       status_message="Cancelada. O que já tinha sido salvo foi mantido.")
    except (MapsPageError, ValueError) as e:  # repetir daria o mesmo resultado
        db.update_task(task_id, results=collected)
        db.handle_task_failure(task_id, str(e), retry=False)
    except Exception as e:
        db.handle_task_failure(task_id, str(e))


def worker_loop():
    """Loop infinito que processa tarefas da fila."""
    print("Worker de background iniciado.")
    while True:
        try:
            task = db.get_pending_task()
            if task:
                execute(task)
            time.sleep(2)
        except Exception as e:
            print(f"ERRO no worker_loop: {e}")
            time.sleep(5)
