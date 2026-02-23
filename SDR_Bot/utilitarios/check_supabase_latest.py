import os
import requests
from dotenv import load_dotenv
import json

load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def check_latest_supabase():
    url = f"{SUPABASE_URL}/rest/v1/leads?select=empresa,telefone,id&order=id.desc&limit=20"
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
    
    res = requests.get(url, headers=headers)
    if res.status_code == 200:
        data = res.json()
        print(f"Latest 20 leads in Supabase:")
        for l in data:
            print(f"ID: {l.get('id')} | Name: {l.get('empresa')} | Tel: {l.get('telefone')}")
    else:
        print(f"Error: {res.status_code}")

if __name__ == '__main__':
    check_latest_supabase()
