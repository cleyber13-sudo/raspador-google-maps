import sqlite3
import json
import os
import requests
import re
from dotenv import load_dotenv

load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def supabase_insert(table, data, upsert=False):
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    if upsert: url += "?on_conflict=telefone"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates" if upsert else "return=minimal"
    }
    try:
        res = requests.post(url, json=data, headers=headers, timeout=20)
        return res
    except Exception as e:
        print(f"Erro: {e}")
        return None

def recover_leads(task_id):
    conn = sqlite3.connect("tasks.db")
    cursor = conn.cursor()
    cursor.execute("SELECT results FROM tasks WHERE id = ?", (task_id,))
    row = cursor.fetchone()
    conn.close()

    if not row or not row[0]:
        print(f"Tarefa {task_id} não encontrada ou sem resultados.")
        return

    leads = json.loads(row[0])
    print(f"Recuperando {len(leads)} leads da tarefa {task_id}...")

    # Padronizar para o formato que o Supabase espera (campos em minúsculo)
    standardized_leads = []
    for l in leads:
        # Se as chaves vierem do antigo main.py (Maiúsculas), converter
        std = {
            "empresa": l.get("empresa") or l.get("Empresa"),
            "telefone": re.sub(r'\D', '', str(l.get("telefone") or l.get("Telefone", ""))),
            "cidade": l.get("cidade") or l.get("Cidade"),
            "estado": l.get("estado") or l.get("Estado"),
            "nicho": l.get("nicho") or l.get("Nicho"),
            "website": l.get("website") or l.get("Website"),
            "instagram": l.get("instagram"),
            "tipo_tel": l.get("tipo_tel") or "Não identificado",
            "status": "Novo"
        }
        standardized_leads.append(std)

    res = supabase_insert("leads", standardized_leads, upsert=True)
    if res and res.status_code in [200, 201, 204]:
        print(f"SUCESSO: {len(standardized_leads)} leads de Porto Alegre enviados ao Supabase!")
    else:
        print(f"FALHA ao enviar leads. Status: {res.status_code if res else 'Timeout'}")
        if res: print(f"Erro: {res.text}")

if __name__ == "__main__":
    # A última tarefa foi a 18
    recover_leads(18)
