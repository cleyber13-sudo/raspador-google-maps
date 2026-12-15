"""Raspador do Google Maps."""

import functools
import re
import time
from urllib.parse import quote

from browser import maps_headless, new_chrome
from links import classify_link
from utils import NAO_IDENTIFICADO, SEM_SITE, is_valid_phone

print = functools.partial(print, flush=True)


class MapsPageError(Exception):
    """A página não é a esperada (bloqueio ou mudança do Google). Repetir não resolve."""


# Lê todos os cartões de uma vez: mais rápido e sem elementos que "somem" no meio da leitura
_CARDS_JS = """
return [...document.querySelectorAll("div[role='feed'] div[role='article']")].map(c => ({
    nome: c.getAttribute('aria-label') || '',
    texto: c.innerText,
    nota: c.querySelector("[role='img'][aria-label*='estrela']")?.getAttribute('aria-label') || '',
    links: [...c.querySelectorAll('a[href]')].map(a => a.href),
}));
"""

# Botão "Aceitar tudo" da tela de cookies do Google (o 1º formulário aceita; o 2º recusa)
_CONSENT_JS = """
const b = [...document.querySelectorAll("button, input[type=submit]")].find(e =>
    /^(aceitar tudo|accept all|tout accepter|alle akzeptieren|acepto todo|aceptar todo)$/i
        .test((e.innerText || e.value || e.getAttribute('aria-label') || '').trim()));
if (!b) return false;
b.click();
return true;
"""

_PANEL_JS = r"""
const main = [...document.querySelectorAll("div[role='main']")]
    .filter(m => m.querySelector('[data-item-id]')).pop();
if (!main) return null;
return {
    nome: main.getAttribute('aria-label') || main.querySelector('h1')?.innerText || '',
    nota: main.querySelector("[role='img'][aria-label*='estrela']")?.getAttribute('aria-label') || '',
    categoria: main.querySelector("button[jsaction*='category']")?.innerText || '',
    itens: [...main.querySelectorAll('[data-item-id]')].map(e => ({
        id: e.dataset.itemId, rotulo: e.getAttribute('aria-label') || '', href: e.href || '',
    })),
    avaliacoes: [...main.querySelectorAll("[role='img'][aria-label]")]
        .map(e => e.getAttribute('aria-label').match(/^([\d.]+) avalia/)?.[1]).find(Boolean) || '',
    // Só nota e texto: o nome de quem avaliou não interessa e é dado pessoal
    linhas: main.innerText.split('\n').slice(0, 60),
    comentarios: [...main.querySelectorAll('[data-review-id]')]
        .filter(e => !e.parentElement.closest('[data-review-id]')).map(e => ({
            nota: e.querySelector("[role='img'][aria-label*='estrela']")?.getAttribute('aria-label') || '',
            texto: (e.querySelector(':scope [lang] span') || e.querySelector(':scope [lang]'))?.innerText || '',
        })).filter(c => c.texto),
};
"""

_SCROLL_DOWN_JS = "const f = document.querySelector(\"div[role='feed']\"); if (f) f.scrollTop = f.scrollHeight;"
_SCROLL_UP_JS = "const f = document.querySelector(\"div[role='feed']\"); if (f) f.scrollTop -= 800;"
_LIST_ENDED_JS = ("return /final da lista/i.test("
                  "document.querySelector(\"div[role='feed']\")?.innerText.slice(-300) || '');")

_PHONE = re.compile(r'0[358]00[\s-]?\d{3}[\s-]?\d{4}|(?:\(?\d{2}\)?\s?)?9?\d{4}-\d{4}')
# Linha de situação. O nome da empresa também pode conter "fechada", por isso o começo exato
_CLOSED_LINE = re.compile(r'^(?:fechad[oa] )?(permanente|temporaria)mente(?: fechad[oa])?(?=$|\s*[·⋅])', re.I)
FUNCIONANDO = "Funcionando"
FECHADA_TEMPORARIAMENTE = "Fechada temporariamente"
FECHADA_PERMANENTEMENTE = "Fechada permanentemente"

_RATING = re.compile(r'(\d[.,]\d)')
_RATING_LINE = re.compile(r'^(\d[.,]\d)(?:\s*\(([\d.]+)\))?$')


def place_id_from_url(url: str) -> str:
    """Código que identifica o local no Google (diferente para cada filial)."""
    match = re.search(r'!19s(ChIJ[\w-]+)', url) or re.search(r'!1s(0x[0-9a-f]+:0x[0-9a-f]+)', url)
    return match.group(1) if match else ""


def _without_icons(text: str) -> str:
    """Remove os ícones do Google, que são caracteres de uso privado."""
    return re.sub(r'[\ue000-\uf8ff]', '', text).strip()


def _apply_link(lead: dict, href: str):
    kind, value = classify_link(href)
    if kind == "instagram" and lead["instagram"] == NAO_IDENTIFICADO:
        lead["instagram"] = value
    elif kind == "website" and not lead["website"].startswith("http"):
        lead["website"] = value
    elif kind == "whatsapp" and not is_valid_phone(lead["telefone"]):
        lead["telefone"] = value


def status_from_lines(lines) -> str:
    for line in lines:
        match = _CLOSED_LINE.match(line.strip())
        if match:
            return FECHADA_PERMANENTEMENTE if match.group(1).lower() == "permanente" else FECHADA_TEMPORARIAMENTE
    return FUNCIONANDO


def parse_card(card: dict) -> dict | None:
    """Transforma um cartão da lista em lead."""
    lines = [_without_icons(l) for l in card["texto"].split("\n")]
    lines = [l for l in lines if l]
    nome = card["nome"].strip() or (lines[0] if lines else "")
    if len(nome) < 2:
        return None

    lead = dict.fromkeys(("telefone", "nota_google", "avaliacoes_google", "categoria_google",
                          "endereco", "website", "instagram"), NAO_IDENTIFICADO)
    lead["empresa"] = nome
    if card["texto"]:
        lead["situacao_google"] = status_from_lines(l for l in lines if l != nome)

    rating = _RATING.search(card.get("nota", ""))
    if rating:
        lead["nota_google"] = rating.group(1)

    for line in lines:
        if line == nome:
            continue
        rating_line = _RATING_LINE.match(line)
        if rating_line:
            lead["nota_google"] = rating_line.group(1)
            lead["avaliacoes_google"] = rating_line.group(2) or NAO_IDENTIFICADO
            continue
        phone = _PHONE.search(line)
        if phone and lead["telefone"] == NAO_IDENTIFICADO:
            lead["telefone"] = phone.group()
        # "Dentista · Av. Exemplo, 100": a 1ª linha com "·" que não é horário
        is_hours = re.match(r'(Aberto|Fechado|Abre|Fecha|Permanentemente|Temporariamente)', line)
        if "·" in line and not phone and not is_hours and lead["categoria_google"] == NAO_IDENTIFICADO:
            parts = [p.strip() for p in line.split("·") if p.strip()]
            if parts:
                lead["categoria_google"] = parts[0]
            if len(parts) > 1:
                lead["endereco"] = parts[-1]

    lead["maps_url"] = next((l for l in card["links"] if "/maps/place/" in l), "")
    lead["place_id"] = place_id_from_url(lead["maps_url"])
    for href in card["links"]:
        _apply_link(lead, href)
    return lead


def apply_panel(lead: dict, panel: dict):
    """Completa o lead com o painel da empresa, que tem telefone, site e endereço."""
    rating = _RATING.search(panel["nota"])
    if rating:
        lead["nota_google"] = rating.group(1)
    if panel["categoria"]:
        lead["categoria_google"] = panel["categoria"]
    # O painel mostra "Reivindicar esta empresa" quando ninguém administra o perfil
    lead["perfil_sem_dono"] = any(item["id"] == "merchant" for item in panel["itens"])
    if panel.get("linhas"):
        lead["situacao_google"] = status_from_lines(
            l for l in map(_without_icons, panel["linhas"]) if l != lead["empresa"])
    if panel.get("avaliacoes"):
        lead["avaliacoes_google"] = panel["avaliacoes"]
    if panel.get("comentarios"):
        lead["reviews"] = [f"{c['nota'].strip()}: {' '.join(c['texto'].split())}" for c in panel["comentarios"]]
    for item in panel["itens"]:
        if item["id"].startswith("phone:tel:"):
            lead["telefone"] = item["id"].removeprefix("phone:tel:")
        elif item["id"] == "address":
            lead["endereco"] = _without_icons(item["rotulo"].split(":", 1)[-1])
            # "..., Fortaleza - CE, 60170-002": o Maps mistura empresas de cidades vizinhas
            city = re.search(r'([^,]+) - ([A-Z]{2})(?:, \d{5}-?\d{3})?$', lead["endereco"])
            if city:
                lead["cidade"], lead["estado"] = city.group(1).strip(), city.group(2)
        elif item["id"] == "authority":
            _apply_link(lead, item["href"])
    if not lead["website"].startswith("http"):
        lead["website"] = SEM_SITE  # olhamos o painel e não há: é diferente de "não sabemos"


class GoogleMapsScraper:
    """Um Chrome que faz várias buscas. Usar com `with`, para sempre fechar o navegador."""

    def __init__(self, headless=None):
        self.driver = new_chrome(maps_headless() if headless is None else headless)
        self.closed = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.driver.quit()

    def _wait_for(self, read, timeout):
        """Repete `read` até devolver algo verdadeiro ou o tempo acabar."""
        deadline = time.monotonic() + timeout
        while True:
            value = read()
            if value or time.monotonic() > deadline:
                return value
            time.sleep(0.3)

    def _check_blocked(self):
        url = self.driver.current_url
        if "consent.google" in url:
            raise MapsPageError("O Google mostrou a tela de cookies e não consegui aceitá-la. "
                                "A página pode ter mudado: o raspador precisa ser atualizado (_CONSENT_JS em main.py).")
        if "/sorry/" in url:
            raise MapsPageError("O Google pediu uma verificação e bloqueou a busca. "
                                "Espere algumas horas antes de tentar de novo.")

    def _cards(self):
        return self.driver.execute_script(_CARDS_JS)

    def _panel(self):
        return self.driver.execute_script(_PANEL_JS)

    def _full_panel(self):
        """Painel com os comentários, que aparecem um pouco depois do resto."""
        panel = self._wait_for(self._panel, 10)
        if panel and panel.get("avaliacoes") and not panel.get("comentarios"):
            self._wait_for(lambda: (self._panel() or {}).get("comentarios"), 4)
            panel = self._panel() or panel
        return panel

    def _accept_consent(self) -> bool:
        """Aceita a tela de cookies que o Google mostra a quem acessa da Europa (ex.: VPS na França)."""
        if "consent.google" not in self.driver.current_url:
            return False
        clicked = self.driver.execute_script(_CONSENT_JS)
        if clicked:
            self._wait_for(lambda: "consent.google" not in self.driver.current_url, 10)
        return bool(clicked)

    def _open_search(self, query):
        """Abre a busca e devolve os primeiros cartões ([] = nenhum resultado de verdade)."""
        url = f"https://www.google.com.br/maps/search/{quote(query)}?hl=pt-BR"
        self.driver.get(url)
        if self._accept_consent() and "/maps/" not in self.driver.current_url:
            self.driver.get(url)
        cards = self._wait_for(lambda: self._cards() or self._panel(), 15)
        self._check_blocked()
        if isinstance(cards, dict):  # só um resultado: o Maps abre direto a empresa
            url = self.driver.current_url
            return [{"nome": cards["nome"], "texto": "", "nota": cards["nota"], "links": [url]}]
        if cards:
            return cards
        text = self.driver.execute_script("return document.body.innerText").lower()
        if re.search(r'não (foi possível |é possível |conseguiu |consegue |pode )?encontr|nenhum resultado', text):
            return []
        raise MapsPageError("Não reconheci a página do Google Maps: ela pode ter mudado. "
                            "O raspador precisa ser atualizado (seletores em main.py).")

    def _collect(self, query, wanted, delay, seen, on_scroll):
        """Rola a lista até ter `wanted` empresas novas ou a lista acabar."""
        found, closed = {}, {}
        cards = self._open_search(query)
        stalled = 0
        while True:
            for card in cards:
                lead = parse_card(card)
                if lead:
                    key = lead["place_id"] or (lead["empresa"], lead["endereco"])
                    if key not in seen:
                        is_closed = lead.get("situacao_google") == FECHADA_PERMANENTEMENTE
                        (closed if is_closed else found).setdefault(key, lead)
            on_scroll(min(len(found), wanted), wanted)
            if len(found) >= wanted or stalled >= 4 or len(cards) < 2:
                break
            if stalled and self.driver.execute_script(_LIST_ENDED_JS):
                break
            before = len(cards)
            if stalled:  # já estamos no fim: sem subir antes, a página não percebe a rolagem
                self.driver.execute_script(_SCROLL_UP_JS)
                time.sleep(0.5)
            self.driver.execute_script(_SCROLL_DOWN_JS)
            self._wait_for(lambda: len(self._cards()) > before, delay * (1 + stalled))
            cards = self._cards()
            stalled = 0 if len(cards) > before else stalled + 1
        selected = dict(list(found.items())[:wanted])
        seen.update(selected)
        seen.update(closed)
        self.closed.extend(closed.values())
        return list(selected.values())

    def run(self, query, max_leads=20, scroll_delay=2, modo_rapido=True, seen=None,
            on_scroll=lambda done, total: None, on_detail=lambda done, total: None):
        """Faz uma busca. `seen` guarda os locais já vistos em buscas anteriores.

        As que fecharam de vez não são devolvidas: ficam em `self.closed`.
        """
        self.closed = []
        leads = self._collect(query, max_leads, scroll_delay, set() if seen is None else seen, on_scroll)

        # No modo rápido, só abre o painel de quem ficou sem telefone
        to_open = [l for l in leads if l["maps_url"]
                   and (not modo_rapido or not is_valid_phone(l["telefone"]))]
        unreadable = 0
        for idx, lead in enumerate(to_open):
            on_detail(idx, len(to_open))
            try:
                self.driver.get(lead["maps_url"])
                panel = self._full_panel()
            except Exception as e:
                print(f"  [AVISO] Erro ao abrir {lead['empresa']}: {e}")
                panel = None
            self._check_blocked()
            if panel:
                apply_panel(lead, panel)
            else:
                unreadable += 1
        if len(to_open) >= 5 and unreadable == len(to_open):
            raise MapsPageError("Não consegui ler o painel de nenhuma empresa: o Google Maps "
                                "pode ter mudado (seletores em main.py).")
        self.closed += [l for l in leads if l.get("situacao_google") == FECHADA_PERMANENTEMENTE]
        return [l for l in leads if l.get("situacao_google") != FECHADA_PERMANENTEMENTE]


if __name__ == "__main__":
    with GoogleMapsScraper() as bot:
        for item in bot.run("Clínicas em Fortaleza", max_leads=5, modo_rapido=False):
            print(item)
