import sys
import os
sys.path.append(os.path.abspath(r'c:\Users\DELL\Desktop\Raspador\SDR_Bot'))
from dotenv import load_dotenv

load_dotenv(override=True)
import supabase_client

try:
    leads = supabase_client.fetch_leads(limit=5)
    print("Sucesso! Leads encontrados:", len(leads))
    for l in leads:
        print(f"[{l.get('id')}] {l.get('empresa')} - Status: {l.get('status')} - Telefone: {l.get('telefone')} - Nicho: {l.get('nicho')}")
except Exception as e:
    print("Erro ao buscar leads:", e)
