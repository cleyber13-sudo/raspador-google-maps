"""Classifica links: site próprio, Instagram, WhatsApp ou nada que interesse."""

import re
from urllib.parse import parse_qs, unquote, urlsplit

from utils import format_phone

# Caminhos do Instagram que não são perfis
_IG_NOT_PROFILE = {
    'explore', 'accounts', 'p', 'reel', 'reels', 'stories', 'about', 'tv', 'share', 'sharer',
    'directory', 'static', 'developer', 'help', 'press', 'legal', 'privacy', 'safety', 'blog',
    'jobs', 'api', 'oauth', 'challenge', 'login', 'create_account', 'web', 'download',
}
# Páginas de terceiros: servem de link, mas CNPJ e e-mail nelas são da plataforma
_PLATFORMS = ("facebook.com", "linktr.ee", "doctoralia.com.br", "ifood.com.br", "google.com",
              "google.com.br", "youtube.com", "tiktok.com", "twitter.com", "x.com", "linkedin.com",
              "bit.ly", "bio.site", "linkbio.co", "bio.link", "wa.link", "tripadvisor.com.br", "getninjas.com.br", "lnk.bio", "beacons.ai", "goo.gl",
              "tagme.com.br")


def _host_in(host: str, domains) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def is_platform(url: str) -> bool:
    return _host_in((urlsplit(url).hostname or "").lower(), _PLATFORMS)


def instagram_profile(url: str) -> str:
    """URL limpa do perfil, ou "" se o link não é de um perfil."""
    match = re.search(r'instagram\.com/([A-Za-z0-9_.]{2,30})', url)
    user = match.group(1).rstrip('.') if match else ""
    return f"https://www.instagram.com/{user}" if user and user.lower() not in _IG_NOT_PROFILE else ""


def whatsapp_number(url: str) -> str:
    """Telefone brasileiro de um link wa.me / api.whatsapp.com, ou ""."""
    parts = urlsplit(unquote(url))
    host = (parts.hostname or "").lower()
    if host == "wa.me":
        raw = parts.path.strip("/").split("/")[0]
    elif _host_in(host, ("whatsapp.com",)):
        raw = parse_qs(parts.query).get("phone", [""])[0]
    else:
        return ""
    digits = re.sub(r'\D', '', raw)
    # O link exige o DDI. Sem o 55, só aceita o que tem cara de celular brasileiro (DDD + 9)
    return format_phone(digits) if re.fullmatch(r'55\d{10,11}|\d{2}9\d{8}', digits) else ""


def classify_link(href: str) -> tuple[str, str]:
    """Retorna (tipo, valor), com tipo em website | instagram | whatsapp | ''."""
    parts = urlsplit(href)
    host = (parts.hostname or "").lower()
    if _host_in(host, ("google.com", "google.com.br")) and parts.path == "/url":
        target = parse_qs(parts.query).get("q", [""])[0]
        return classify_link(target) if target.startswith("http") else ("", "")
    if parts.scheme not in ("http", "https"):
        return "", ""
    if _host_in(host, ("instagram.com",)):
        profile = instagram_profile(href)
        return ("instagram", profile) if profile else ("", "")
    if host == "wa.me" or _host_in(host, ("whatsapp.com",)):
        number = whatsapp_number(href)
        return ("whatsapp", number) if number else ("", "")
    if _host_in(host, ("facebook.com", "google.com", "google.com.br")):
        return "", ""
    return "website", href
