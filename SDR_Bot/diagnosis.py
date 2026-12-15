"""Diagnóstico do site da empresa: problemas que o dono pode conferir abrindo o próprio site.

Só entra o que foi visto. Na dúvida (site que recusou o robô, internet fora do ar), não diz
nada: um problema inventado estraga a conversa com o cliente.
"""

import re
import socket
from datetime import date
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from links import is_platform

SEM_PROBLEMAS = "Nenhum problema encontrado"
SEPARADOR = "; "

_NOT_READY = re.compile(r'em constru[çc][ãa]o|em manuten[çc][ãa]o|under construction|coming soon|'
                        r'dom[íi]nio (?:est[áa] )?(?:[àa] venda|expirado)|domain (?:is )?for sale|'
                        r'conta suspensa|account suspended|site suspenso', re.I)
_NOT_FOUND = re.compile(r'\b(404|50[0234])\b|n[ãa]o encontrad|not found|bad gateway|internal server error', re.I)
_COPYRIGHT = re.compile(r'(?:©|\(c\)|copyright).{0,60}', re.I | re.S)


def internet_works() -> bool:
    """Sem isto, uma queda da nossa internet viraria "site fora do ar" para todo mundo."""
    try:
        socket.getaddrinfo("www.google.com", 443)
        return True
    except OSError:
        return False


def _page_problems(html: str, has_whatsapp: bool, http_status: int | None,
                   lacks_https: bool, visible_text: str) -> list[str] | None:
    """Problemas vistos, ou None se a página não carregou o bastante para julgar."""
    soup = BeautifulSoup(html, 'html.parser')
    viewport = soup.find('meta', attrs={'name': re.compile('^viewport$', re.I)})
    for tag in soup(['script', 'style', 'noscript']):
        tag.decompose()
    text = ' '.join(soup.get_text(' ').split())

    if http_status and (http_status in (404, 410) or http_status >= 500) and _NOT_FOUND.search(text[:1500]):
        return [f"O link do Google leva a uma página de erro ({http_status})"]
    if len(text) < 800 and _NOT_READY.search(text):
        return ["Site em construção, suspenso ou com domínio vencido"]
    if len(text) < 200:
        return None

    problems = []
    if lacks_https:
        problems.append("Abre sem conexão segura (o navegador avisa \"Não seguro\")")
    if not viewport:
        problems.append("Não se adapta à tela do celular")
    # Botões feitos por programas de atendimento nem sempre têm um link que dê para ler
    if not has_whatsapp and not re.search('whats', html, re.I):
        problems.append("Sem botão de WhatsApp")
    # Há anos antigos escondidos no código de muitos sites: só vale o que aparece na tela
    years = [int(y) for part in _COPYRIGHT.findall(' '.join(visible_text.split())) for y in re.findall(r'\b(20[0-3]\d)\b', part)]
    if years and max(years) <= date.today().year - 3:
        problems.append(f"Parece desatualizado (rodapé de {max(years)})")
    return problems


def diagnose(page, simple_error, browser_error, has_whatsapp: bool, lacks_https: bool = False,
             visible_text: str = "") -> str:
    """Texto com os problemas, SEM_PROBLEMAS, ou "" quando não dá para saber.

    `page`: (html, url final) ou None. Os erros são os da leitura simples e os do Chrome.
    """
    if not page:
        if getattr(simple_error, "not_found", False) and internet_works():
            return "O site não abre: o endereço não existe mais"
        # Só o Chrome decide sobre o certificado: ele aceita alguns que a leitura simples recusa
        if re.search(r'ERR_CERT_|insecure certificate', str(browser_error or ""), re.I):
            return "O navegador bloqueia o site: certificado de segurança inválido"
        return ""
    html, url = page
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    if is_platform(url) or host == "instagram.com":
        return "" if "google" in host else f"Sem site próprio: usa uma página em {host}"
    problems = _page_problems(html, has_whatsapp, getattr(simple_error, "status", None),
                              lacks_https, visible_text)
    if problems is None:
        return ""
    return SEPARADOR.join(problems) or SEM_PROBLEMAS
