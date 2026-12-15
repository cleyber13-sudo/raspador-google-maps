"""Módulo de enriquecimento de leads usando IA (OpenAI)."""

import os
import re
import json
import time
import functools
import requests
from urllib.parse import quote
from openai import OpenAI
from dotenv import load_dotenv
from utils import normalize_lead, known_fields, is_mobile_brazil, format_phone, extract_json_from_text
import supabase_client as supa
import database as db
from social_scraper import SocialScraper

print = functools.partial(print, flush=True)
load_dotenv(override=True)

# Fix #4: Singleton do cliente OpenAI — criado uma única vez, não a cada chamada
_openai_client: OpenAI | None = None


def _get_openai_client() -> OpenAI | None:
    """Retorna o cliente OpenAI singleton, inicializando se necessário."""
    global _openai_client
    if _openai_client is None:
        key = os.getenv("OPENAI_API_KEY")
        if not key:
            print("ERRO: OPENAI_API_KEY não configurada no .env")
            return None
        _openai_client = OpenAI(api_key=key)
    return _openai_client


def process_instagram_contact(lead, scraper):
    """Tenta obter contato de WhatsApp via Instagram se ainda não tem celular."""
    ig_url = lead.get("instagram")
    current_tel = lead.get("telefone")

    # Se já temos um celular válido, pular raspagem do Instagram
    if is_mobile_brazil(current_tel) and ig_url and ig_url != "Não identificado":
        print(f"  [SKIP IG] {lead.get('empresa')} já possui celular válido.")
        return lead

    if ig_url and ig_url != "Não identificado":
        try:
            ig_data = scraper.extract_instagram_data(ig_url)
            if ig_data and ig_data.get("whatsapp"):
                new_tel = format_phone(ig_data["whatsapp"])
                if is_mobile_brazil(new_tel) or not is_mobile_brazil(current_tel):
                    lead.update({
                        "telefone": new_tel,
                        "tipo_tel": "Celular" if is_mobile_brazil(new_tel) else "Fixo"
                    })
        except Exception as e:
            print(f"  [AVISO] Erro ao processar Instagram de {lead.get('empresa')}: {e}")
    return lead


def _build_enrich_prompt(batch: list) -> str:
    """Constrói o prompt de enriquecimento para um lote de leads."""
    leads_str = ""
    for lead in batch:
        revs = lead.get('reviews', lead.get('Reviews', []))
        leads_str += (
            f"- Empresa: {lead.get('empresa', lead.get('Empresa'))}, "
            f"Cidade: {lead.get('cidade', lead.get('Cidade'))}, "
            f"Reviews: {' | '.join(revs)}\n"
        )

    return (
        "Atue como um Especialista em Inteligência Comercial e SDR. Analise os leads B2B abaixo.\n"
        "Para cada lead, extraia ou estime:\n"
        "- 'decisor': Nome do proprietário ou sócio (pode estimar um cargo genérico ou 'Não identificado' se faltarem dados).\n"
        "- 'dores': Lista de 3 desafios prováveis baseados no nicho (ex: 'Baixa presença digital', 'Atração de clientes').\n"
        "- 'reclamacao': SE (e SOMENTE SE) o campo Reviews contiver textos longos com críticas claras, descreva o problema em 1 frase curta. "
        "Se o campo Reviews estiver vazio (ou tiver apenas o nome da empresa), retorne EXATAMENTE 'Sem reclamações recorrentes'. NÃO invente problemas genéricos.\n"
        "- 'email': Email comercial se encontrar nos dados.\n"
        "NÃO tente adivinhar links de Instagram ou website — esses dados já vêm de outra fonte.\n"
        "Retorne APENAS um JSON contendo uma chave 'leads', que é uma lista de objetos com: empresa, decisor, email, dores, reclamacao.\n"
        "Se não souber um campo, retorne 'Não identificado'.\n\n"
        f"Leads:\n{leads_str}"
    )


def _call_openai(prompt: str) -> list | None:
    """Chama a OpenAI para enriquecimento de leads."""
    client = _get_openai_client()
    if not client:
        return None

    try:
        print("DEBUG: Chamando OpenAI (gpt-4o-mini)...")
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        content = response.choices[0].message.content
        try:
            cleaned_content = extract_json_from_text(content)
            raw_json = json.loads(cleaned_content)
        except json.JSONDecodeError as e:
            print(f"ERRO: Falha ao decodificar JSON da OpenAI - {e}. Conteúdo recebido: {content[:100]}...")
            return None
        if isinstance(raw_json, dict) and 'leads' in raw_json:
            return raw_json['leads']
        elif isinstance(raw_json, dict) and any(isinstance(v, list) for v in raw_json.values()):
            return next(v for v in raw_json.values() if isinstance(v, list))
        elif isinstance(raw_json, list):
            return raw_json
        else:
            return [raw_json]
    except Exception as e:
        print(f"ERRO: OpenAI falhou: {e}")
        return None


def _try_discover_instagram_from_website(lead: dict):
    """Tenta encontrar o link do Instagram no website da empresa."""
    if lead["instagram"] != "Não identificado" or lead["website"] == "Não identificado":
        return

    try:
        print(f"  [WEB2IG] Buscando Instagram no site: {lead['website']}")
        site_res = requests.get(lead["website"], timeout=10,
                                headers={"User-Agent": "Mozilla/5.0"})
        if site_res.status_code == 200:
            ig_match = re.search(
                r'https?://(?:www\.)?instagram\.com/[a-zA-Z0-9_.]+', site_res.text
            )
            if ig_match:
                lead["instagram"] = ig_match.group(0).split('?')[0].rstrip('/')
                print(f"  [SUCESSO] Instagram achado no site: {lead['instagram']}")
    except Exception as e:
        print(f"  [AVISO] Erro ao buscar Instagram no site: {e}")


def _try_discover_instagram_from_google(lead: dict):
    """Busca Instagram via pesquisa Google quando o lead não tem website."""
    if lead.get("instagram", "Não identificado") != "Não identificado":
        return

    empresa = lead.get("empresa", "")
    cidade = lead.get("cidade", "")
    if not empresa:
        return

    BLACKLIST_USERS = {
        'explore', 'accounts', 'p', 'reel', 'reels', 'stories', 'about',
        'directory', 'static', 'developer', 'help', 'press', 'legal',
        'privacy', 'safety', 'blog', 'jobs', 'api', 'oauth', 'challenge',
        'login', 'create_account', 'web', 'download'
    }

    def _score_ig_username(username: str, company: str) -> int:
        """Pontua username por similaridade com nome da empresa (deve ser > 0 para aceitar)."""
        u = username.lower().replace('.', '').replace('_', '')
        STOPWORDS = {'de', 'da', 'do', 'e', 'em', 'a', 'o', 'the', 'clinic',
                     'clinica', 'consultorio', 'odontologica', 'salon', 'salao',
                     'restaurante', 'loja', 'studio', 'ltda', 'me', 'eireli',
                     'advogados', 'advocacia', 'associados', 'escritorio', 'dr', 'dra'}
        tokens = [t for t in re.sub(r'\W+', ' ', company.lower()).split()
                  if t not in STOPWORDS and len(t) >= 3]
        score = 0
        for token in tokens:
            if token in u:
                score += 2
            elif len(token) >= 4 and token[:4] in u:
                score += 1
        return score

    try:
        query = f'{empresa} {cidade} site:instagram.com'
        url = f"https://www.google.com/search?q={quote(query)}&num=5&hl=pt-BR"
        import random
        USER_AGENTS = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.1 Safari/605.1.15",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/120.0"
        ]
        headers = {
            "User-Agent": random.choice(USER_AGENTS)
        }
        print(f"  [GOOGLE2IG] Buscando: {empresa}")
        res = requests.get(url, timeout=10, headers=headers)

        if res.status_code == 429:
            print("  [AVISO] Google rate limit — aguardando 30s...")
            time.sleep(30)
            return

        if res.status_code != 200:
            return

        from bs4 import BeautifulSoup
        soup = BeautifulSoup(res.text, 'html.parser')

        # Extrair apenas links legítimos de tags <a> do resultado do Google
        candidates = []
        seen_users = set()
        
        for a_tag in soup.find_all('a'):
            href = a_tag.get('href', '')
            if '/url?q=' in href and 'instagram.com/' in href:
                # Extrair username
                m = re.search(r'instagram\.com/([a-zA-Z0-9_.]+)', href)
                if not m:
                    continue
                ig_user = m.group(1).rstrip('/')
                
                if ig_user.lower() in BLACKLIST_USERS or ig_user in seen_users:
                    continue
                
                seen_users.add(ig_user)
                score = _score_ig_username(ig_user, empresa)
                candidates.append((score, ig_user))
                print(f"  [GOOGLE2IG] Candidato orgânico: {ig_user} (score={score})")

        if not candidates:
            print(f"  [GOOGLE2IG] Todos os candidatos foram filtrados para: {empresa}")
            return

        candidates.sort(key=lambda x: x[0], reverse=True)
        best_score, best_user = candidates[0]

        # EXIGIR score >= 2 — Evita falsos positivos onde um stopword ou pedaço irrelevante 
        # acopla o link genérico do nicho à empresa atual (ex: um diretório).
        if best_score >= 2:
            lead["instagram"] = f"https://www.instagram.com/{best_user}"
            print(f"  [SUCESSO] Instagram via Google (score={best_score}): {lead['instagram']}")
        else:
            print(f"  [GOOGLE2IG] Score insuficiente ({best_score} < 2) para '{empresa}' — rejeitados: "
                  f"{[u for _, u in candidates[:4]]}")

        # Pausa para evitar que o Google retorne HTML em cache/genérico consecutivo
        time.sleep(2)

    except Exception as e:
        print(f"  [AVISO] Erro ao buscar Instagram via Google: {e}")


def _needs_enrichment(lead: dict) -> bool:
    return lead.get('decisor') in (None, '', 'Não identificado') or not lead.get('dores')


def enrich_with_ai(leads: list, on_progress) -> tuple[list, int]:
    """Enriquece e salva os leads que precisam.

    Retorna TODOS os leads, na mesma ordem, e quantos a IA deixou sem resposta.
    """
    results = [normalize_lead(l) for l in leads]
    pending = [i for i, l in enumerate(results) if _needs_enrichment(l)]
    batch_size, missed = 5, 0

    for start in range(0, len(pending), batch_size):
        on_progress(start / len(pending), start // batch_size + 1)
        batch = pending[start:start + batch_size]
        answers = _call_openai(_build_enrich_prompt([results[i] for i in batch])) or []
        by_name = {str(a.get('empresa', '')).lower().strip(): a
                   for a in answers if isinstance(a, dict)}

        for i in batch:
            lead = results[i]
            answer = by_name.get(str(lead['empresa']).lower().strip())
            if not answer:
                missed += 1
                continue
            # Só entra o que a IA de fato trouxe; nome e telefone continuam os originais
            news = {k: v for k, v in known_fields(answer).items()
                    if k in ('decisor', 'email', 'dores', 'reclamacao')}
            results[i] = normalize_lead({**lead, **news})
            supa.save_lead(results[i], leads[i].get('telefone'))

    return results, missed


def find_instagram(leads: list, on_progress) -> list:
    """Descobre Instagram e WhatsApp de cada lead e salva. Retorna todos, na mesma ordem."""
    results = []
    s_scraper = SocialScraper(headless=True, user=os.getenv("INSTAGRAM_USER"),
                              password=os.getenv("INSTAGRAM_PW"))
    try:
        for idx, raw_lead in enumerate(leads):
            on_progress(idx / len(leads), idx + 1)
            original_phone = raw_lead.get("telefone")
            lead = normalize_lead(raw_lead)
            _try_discover_instagram_from_website(lead)
            _try_discover_instagram_from_google(lead)
            process_instagram_contact(lead, s_scraper)
            supa.save_lead(lead, original_phone)
            # A tela usa isto para achar o lead quando o telefone muda
            lead["_telefone_anterior"] = original_phone
            results.append(lead)
            time.sleep(1)
    finally:
        s_scraper.close()
    return results


def completion_message(base: str, missed: int) -> str:
    return f"{base} {missed} lead(s) ficaram sem resposta da IA." if missed else base


def enrich_leads(task_id: int, payload: dict):
    """Executa o enriquecimento de leads com IA (OpenAI). Pula leads já enriquecidos."""
    try:
        results, missed = enrich_with_ai(
            payload.get('leads', []),
            lambda done, n: db.update_task(task_id, progress=int(done * 100),
                                           status_message=f"Enriquecendo lote {n}..."))
        db.update_task(task_id, status='completed', progress=100, results=results,
                       status_message=completion_message("Enriquecimento concluído!", missed))
    except Exception as e:
        db.handle_task_failure(task_id, str(e))  # Fix #7


def discover_instagram(task_id: int, payload: dict):
    """Fase separada: descobre Instagram via website, Google e extrai WhatsApp via SocialScraper."""
    leads = payload.get('leads', [])
    try:
        results = find_instagram(
            leads,
            lambda done, n: db.update_task(task_id, progress=int(done * 100),
                                           status_message=f"Buscando Instagram ({n}/{len(leads)})..."))
        db.update_task(task_id, status='completed', progress=100,
                       status_message="Busca de Instagram concluída!", results=results)
    except Exception as e:
        db.handle_task_failure(task_id, str(e))  # Fix #7
