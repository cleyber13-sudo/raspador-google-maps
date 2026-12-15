"""Servidor Flask — Apenas rotas de API e inicialização."""

import os
import threading
import functools
import database as db
import supabase_client as supa
from flask import Flask, request, jsonify
from flask_cors import CORS
from workers import worker_loop

print = functools.partial(print, flush=True)

app = Flask(__name__)
CORS(app)

# Fix #6: Lock para acesso concorrente ao extraction_status
_status_lock = threading.Lock()
extraction_status = {"running": False, "progress": 0, "status_message": "Aguardando tarefas..."}


def _update_status(**kwargs):
    with _status_lock:
        extraction_status.update(kwargs)


def _read_status() -> dict:
    with _status_lock:
        return dict(extraction_status)


def start_worker():
    """Inicia o worker. Deve haver um único por banco de tarefas."""
    recovered = db.recover_interrupted_tasks()
    if recovered:
        print(f"{recovered} tarefa(s) interrompida(s) devolvida(s) à fila.")
    threading.Thread(target=worker_loop, args=(extraction_status,), daemon=True).start()


# --- Rotas de API ---

@app.route('/api/scrape', methods=['POST'])
def start_scrape():
    return jsonify({
        "message": "Tarefa na fila",
        "task_id": db.add_task('scrape', request.json),
        "status": "pending"
    })


@app.route('/api/status', methods=['GET'])
def get_status():
    latest = db.get_latest_task()
    if latest:
        return jsonify({
            "type": latest['type'],
            "running": latest['status'] == 'running',
            "status": latest['status'],
            "progress": latest['progress'],
            "status_message": latest['status_message'],
            # Enquanto houver nova tentativa, o erro não é definitivo
            "error": latest['error'] if latest['status'] == 'failed' else None,
            "last_results": latest['results'] or []
        })
    return jsonify(_read_status())


@app.route('/api/leads', methods=['GET'])
def get_leads():
    n = request.args.get('nicho')
    c = request.args.get('cidade')
    e = request.args.get('estado')
    # Fix #9: suporte a paginação real via query params
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 5000))

    raw_leads = supa.fetch_leads(nicho=n, cidade=c, estado=e,
                                 limit=per_page, offset=(page - 1) * per_page)

    return jsonify([{
        "empresa": dl.get("empresa"),
        "telefone": dl.get("telefone"),
        "cidade": dl.get("cidade"),
        "estado": dl.get("estado"),
        "nicho": dl.get("nicho"),
        "website": dl.get("website"),
        "instagram": dl.get("instagram"),
        "tipo_tel": dl.get("tipo_tel"),
        "dores": dl.get("dores"),
        "decisor": dl.get("decisor"),
        "reclamacao": dl.get("reclamacao"),
        "status": dl.get("status", "Novo"),
        "email": dl.get("email")
    } for dl in raw_leads])


@app.route('/api/export', methods=['GET'])
def export_leads():
    n = request.args.get('nicho')
    c = request.args.get('cidade')
    e = request.args.get('estado')
    
    # Exportação busca um limite absurdamente alto para baixar "tudo" 
    # ou podemos usar a capacidade máxima do Supabase/paginação interna se necessário futuramente.
    # Por padrão, vamos botar 50.000 que atende muito bem a massa de dados atual num CSV único.
    raw_leads = supa.fetch_leads(nicho=n, cidade=c, estado=e, limit=50000, offset=0)

    return jsonify([{
        "empresa": dl.get("empresa"),
        "telefone": dl.get("telefone"),
        "cidade": dl.get("cidade"),
        "estado": dl.get("estado"),
        "nicho": dl.get("nicho"),
        "website": dl.get("website"),
        "instagram": dl.get("instagram"),
        "tipo_tel": dl.get("tipo_tel"),
        "dores": dl.get("dores"),
        "decisor": dl.get("decisor"),
        "reclamacao": dl.get("reclamacao"),
        "status": dl.get("status", "Novo"),
        "email": dl.get("email")
    } for dl in raw_leads])


@app.route('/api/enrich', methods=['POST'])
def start_enrich():
    return jsonify({
        "message": "Enriquecimento na fila",
        "task_id": db.add_task('enrich', request.json),
        "status": "pending"
    })


@app.route('/api/instagram', methods=['POST'])
def start_instagram():
    return jsonify({
        "message": "Busca de Instagram na fila",
        "task_id": db.add_task('instagram', request.json),
        "status": "pending"
    })


@app.route('/api/fullflow', methods=['POST'])
def start_fullflow():
    return jsonify({
        "message": "Fluxo completo na fila",
        "task_id": db.add_task('fullflow', request.json),
        "status": "pending"
    })


@app.route('/api/leads/status', methods=['POST'])
def update_lead_status():
    data = request.json
    empresa = data.get('empresa')
    telefone = data.get('telefone')
    new_status = data.get('status')

    if not empresa or not new_status:
        return jsonify({"error": "Parâmetros insuficientes"}), 400

    updated = supa.update("leads", {"status": new_status},
                          {"empresa": empresa, "telefone": telefone})
    if updated is None:
        return jsonify({"error": "Falha ao atualizar status no banco"}), 500
    if updated == 0:
        return jsonify({"error": "Lead não encontrado no banco"}), 404

    return jsonify({"message": "Status atualizado"})


if __name__ == '__main__':
    start_worker()
    # use_reloader=False: o recarregamento abre um 2º processo, com um 2º worker
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", use_reloader=False, port=5000)
