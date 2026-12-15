"""Dados públicos: sócios por CNPJ (Receita, via BrasilAPI) e bairros (IBGE)."""

import functools
import re
import time
import unicodedata

import requests

print = functools.partial(print, flush=True)

_IBGE = "https://servicodados.ibge.gov.br/api"
_BAIRROS_TABLE = "9923"  # Censo 2022, população residente por bairro
_SMALL_WORDS = {"de", "da", "do", "das", "dos", "e"}
_company_cache = {}


def _name_case(name: str) -> str:
    words = name.lower().split()
    return " ".join(w if w in _SMALL_WORDS else w.capitalize() for w in words)


def decision_maker(company: dict) -> str:
    """Quem decide, segundo o quadro de sócios. "" se não houver pessoa física."""
    people = [p for p in company.get("qsa") or []
              if p.get("identificador_de_socio") == 2 and p.get("nome_socio")]
    if people:
        person = next((p for p in people
                       if "administrador" in (p.get("qualificacao_socio") or "").lower()), people[0])
        return f"{_name_case(person['nome_socio'])} ({person.get('qualificacao_socio') or 'Sócio'})"
    # Empresário individual/MEI não tem sócios: a razão social é o nome, às vezes com o CPF
    if "individual" in (company.get("natureza_juridica") or "").lower():
        name = re.sub(r'[\d.\-/]+', ' ', company.get("razao_social") or "").strip()
        if len(name.split()) >= 2 and "ltda" not in name.lower():
            return f"{_name_case(name)} (Titular)"
    return ""


def fetch_company(cnpj: str) -> dict:
    """Dados da empresa já no formato do lead. {} se não achar."""
    if cnpj in _company_cache:
        return _company_cache[cnpj]
    try:
        res = requests.get(f"https://brasilapi.com.br/api/cnpj/v1/{cnpj}", timeout=20)
        if res.status_code == 429:
            time.sleep(10)
            res = requests.get(f"https://brasilapi.com.br/api/cnpj/v1/{cnpj}", timeout=20)
        if res.status_code == 404:
            _company_cache[cnpj] = {}
            return {}
        res.raise_for_status()
        company = res.json()
    except (requests.RequestException, ValueError) as e:
        print(f"  [AVISO] Consulta do CNPJ falhou: {e}")
        return {}
    result = {"razao_social": company.get("razao_social"), "data_abertura": company.get("data_inicio_atividade"),
              "decisor": decision_maker(company), "email": (company.get("email") or "").lower()}
    _company_cache[cnpj] = {k: v for k, v in result.items() if v}
    return _company_cache[cnpj]


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower().strip())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c))).strip()


def _get(path: str):
    res = requests.get(_IBGE + path, timeout=90)
    res.raise_for_status()
    return res.json()


@functools.lru_cache(maxsize=1)
def _all_bairros():
    return [(str(b["id"]), b["nome"]) for b in _get(f"/v3/agregados/{_BAIRROS_TABLE}/localidades/N102")]


def _population(ids: list[str]) -> dict:
    data = _get(f"/v3/agregados/{_BAIRROS_TABLE}/periodos/2022/variaveis/93?localidades=N102[{','.join(ids)}]")
    population = {}
    for serie in data[0]["resultados"][0]["series"]:
        value = str(serie["serie"].get("2022", ""))
        population[str(serie["localidade"]["id"])] = int(value) if value.isdigit() else 0
    return population


@functools.lru_cache(maxsize=64)
def list_bairros(cidade: str, uf: str) -> tuple[str, ...]:
    """Bairros do município, dos mais populosos aos menos. () se o IBGE não tiver divisão."""
    cities = _get(f"/v1/localidades/estados/{uf.strip().upper()}/municipios")
    city_id = next((str(c["id"]) for c in cities if _plain(c["nome"]) == _plain(cidade)), None)
    if not city_id:
        raise ValueError(f"Cidade não encontrada no IBGE: {cidade}/{uf}. Confira a grafia e o estado.")
    bairros = [(i, n) for i, n in _all_bairros() if i.startswith(city_id)]
    if bairros:
        try:
            population = _population([i for i, _ in bairros])
            bairros.sort(key=lambda b: -population.get(b[0], 0))
        except Exception as e:
            print(f"  [AVISO] Sem população por bairro, usando a ordem do IBGE: {e}")
        return tuple(dict.fromkeys(n for _, n in bairros))
    # Algumas capitais (ex.: São Paulo) não têm bairros oficiais, mas têm distritos
    districts = [d["nome"] for d in _get(f"/v1/localidades/municipios/{city_id}/distritos")]
    return tuple(districts) if len(districts) > 1 else ()
