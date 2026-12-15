"""Extrai contatos do site da empresa: WhatsApp, e-mail, Instagram e CNPJ."""

import functools
import re
import time
from urllib.parse import unquote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from browser import new_chrome
from diagnosis import diagnose
from links import instagram_profile, is_platform, whatsapp_number
from safe_http import check_public, public_session

print = functools.partial(print, flush=True)

_MAX_BYTES = 2_000_000
_EMAIL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}')
_NOT_EMAIL = re.compile(r'\.(png|jpe?g|gif|svg|webp|css|js)$|@(example|exemplo|email|dominio|domain|'
                        r'seudominio|sentry|.*\.sentry|.*wixpress|sentry-next|wix\.com|shopify|cloudflare|w3\.org)\b', re.I)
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


# Página de verificação anti-robô (Cloudflare e parecidos) no lugar do site: não é o conteúdo dele
_BOT_CHALLENGE = re.compile(r'challenges\.cloudflare\.com|cf-chl-|<title>\s*(just a moment|um momento|'
                            r'attention required! \| cloudflare|checking your browser)', re.I)


def is_bot_challenge(html: str) -> bool:
    return bool(_BOT_CHALLENGE.search(html[:50000]))


class SiteBlocked(Exception):
    """O site mostrou uma verificação anti-robô: não deu para ver o conteúdo dele."""


class SiteError(Exception):
    def __init__(self, status: int):
        super().__init__(f"erro {status}")
        self.status = status


def _download(url: str) -> tuple[str, str] | None:
    """(html, url final) ou None."""
    check_public(url)
    with public_session() as session, session.get(url, timeout=10, stream=True) as res:
        if res.status_code >= 400:
            if res.headers.get("cf-mitigated") or is_bot_challenge(res.text[:50000]):
                raise SiteBlocked("o site exige uma verificação anti-robô")
            raise SiteError(res.status_code)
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


class SiteBrowser:
    """Chrome sem janela para sites montados em JavaScript. Só abre quando é usado pela primeira vez.

    É separado do Chrome do Instagram, que está com a conta do usuário aberta.
    """

    def __init__(self):
        self._driver = None
        self._broken = False
        self.visible_text = ""  # da última página lida: só o que aparece na tela

    def close(self):
        driver, self._driver = self._driver, None
        if driver:
            try:
                driver.quit()
            except Exception as e:
                print(f"  [AVISO] Erro ao fechar o Chrome dos sites: {e}")

    def read(self, url: str) -> tuple[str, str] | None:
        """(html, url final) depois de a página ser montada, ou None."""
        if self._broken:
            return None
        check_public(url)
        if not self._driver:
            try:
                self._driver = new_chrome(headless=True, block_downloads=True)
            except Exception as e:
                self._broken = True
                print(f"  [AVISO] Não consegui abrir o Chrome para ler sites: {e}")
                return None
        try:
            self._driver.get(url)
            deadline = time.monotonic() + 5
            while True:
                html, final_url = self._driver.page_source, self._driver.current_url
                if "whatsapp" in extract_contacts(html, final_url) or time.monotonic() > deadline:
                    break
                time.sleep(0.7)
            self.visible_text = self._driver.execute_script("return document.body?.innerText || ''")
        except Exception:
            self.close()  # pode ter travado: o próximo site abre outro
            raise
        check_public(final_url)  # o site pode ter redirecionado
        if is_bot_challenge(html):
            raise SiteBlocked("o site exige uma verificação anti-robô")
        return html, final_url


def _lacks_https(url: str) -> bool:
    """O endereço sem https só é um problema se a versão segura não existir: o Chrome a tenta primeiro."""
    if not url.startswith("http://"):
        return False
    _, error = _try_read(_download, "https://" + url.removeprefix("http://"))
    return isinstance(error, requests.ConnectionError) and not isinstance(error, requests.Timeout)


def _try_read(read, url: str) -> tuple[tuple[str, str] | None, Exception | None]:
    """(página, erro)."""
    try:
        return read(url), None
    except Exception as e:
        print(f"  [AVISO] Erro ao ler o site {url}: {str(e).splitlines()[0][:200] if str(e) else type(e).__name__}")
        return None, e


def visit_website(url: str, browser: SiteBrowser | None = None) -> dict:
    """Lê a página inicial e, se faltar e-mail ou CNPJ, até 2 páginas de contato/privacidade.

    Com `browser`, abre também no Chrome a página em que faltou WhatsApp ou Instagram e
    inclui o diagnóstico do site.
    """
    page, simple_error = _try_read(_download, url)
    found = extract_contacts(*page) if page else {}
    browser_error, rendered = None, None
    if browser and not (page and is_platform(page[1])) and not {"whatsapp", "instagram"} <= found.keys():
        rendered, browser_error = _try_read(browser.read, url)
        if rendered:
            found = {**extract_contacts(*rendered), **found}
            page = rendered
    if page and not is_platform(page[1]):
        for link in _useful_links(*page)[:2]:
            if "email" in found and "cnpj" in found:
                break
            extra, _ = _try_read(_download, link)
            if extra:
                found = {**extract_contacts(*extra), **found}
    # Página que só a leitura simples viu pode estar incompleta: não serve para apontar problemas
    reliable = page and (rendered or is_platform(page[1]) or {"whatsapp", "instagram"} <= found.keys())
    if browser and (reliable or not page):
        result = diagnose(page, simple_error, browser_error, "whatsapp" in found,
                          bool(page) and _lacks_https(page[1]), browser.visible_text if rendered else "")
        if result:
            found["diagnostico_site"] = result
    return found
