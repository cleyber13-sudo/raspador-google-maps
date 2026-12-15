"""Script para reprocessar leads do Instagram que não possuem celular."""

import os
import time
import requests
import re
import functools
from urllib.parse import quote
from dotenv import load_dotenv
from social_scraper import SocialScraper
from utils import is_mobile_brazil

print = functools.partial(print, flush=True)
load_dotenv()

# Config Supabase
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
LEADS_TABLE = os.getenv("SUPABASE_TABLE", "").strip() or "leads"


def _headers(content_type=False):
    h = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
    }
    if content_type:
        h["Content-Type"] = "application/json"
        h["Prefer"] = "return=minimal"
    return h


def update_lead(empresa, original_tel, new_tel, tipo):
    print(f"Atualizando {empresa}: {original_tel} -> {new_tel} ({tipo})")
    url = f"{SUPABASE_URL}/rest/v1/{LEADS_TABLE}?empresa=eq.{quote(empresa)}&telefone=eq.{quote(str(original_tel))}"
    data = {"telefone": new_tel, "tipo_tel": tipo}
    res = requests.patch(url, json=data, headers=_headers(content_type=True))
    return res.status_code


def main():
    print("Iniciando varredura de sincronização do Instagram...")

    # Buscar todos os leads do Supabase
    url = f"{SUPABASE_URL}/rest/v1/{LEADS_TABLE}?select=empresa,telefone,tipo_tel,instagram"
    res = requests.get(url, headers=_headers())
    if res.status_code != 200:
        print(f"Erro ao buscar leads: {res.text}")
        return

    leads = res.json()
    print(f"Total de leads no banco: {len(leads)}")

    # Filtrar leads que tem instagram mas não tem celular
    leads_to_fix = [
        l for l in leads
        if l.get("instagram") and l["instagram"] != "Não identificado"
        and not is_mobile_brazil(l.get("telefone"))
    ]

    print(f"Leads candidatos para atualização: {len(leads_to_fix)}")

    if not leads_to_fix:
        print("Nenhum lead precisa de atualização no momento.")
        return

    # Iniciar Scraper
    ig_user = os.getenv("INSTAGRAM_USER")
    ig_pw = os.getenv("INSTAGRAM_PW")
    scraper = SocialScraper(headless=True, user=ig_user, password=ig_pw)

    try:
        for lead in leads_to_fix:
            empresa = lead["empresa"]
            original_tel = lead["telefone"]
            ig_handle = lead["instagram"]

            # Garantir que é uma URL
            ig_url = ig_handle if "instagram.com" in ig_handle else f"https://www.instagram.com/{ig_handle.replace('@', '')}/"

            print(f"\nProcessando {empresa} (IG: {ig_handle})...")
            ig_data = scraper.extract_instagram_data(ig_url)

            if ig_data and ig_data.get("whatsapp"):
                new_whatsapp = ig_data["whatsapp"]
                is_mobile = is_mobile_brazil(new_whatsapp)

                if is_mobile or not original_tel:
                    status = update_lead(empresa, original_tel, new_whatsapp, "Celular" if is_mobile else "Fixo")
                    if status in [200, 201, 204]:
                        print(f"Sucesso ao atualizar {empresa}")
                    else:
                        print(f"Falha ao atualizar {empresa}: Status {status}")
                else:
                    print(f"Encontrado {new_whatsapp} via IG, mas o lead já tem {original_tel}. Mantendo original.")
            else:
                print(f"Nenhum WhatsApp novo encontrado para {empresa}")

            time.sleep(2)  # Pausa amigável

    finally:
        scraper.close()
        print("\nSincronização concluída!")


if __name__ == "__main__":
    main()
