"""Cliente centralizado para comunicação com o Supabase."""

import os
import re
import time
import requests
import functools
from dotenv import load_dotenv

print = functools.partial(print, flush=True)
load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")


def _headers(content_type=False, prefer=None):
    """Retorna headers padrão para a API REST do Supabase."""
    h = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
    }
    if content_type:
        h["Content-Type"] = "application/json"
    if prefer:
        h["Prefer"] = prefer
    return h


def insert(table, data, upsert=False):
    """Insere dados no Supabase com retry, deduplicação e fallback individual."""
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("ERRO: Credenciais Supabase ausentes.")
        return None

    if upsert and isinstance(data, list):
        seen = {}
        for item in data:
            phone_key = str(item.get('telefone', '')).strip()
            is_invalid = phone_key in ("Não identificado", "None", "", "null")
            key = item.get('empresa', id(item)) if is_invalid else phone_key
            seen[key] = item  # sobrescreve com o item mais recente se duplicado
        removed = len(data) - len(seen)
        if removed > 0:
            print(f"DEBUG: {removed} lead(s) duplicado(s) removido(s) antes de enviar ao Supabase.")
        data = list(seen.values())

    # Prevenir Erro 500 (Unique Constraint ON CONFLICT com múltiplas strings "Não identificado")
    # Postgres permite múltiplos valores NULL em colunas UNIQUE sem acusar conflito.
    if isinstance(data, list):
        for item in data:
            if str(item.get('telefone', '')).strip() in ("Não identificado", "None", "", "null"):
                item['telefone'] = None
    elif isinstance(data, dict):
        if str(data.get('telefone', '')).strip() in ("Não identificado", "None", "", "null"):
            data['telefone'] = None

    url = f"{SUPABASE_URL}/rest/v1/{table}"
    if upsert:
        url += "?on_conflict=telefone"

    prefer = "resolution=merge-duplicates" if upsert else "return=minimal"
    headers = _headers(content_type=True, prefer=prefer)

    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            res = requests.post(url, json=data, headers=headers, timeout=20)
            if res.status_code in [200, 201, 204]:
                count = len(data) if isinstance(data, list) else 1
                print(f"SUCESSO: {count} leads salvos no Supabase (Tentativa {attempt + 1}).")
                return res
            else:
                print(f"AVISO: Falha ao inserir no Supabase (Status {res.status_code}). Tentativa {attempt + 1}/{max_attempts}")
                print(f"Detalhe: {res.text}")
                if attempt == max_attempts - 1 and isinstance(data, list) and len(data) > 1:
                    print("FALLBACK: Tentando inserção individual para salvar o máximo possível...")
                    success_count = 0
                    for item in data:
                        inner_res = insert(table, [item], upsert=upsert)
                        if inner_res and inner_res.status_code in [200, 201, 204]:
                            success_count += 1
                    print(f"CRÍTICO: Finalizada inserção individual. Sucesso em {success_count}/{len(data)} leads.")
                    return None
        except Exception as e:
            print(f"ERRO DE REDE no Supabase: {e}. Tentativa {attempt + 1}/{max_attempts}")

        if attempt < max_attempts - 1:
            time.sleep(2 * (attempt + 1))

    return None


def check_exists(phone):
    """Verifica se um lead com o telefone informado já existe no banco."""
    if not SUPABASE_URL or not SUPABASE_KEY or not phone:
        return False
    clean_phone = re.sub(r'\D', '', str(phone))
    url = f"{SUPABASE_URL}/rest/v1/leads?telefone=eq.{clean_phone}&select=id"
    try:
        res = requests.get(url, headers=_headers())
        return len(res.json()) > 0 if res.status_code == 200 else False
    except Exception as e:
        print(f"AVISO: Erro ao verificar existência: {e}")
        return False


def update(table, data, match_params):
    """Atualiza um registro no Supabase baseado nos parâmetros de match."""
    if not SUPABASE_URL or not SUPABASE_KEY:
        return None
    query = "&".join([f"{k}=eq.{v}" for k, v in match_params.items()])
    url = f"{SUPABASE_URL}/rest/v1/{table}?{query}"
    return requests.patch(url, json=data, headers=_headers(content_type=True))


def fetch_leads(nicho=None, cidade=None, estado=None, limit=1000, offset=0):
    """Busca leads do Supabase com filtros opcionais e suporte a paginação iterativa (para burlar o limite nativo de 1000 da API)."""
    from urllib.parse import quote
    
    all_data = []
    chunk_size = 1000
    current_offset = offset
    remaining = limit

    while remaining > 0:
        current_limit = min(remaining, chunk_size)
        url = f"{SUPABASE_URL}/rest/v1/leads?select=*&order=id.desc&limit={current_limit}&offset={current_offset}"
        
        if nicho:
            url += f"&nicho=ilike.*{quote(nicho)}*"
        if cidade:
            url += f"&cidade=ilike.*{quote(cidade)}*"
        if estado:
            url += f"&estado=ilike.*{quote(estado)}*"
            
        res = requests.get(url, headers=_headers())
        if res.status_code == 200:
            data = res.json()
            for item in data:
                if not item.get("telefone"):
                    item["telefone"] = "Não identificado"
            
            all_data.extend(data)
            
            # Se a query retornou menos que o limite, não tem mais o que buscar
            if len(data) < current_limit:
                break
                
            current_offset += current_limit
            remaining -= current_limit
        else:
            print(f"AVISO: Erro ao paginar os leads no Supabase (Status {res.status_code}).")
            break
            
    return all_data
