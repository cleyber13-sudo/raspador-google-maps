import os
import requests
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

headers = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}"
}

def check_counts():
    # 1. Total leads
    local_headers = headers.copy()
    local_headers["Prefer"] = "count=exact"
    try:
        res = requests.get(f"{SUPABASE_URL}/rest/v1/leads?select=id", headers=local_headers, verify=False, timeout=15)
        print(f"Status: {res.status_code}")
        if res.status_code not in [200, 206]:
            print(f"Erro: {res.text}")
            return
        
        total = res.headers.get("Content-Range", "").split("/")[-1]
        print(f"Total leads no banco: {total}")
    except Exception as e:
        print(f"Erro na requisição: {e}")
        return

    # 2. Leads com estado preenchido
    res = requests.get(f"{SUPABASE_URL}/rest/v1/leads?select=id&estado=not.is.null", headers=local_headers)
    estado_filled = res.headers.get("Content-Range", "").split("/")[-1]
    print(f"Leads com coluna 'estado' preenchida: {estado_filled}")

    # 3. Leads com estado 'CE'
    res = requests.get(f"{SUPABASE_URL}/rest/v1/leads?select=id&estado=eq.CE", headers=local_headers)
    ce_leads = res.headers.get("Content-Range", "").split("/")[-1]
    print(f"Leads com estado 'CE' (coluna estado): {ce_leads}")

    # 4. Amostra
    res = requests.get(f"{SUPABASE_URL}/rest/v1/leads?select=empresa,cidade,estado&limit=5", headers=headers)
    print("\nAmostra de dados:")
    print(res.text)

if __name__ == "__main__":
    check_counts()
