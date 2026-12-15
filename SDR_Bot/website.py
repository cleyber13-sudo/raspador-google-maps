"""Extrai contatos do site da empresa: WhatsApp, e-mail, Instagram e CNPJ."""

import functools
import re
from urllib.parse import unquote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from links import instagram_profile, is_platform, whatsapp_number

print = functools.partial(print, flush=True)

_MAX_BYTES = 2_000_000
_EMAIL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}')
_NOT_EMAIL = re.compile(r'\.(png|jpe?g|gif|svg|webp|css|js)$|@(example|exemplo|email|dominio|domain|'
                        r'seudominio|sentry|.*\.sentry|.*wixpress|sentry-next)\b', re.I)
_CNPJ = re.compile(r'(?<!\d)\d{2}\.?\d{3}\.?\d{3}/\d{4}-?\d{2}(?!\d)')
_USEFUL_PAGE = re.compile(r'contato|contact|fale-?conosco|sobre|quem-?somos|privacidade|termos', re.I)


def is_valid_cnpj(cnpj: str) -> bool:
    digits = re.sub(r'\D', '', cnpj)
    if len(digits) != 14 or len(set(digits)) == 1:
        return False
    for size in (12, 13):
        weights = [(size - 1 - i) % 8 + 2 for i in range(size)]
        rest = sum(int(d) * w for d, w in zip(digits, weights)) % 11
        if int(digits[size]) != (0 if rest < 2 else 11 - rest):
            return False
    return True


def extract_contacts(html: str, url: str) -> dict:
    """Contatos de uma página. Só inclui o que foi achado."""
    soup = BeautifulSoup(html, 'html.parser')
    hrefs = [a['href'] for a in soup.find_all('a', href=True)]
    for tag in soup(['script', 'style', 'noscript']):
        tag.decompose()
    text = soup.get_text(' ')
    found = {}

    # O HTML inteiro entra na busca do Instagram: muitos sites o põem só no JavaScript
    profiles = [instagram_profile(u) for u in
                hrefs + re.findall(r'https?://(?:www\.)?instagram\.com/[A-Za-z0-9_.]+', html)]
    found["instagram"] = next(filter(None, profiles), "")
    found["whatsapp"] = next(filter(None, (
        whatsapp_number(u) for u in
        hrefs + re.findall(r'https?://(?:wa\.me/\d+|api\.whatsapp\.com/send/?\?[^"\'<>\s\\]+)', html))), "")

    if not is_platform(url):
        emails = [unquote(h[7:]).split('?')[0].strip() for h in hrefs if h.lower().startswith('mailto:')]
        emails = [e.lower() for e in emails + _EMAIL.findall(text)
                  if _EMAIL.fullmatch(e) and not _NOT_EMAIL.search(e)]
        domain = (urlsplit(url).hostname or "").removeprefix("www.")
        emails.sort(key=lambda e: not e.endswith("@" + domain))  # e-mail do próprio domínio primeiro
        found["email"] = emails[0] if emails else ""

        cnpjs = [re.sub(r'\D', '', c) for c in _CNPJ.findall(text) if is_valid_cnpj(c)]
        # Empresas diferentes na mesma página (ex.: agência que fez o site): não dá para saber qual é
        found["cnpj"] = cnpjs[0] if len({c[:8] for c in cnpjs}) == 1 else ""

    return {k: v for k, v in found.items() if v}


def _download(url: str) -> tuple[str, str] | None:
    """(html, url final) ou None."""
    with requests.get(url, timeout=10, stream=True, headers={"User-Agent": "Mozilla/5.0"}) as res:
        if res.status_code != 200 or "html" not in res.headers.get("Content-Type", ""):
            return None
        body = res.raw.read(_MAX_BYTES, decode_content=True)
        encoding = res.encoding if "charset" in res.headers.get("Content-Type", "").lower() else "utf-8"
        return body.decode(encoding or "utf-8", errors="replace"), res.url


def _useful_links(html: str, base: str) -> list[str]:
    host = urlsplit(base).hostname
    links = []
    for a in BeautifulSoup(html, 'html.parser').find_all('a', href=True):
        url = urljoin(base, a['href']).split('#')[0]
        if (urlsplit(url).hostname == host and url != base and url not in links
                and _USEFUL_PAGE.search(urlsplit(url).path)):
            links.append(url)
    # Contato costuma ter e-mail; privacidade e termos costumam ter CNPJ
    return sorted(links, key=lambda u: not re.search(r'conta|privacidade', u, re.I))


def visit_website(url: str) -> dict:
    """Lê a página inicial e, se faltar e-mail ou CNPJ, até 2 páginas de contato/privacidade."""
    found = {}
    try:
        page = _download(url)
        if not page:
            return found
        html, final_url = page
        found = extract_contacts(html, final_url)
        if is_platform(final_url):
            return found
        for link in _useful_links(html, final_url)[:2]:
            if "email" in found and "cnpj" in found:
                break
            extra = _download(link)
            if extra:
                found = {**extract_contacts(*extra), **found}
    except Exception as e:
        print(f"  [AVISO] Erro ao ler o site {url}: {e}")
    return found
