"""Cliente centralizado para comunicação com o Supabase."""

import os
import re
import time
import requests
import functools
from dotenv import load_dotenv
from utils import DB_FIELDS, format_phone, is_mobile_brazil, is_valid_phone, known_fields, phone_variants

print = functools.partial(print, flush=True)
load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
# Nome da tabela de leads. Num Supabase compartilhado com outro sistema, use um nome
# próprio (ex.: raspador_leads) para não misturar com as tabelas dele.
LEADS_TABLE = os.getenv("SUPABASE_TABLE", "").strip() or "leads"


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


def _request(method, url, max_attempts=3, **kwargs):
    """Chama a API repetindo só em falha passageira (rede, 429, 5xx). None = sem resposta."""
    res = None
    for attempt in range(max_attempts):
        try:
            res = requests.request(method, url, timeout=20, **kwargs)
            if res.status_code != 429 and res.status_code < 500:
                break
            print(f"AVISO: Supabase respondeu {res.status_code}. Tentativa {attempt + 1}/{max_attempts}")
        except requests.RequestException as e:
            res = None
            print(f"ERRO DE REDE no Supabase: {e}. Tentativa {attempt + 1}/{max_attempts}")
        if attempt < max_attempts - 1:
            time.sleep(2 * (attempt + 1))
    if res is not None and res.status_code >= 400:
        print(f"AVISO: Supabase recusou {method} (Status {res.status_code}): {res.text}")
    return res


# Colunas criadas pelos arquivos da pasta sql. Enquanto o usuário não rodar, elas
# ficam de fora das gravações: uma coluna inexistente faria o Supabase recusar o lead inteiro.
NEW_COLUMNS = ("place_id", "maps_url", "endereco", "cnpj", "razao_social", "data_abertura",
               "ultimo_contato", "proximo_contato", "anotacoes",
               "perfil_sem_dono", "situacao_google", "diagnostico_site")
_missing = {"columns": frozenset(NEW_COLUMNS), "checked_at": None}


def missing_columns() -> frozenset:
    """Quais das colunas novas ainda não existem no banco (confere no máximo 1 vez por minuto)."""
    checked_at = _missing["checked_at"]
    if checked_at is not None and (not _missing["columns"] or time.monotonic() - checked_at < 60):
        return _missing["columns"]

    def exists(columns):
        res = requests.request("GET", f"{SUPABASE_URL}/rest/v1/{LEADS_TABLE}", headers=_headers(), timeout=20,
                               params={"select": ",".join(columns), "limit": 1})
        if res.status_code not in (200, 400):
            raise requests.RequestException(f"status {res.status_code}")
        return res.status_code == 200

    try:
        missing = [] if exists(NEW_COLUMNS) else [c for c in NEW_COLUMNS if not exists([c])]
    except requests.RequestException as e:
        print(f"AVISO: Não consegui conferir as colunas do banco: {e}")
        return _missing["columns"]
    if missing:
        print(f"AVISO: Rode no Supabase os arquivos da pasta sql. Colunas ausentes: {', '.join(missing)}")
    _missing.update(columns=frozenset(missing), checked_at=time.monotonic())
    return _missing["columns"]


def _writable(data: dict) -> dict:
    """Só o que pode ir para o banco: sem chaves internas e sem colunas que não existem."""
    skip = missing_columns().union(DB_FIELDS)
    return {k: v for k, v in data.items() if not k.startswith("_") and k not in skip}


def _ok(res) -> bool:
    return res is not None and res.status_code < 300


def _in_filter(values) -> str:
    """Filtro in.(...) do PostgREST, com valores entre aspas."""
    return "in.(" + ",".join(f'"{v}"' for v in values) + ")"


def _find_ids_by_phone(table, phones):
    """Mapa telefone padronizado -> id dos leads já salvos, em qualquer grafia."""
    variants = [v for p in phones for v in phone_variants(p)]
    res = _request("GET", f"{SUPABASE_URL}/rest/v1/{table}", headers=_headers(),
                   params={"select": "id,telefone", "telefone": _in_filter(variants)})
    if not _ok(res):
        return None
    return {format_phone(row["telefone"]): row["id"] for row in res.json()}


def _insert_new(table, leads) -> int:
    """Insere leads novos. Se o lote for recusado, tenta um a um para salvar o máximo."""
    if not leads:
        return 0
    leads = [_writable(lead) for lead in leads]
    keys = {k for lead in leads for k in lead}
    rows = [{k: lead.get(k) for k in keys} for lead in leads]  # a API exige chaves iguais no lote
    res = _request("POST", f"{SUPABASE_URL}/rest/v1/{table}", json=rows,
                   params={"on_conflict": "telefone"},
                   headers=_headers(content_type=True,
                                    prefer="resolution=ignore-duplicates,return=minimal"))
    if _ok(res):
        return len(rows)
    if len(rows) > 1 and res is not None:
        print("FALLBACK: Tentando inserção individual...")
        return sum(_insert_new(table, [lead]) for lead in leads)
    return 0


def upsert_leads(leads, table=None) -> int:
    """Salva leads com telefone e retorna quantos foram gravados.

    Lead novo entra completo. Lead que já existe recebe só os campos com informação
    real: uma nova varredura não pode apagar status, decisor, e-mail ou dores.
    """
    table = table or LEADS_TABLE
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("ERRO: Credenciais Supabase ausentes.")
        return 0

    by_phone = {}
    for lead in leads:
        if not is_valid_phone(lead.get("telefone")):
            continue
        phone = format_phone(lead["telefone"])
        clean = {k: v for k, v in lead.items() if not k.startswith("_")}
        previous = by_phone.get(phone)
        by_phone[phone] = {**previous, **known_fields(clean)} if previous else clean
        by_phone[phone]["telefone"] = phone

    saved, chunk_size = 0, 10
    phones = list(by_phone)
    for i in range(0, len(phones), chunk_size):
        chunk = phones[i:i + chunk_size]
        existing = _find_ids_by_phone(table, chunk)
        if existing is None:
            continue
        saved += _insert_new(table, [by_phone[p] for p in chunk if p not in existing])
        for phone in chunk:
            if phone in existing:
                changes = known_fields(by_phone[phone])
                changes.pop("telefone")  # já é a chave; a grafia antiga continua válida
                saved += 1 if not changes or update(table, changes, {"id": existing[phone]}) else 0

    print(f"Supabase: {saved}/{len(by_phone)} leads salvos.")
    return saved


def mark_closed(leads) -> int:
    """Anota no banco as empresas já salvas que fecharam. Não cria lead novo."""
    if {"place_id", "situacao_google"} & missing_columns():
        return 0
    return sum(update(LEADS_TABLE, {"situacao_google": l["situacao_google"]}, {"place_id": l["place_id"]}) or 0
               for l in leads if l.get("place_id"))


def save_lead(lead, original_phone) -> bool:
    """Grava o resultado de uma etapa num lead, achando-o pelo telefone ANTERIOR.

    A busca no Instagram pode trocar o telefone; procurar pelo novo não acharia a
    linha (ou criaria uma segunda).
    """
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("ERRO: Credenciais Supabase ausentes.")
        return False
    match = {"empresa": lead.get("empresa"), "telefone": original_phone}
    changes = known_fields(lead)
    rows = update(LEADS_TABLE, changes, match)
    if rows is None and "telefone" in changes:
        # O telefone novo pode já pertencer a outro lead: mantém o antigo e salva o resto.
        changes = {k: v for k, v in changes.items() if k not in ("telefone", "tipo_tel")}
        rows = update(LEADS_TABLE, changes, match)
        if rows and is_valid_phone(original_phone):
            lead["telefone"] = format_phone(original_phone)
            lead["tipo_tel"] = "Celular" if is_mobile_brazil(original_phone) else "Fixo"
    if rows == 0:
        return upsert_leads([lead]) > 0
    return bool(rows)


def check_exists(phone):
    """Verifica se um lead com o telefone informado já existe no banco."""
    if not SUPABASE_URL or not SUPABASE_KEY or not phone:
        return False
    clean_phone = re.sub(r'\D', '', str(phone))
    url = f"{SUPABASE_URL}/rest/v1/{LEADS_TABLE}?telefone=eq.{clean_phone}&select=id"
    try:
        res = requests.get(url, headers=_headers())
        return len(res.json()) > 0 if res.status_code == 200 else False
    except Exception as e:
        print(f"AVISO: Erro ao verificar existência: {e}")
        return False


def has_leads(nicho: str, cidade: str, estado: str) -> bool:
    """Já existe algum lead deste nicho nesta cidade? (para pular cidades já varridas)"""
    if not SUPABASE_URL or not SUPABASE_KEY:
        return False
    params = {"select": "id", "limit": 1, "nicho": f"ilike.{nicho}", "cidade": f"ilike.{cidade}"}
    if estado:
        params["estado"] = f"ilike.{estado}"
    res = _request("GET", f"{SUPABASE_URL}/rest/v1/{LEADS_TABLE}", headers=_headers(), params=params)
    return _ok(res) and bool(res.json())


def update(table, data, match_params):
    """Atualiza registros e retorna quantos foram alterados (None = falha na API)."""
    if not SUPABASE_URL or not SUPABASE_KEY:
        return None
    params = {}
    for key, value in match_params.items():
        if key == "telefone":
            params[key] = _in_filter(phone_variants(value)) if is_valid_phone(value) else "is.null"
        else:
            params[key] = f"eq.{value}"
    # `params` codifica a URL: sem isso, "Silva & Souza" quebrava o filtro.
    res = _request("PATCH", f"{SUPABASE_URL}/rest/v1/{table}", json=_writable(data),
                   params={**params, "select": "id"},
                   headers=_headers(content_type=True, prefer="return=representation"))
    return len(res.json()) if _ok(res) else None


def fetch_leads(nicho=None, cidade=None, estado=None, limit=1000, offset=0, retorno_ate=None):
    """Busca leads do Supabase com filtros opcionais e suporte a paginação iterativa (para burlar o limite nativo de 1000 da API)."""
    from urllib.parse import quote
    
    all_data = []
    chunk_size = 1000
    current_offset = offset
    remaining = limit

    while remaining > 0:
        current_limit = min(remaining, chunk_size)
        url = f"{SUPABASE_URL}/rest/v1/{LEADS_TABLE}?select=*&order=id.desc&limit={current_limit}&offset={current_offset}"
        
        if nicho:
            url += f"&nicho=ilike.*{quote(nicho)}*"
        if cidade:
            url += f"&cidade=ilike.*{quote(cidade)}*"
        if estado:
            url += f"&estado=ilike.*{quote(estado)}*"
            
        if retorno_ate:
            url += f"&proximo_contato=lte.{quote(retorno_ate)}"

        res = requests.get(url, headers=_headers(), timeout=30)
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
