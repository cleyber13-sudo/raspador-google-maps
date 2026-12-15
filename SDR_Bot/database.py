"""Módulo de persistência local (SQLite) para tarefas do SDR_Bot."""

import sqlite3
import json
import os
import threading
from datetime import datetime

DB_PATH = "tasks.db"

# --- Conexão Persistente com Lock de Thread ---
_conn: sqlite3.Connection | None = None
_lock = threading.Lock()


def _get_conn() -> sqlite3.Connection:
    """Retorna a conexão singleton, criando-a se necessário."""
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.row_factory = sqlite3.Row
    return _conn


def init_db():
    """Cria a tabela de tarefas se não existir e migra colunas ausentes."""
    with _lock:
        conn = _get_conn()
        conn.execute('''
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT,
                status TEXT,
                progress INTEGER DEFAULT 0,
                status_message TEXT,
                payload TEXT,
                results TEXT,
                error TEXT,
                retries INTEGER DEFAULT 0,
                max_retries INTEGER DEFAULT 3,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        # Migração automática: adicionar colunas que podem não existir em bancos antigos
        # (CREATE TABLE IF NOT EXISTS não adiciona colunas novas em tabelas já existentes)
        existing = {row[1] for row in conn.execute("PRAGMA table_info(tasks)")}
        migrations = [
            ("retries",     "ALTER TABLE tasks ADD COLUMN retries INTEGER DEFAULT 0"),
            ("max_retries", "ALTER TABLE tasks ADD COLUMN max_retries INTEGER DEFAULT 3"),
            ("error",       "ALTER TABLE tasks ADD COLUMN error TEXT"),
            ("results",     "ALTER TABLE tasks ADD COLUMN results TEXT"),
            ("progress",    "ALTER TABLE tasks ADD COLUMN progress INTEGER DEFAULT 0"),
        ]
        for col, sql in migrations:
            if col not in existing:
                conn.execute(sql)
                print(f"DB MIGRAÇÃO: coluna '{col}' adicionada à tabela tasks.")
        conn.commit()


def add_task(task_type, payload):
    with _lock:
        conn = _get_conn()
        cursor = conn.execute(
            "INSERT INTO tasks (type, status, payload) VALUES (?, ?, ?)",
            (task_type, 'pending', json.dumps(payload))
        )
        task_id = cursor.lastrowid
        conn.commit()
        return task_id


def update_task(task_id, status=None, progress=None, status_message=None,
                results=None, error=None, retries=None):
    updates = []
    params = []

    if status is not None:          # Fix #3: era `if status:` — falhava para ''
        updates.append("status = ?")
        params.append(status)
    if progress is not None:
        updates.append("progress = ?")
        params.append(progress)
    if status_message is not None:
        updates.append("status_message = ?")
        params.append(status_message)
    if results is not None:
        updates.append("results = ?")
        params.append(json.dumps(results))
    if error is not None:
        updates.append("error = ?")
        params.append(error)
    elif status == 'completed':     # erro de uma tentativa anterior não vale mais
        updates.append("error = NULL")
    if retries is not None:
        updates.append("retries = ?")
        params.append(retries)

    updates.append("updated_at = CURRENT_TIMESTAMP")

    with _lock:
        conn = _get_conn()
        query = f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?"
        params.append(task_id)
        conn.execute(query, params)
        conn.commit()


def get_task(task_id):
    with _lock:
        conn = _get_conn()
        cursor = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
        row = cursor.fetchone()
    if row:
        task = dict(row)
        task['payload'] = json.loads(task['payload']) if task['payload'] else None
        task['results'] = json.loads(task['results']) if task['results'] else None
        return task
    return None


def get_latest_task():
    with _lock:
        conn = _get_conn()
        cursor = conn.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 1")
        row = cursor.fetchone()
    if row:
        task = dict(row)
        task['payload'] = json.loads(task['payload']) if task['payload'] else None
        task['results'] = json.loads(task['results']) if task['results'] else None
        return task
    return None


def get_pending_task():
    with _lock:
        conn = _get_conn()
        cursor = conn.execute(
            "SELECT * FROM tasks WHERE status = 'pending' ORDER BY id ASC LIMIT 1"
        )
        row = cursor.fetchone()
    if row:
        task = dict(row)
        task['payload'] = json.loads(task['payload']) if task['payload'] else None
        return task
    return None


def handle_task_failure(task_id: int, error_msg: str):
    """Centraliza lógica de retry (era duplicada 3x). Defensivo contra schema antigo."""
    task = get_task(task_id)
    if task:
        retries = task.get('retries', 0) or 0          # .get() defensivo
        max_retries = task.get('max_retries', 3) or 3  # .get() defensivo
        if retries < max_retries:
            update_task(task_id, status='pending', retries=retries + 1, error=error_msg,
                        status_message=f"Falhou; nova tentativa {retries + 1}/{max_retries}...")
        else:
            update_task(task_id, status='failed', error=error_msg)
    else:
        update_task(task_id, status='failed', error=error_msg)


def recover_interrupted_tasks():
    """Devolve à fila as tarefas que estavam rodando quando o servidor parou.

    Chamar só na inicialização do worker, antes de ele pegar a primeira tarefa.
    """
    with _lock:
        rows = _get_conn().execute("SELECT id FROM tasks WHERE status = 'running'").fetchall()
    for row in rows:
        handle_task_failure(row['id'], "Interrompida: o servidor foi reiniciado.")
    return len(rows)


# Inicializar ao importar
init_db()
