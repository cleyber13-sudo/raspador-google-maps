import sqlite3
import json
import os
import requests
import re
from dotenv import load_dotenv

load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def check_leads():
    conn = sqlite3.connect("tasks.db")
    cursor = conn.cursor()
    cursor.execute("SELECT results FROM tasks WHERE type = 'scrape' AND status = 'completed' ORDER BY id DESC LIMIT 1")
    row = cursor.fetchone()
    conn.close()

    if not row or not row[0]:
        print("Nenhuma tarefa de raspagem concluída encontrada.")
        return

    leads = json.loads(row[0])
    print(f"Verificando {len(leads)} leads da última tarefa no Supabase...")

    found_count = 0
    new_count = 0
    
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}

    for lead in leads:
        empresa = lead.get("empresa") or lead.get("Empresa")
        telefone_raw = lead.get("telefone") or lead.get("Telefone", "")
        telefone = re.sub(r'\D', '', str(telefone_raw))
        
        # Buscar no Supabase
        url = f"{SUPABASE_URL}/rest/v1/leads?telefone=eq.{telefone}&select=id,created_at"
        try:
            res = requests.get(url, headers=headers)
            if res.status_code == 200:
                data = res.json()
                if data:
                    print(f"[EXISTE] {empresa} ({telefone}) - Criado em: {data[0]['created_at']}")
                    found_count += 1
                else:
                    print(f"[FALTANDO] {empresa} ({telefone})")
            else:
                print(f"Erro ao buscar {empresa}: {res.status_code}")
        except Exception as e:
            print(f"Erro: {e}")

    print(f"\nResumo:")
    print(f"Total na tarefa: {len(leads)}")
    print(f"Presentes no Supabase: {found_count}")
    print(f"Faltando no Supabase: {len(leads) - found_count}")

if __name__ == "__main__":
    check_leads()
