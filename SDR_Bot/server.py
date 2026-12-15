"""Servidor Flask — Apenas rotas de API e inicialização."""

import functools
import os
import re
import threading
from datetime import date, datetime, timezone

from flask import Flask, Response, jsonify, request
from flask_cors import CORS

import database as db
from auth import init_auth
from planilha import gerar_xlsx
import supabase_client as supa
from scoring import score_lead
from utils import normalize_lead
from workers import worker_loop

print = functools.partial(print, flush=True)

app = Flask(__name__)
CORS(app)
init_auth(app)

_NEEDS_SQL = "Falta criar as colunas novas no banco: rode no Supabase os arquivos da pasta sql."


def start_worker():
    """Inicia o worker. Deve haver um único por banco de tarefas."""
    recovered = db.recover_interrupted_tasks()
    if recovered:
        print(f"{recovered} tarefa(s) interrompida(s) devolvida(s) à fila.")
    threading.Thread(target=worker_loop, daemon=True).start()


def _present(lead: dict) -> dict:
    """Lead pronto para a tela, com a pontuação calculada na hora ("_" = não vai para o banco)."""
    lead = normalize_lead(lead)
    lead["_pontuacao"], lead["_motivos"] = score_lead(lead)
    return lead


def _enqueue(task_type, message):
    return jsonify({"message": message, "task_id": db.add_task(task_type, request.json), "status": "pending"})


# --- Tarefas ---

@app.route('/api/scrape', methods=['POST'])
def start_scrape():
    return _enqueue('scrape', "Tarefa na fila")


@app.route('/api/enrich', methods=['POST'])
def start_enrich():
    return _enqueue('enrich', "Enriquecimento na fila")


@app.route('/api/instagram', methods=['POST'])
def start_instagram():
    return _enqueue('instagram', "Busca de contatos na fila")


@app.route('/api/fullflow', methods=['POST'])
def start_fullflow():
    return _enqueue('fullflow', "Fluxo completo na fila")


@app.route('/api/status', methods=['GET'])
def get_status():
    """Resumo da última tarefa (usado pelos scripts de utilitarios/)."""
    latest = db.get_latest_task() or {}
    return jsonify({
        "running": latest.get('status') == 'running', "status": latest.get('status'),
        "progress": latest.get('progress', 0), "status_message": latest.get('status_message'),
        "error": latest.get('error') if latest.get('status') == 'failed' else None,
        "last_results": latest.get('results') or [],
    })


@app.route('/api/tasks', methods=['GET'])
def get_tasks():
    return jsonify(db.list_tasks())


@app.route('/api/tasks/<int:task_id>', methods=['GET'])
def get_task(task_id):
    task = db.get_task(task_id)
    if not task:
        return jsonify({"error": "Tarefa não encontrada"}), 404
    active = task['status'] in ('pending', 'running')
    return jsonify({
        "id": task['id'], "type": task['type'], "status": task['status'], "progress": task['progress'],
        "status_message": task['status_message'],
        # Enquanto houver nova tentativa, o erro não é definitivo
        "error": task['error'] if task['status'] == 'failed' else None,
        "results": [] if active else [_present(l) for l in task['results'] or []],
    })


@app.route('/api/tasks/<int:task_id>/cancel', methods=['POST'])
def cancel_task(task_id):
    if not db.cancel_task(task_id):
        return jsonify({"error": "Esta tarefa já terminou"}), 409
    return jsonify({"message": "Cancelamento pedido"})


# --- Leads ---

def _leads_response(limit, offset=0):
    until = None
    if request.args.get('retornos'):
        if "proximo_contato" in supa.missing_columns():
            return jsonify({"error": _NEEDS_SQL}), 409
        until = date.today().isoformat()
    leads = supa.fetch_leads(nicho=request.args.get('nicho'), cidade=request.args.get('cidade'),
                             estado=request.args.get('estado'), limit=limit, offset=offset, retorno_ate=until)
    return jsonify([_present(l) for l in leads])


@app.route('/api/leads', methods=['GET'])
def get_leads():
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 5000))
    return _leads_response(per_page, (page - 1) * per_page)


@app.route('/api/export', methods=['GET'])
def export_leads():
    return _leads_response(50000)


@app.route('/api/planilha', methods=['POST'])
def planilha():
    """Recebe colunas e linhas já prontas e devolve o arquivo .xlsx."""
    body = request.get_json(silent=True) or {}
    colunas, linhas = body.get("colunas"), body.get("linhas")
    if not isinstance(colunas, list) or not isinstance(linhas, list):
        return jsonify({"error": "Envie colunas e linhas"}), 400
    nome = re.sub(r'[^\w\-]+', '_', str(body.get("nome") or "export"), flags=re.ASCII).strip('_') or "export"
    arquivo = gerar_xlsx(colunas, linhas, titulo="Leads")
    return Response(arquivo, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="leads_{nome}.xlsx"'})


def _update_lead(body, changes):
    updated = supa.update(supa.LEADS_TABLE, changes, {"empresa": body['empresa'], "telefone": body.get('telefone')})
    if updated is None:
        return jsonify({"error": "Falha ao gravar no banco"}), 500
    if updated == 0:
        return jsonify({"error": "Lead não encontrado no banco"}), 404
    return jsonify(changes)


@app.route('/api/leads/status', methods=['POST'])
def update_lead_status():
    body = request.json
    if not body.get('empresa') or not body.get('status'):
        return jsonify({"error": "Parâmetros insuficientes"}), 400
    return _update_lead(body, {"status": body['status']})


@app.route('/api/leads/contato', methods=['POST'])
def update_lead_contact():
    """Histórico de contato. Com `contatado`, registra agora como a última conversa."""
    body = request.json
    if not body.get('empresa'):
        return jsonify({"error": "Parâmetros insuficientes"}), 400
    if supa.missing_columns() & {"ultimo_contato", "proximo_contato", "anotacoes"}:
        return jsonify({"error": _NEEDS_SQL}), 409
    next_contact = body.get('proximo_contato') or None
    if next_contact and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', next_contact):
        return jsonify({"error": "Data de retorno inválida"}), 400

    changes = {}
    if 'anotacoes' in body:
        changes["anotacoes"] = body['anotacoes'] or None
    if 'proximo_contato' in body:
        changes["proximo_contato"] = next_contact
    if body.get('contatado'):
        changes["ultimo_contato"] = datetime.now(timezone.utc).isoformat()
        if body.get('status', 'Novo') == 'Novo':
            changes["status"] = "Contatado"
    if not changes:
        return jsonify({"error": "Nada para gravar"}), 400
    return _update_lead(body, changes)


if __name__ == '__main__':
    start_worker()
    # use_reloader=False: o recarregamento abre um 2º processo, com um 2º worker
    # HOST/PORT: na VPS o Flask fica só em 127.0.0.1 e o nginx o publica com senha
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", use_reloader=False,
            host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")))
