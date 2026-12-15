"""Pontuação do lead: quanto maior, mais vale a pena falar primeiro.

Ajuste os pesos ao que você vende. Ex.: se não vende sites, zere "sem_site".
"""

from datetime import date, timedelta

from diagnosis import SEM_PROBLEMAS
from utils import SEM_SITE, is_known, is_mobile_brazil

PESOS = {
    "celular": 30,          # dá para chamar no WhatsApp
    "sem_site": 20,         # confirmado no Maps que não tem site
    "site_com_problema": 15,  # visto no diagnóstico do site (não soma com "sem_site")
    "sem_dono": 15,         # ninguém administra o perfil no Google
    "nova": 10,             # aberta há menos de 1 ano, ou com poucas avaliações
    "nota_baixa": 15,       # nota menor que NOTA_BAIXA
    "reclamacao": 10,       # a IA achou reclamação em avaliações reais
    "decisor": 15,          # sabemos com quem falar
    "email": 5,
    "instagram": 5,
}
NOTA_BAIXA = 4.2
POUCAS_AVALIACOES = 10

_MOTIVOS = {
    "celular": "Tem celular", "sem_site": "Não tem site", "nota_baixa": "Nota baixa no Google",
    "site_com_problema": "Site com problema", "sem_dono": "Perfil sem dono", "nova": "Pode ser nova",
    "reclamacao": "Tem reclamação", "decisor": "Decisor conhecido", "email": "Tem e-mail",
    "instagram": "Tem Instagram",
}


def _rating(lead) -> float | None:
    try:
        return float(str(lead.get("nota_google")).replace(",", "."))
    except ValueError:
        return None


def _may_be_new(lead) -> bool:
    """A data de abertura, quando há, vale mais que o número de avaliações."""
    if lead.get("data_abertura"):
        try:
            return date.fromisoformat(str(lead["data_abertura"])[:10]) > date.today() - timedelta(days=365)
        except ValueError:
            pass
    reviews = str(lead.get("avaliacoes_google") or "").replace(".", "")
    return reviews.isdigit() and int(reviews) <= POUCAS_AVALIACOES


def score_lead(lead: dict) -> tuple[int, list[str]]:
    """Retorna (pontos de 0 a 100, motivos)."""
    situation = lead.get("situacao_google") or ""
    if situation == "Fechada permanentemente":
        return 0, [situation]
    rating = _rating(lead)
    facts = {
        "celular": is_mobile_brazil(lead.get("telefone")),
        "sem_site": lead.get("website") == SEM_SITE,
        "site_com_problema": bool(lead.get("diagnostico_site")) and lead["diagnostico_site"] != SEM_PROBLEMAS
        and lead.get("website") != SEM_SITE,
        "sem_dono": lead.get("perfil_sem_dono") is True,
        "nova": _may_be_new(lead),
        "nota_baixa": rating is not None and rating < NOTA_BAIXA,
        "reclamacao": is_known(lead, "reclamacao"),
        "decisor": is_known(lead, "decisor"),
        "email": is_known(lead, "email"),
        "instagram": is_known(lead, "instagram"),
    }
    hits = [key for key, is_true in facts.items() if is_true]
    # Não dá para não ter site e ter um site com problema: só o maior conta para o máximo
    best = sum(PESOS.values()) - min(PESOS["sem_site"], PESOS["site_com_problema"])
    reasons = [_MOTIVOS[k] for k in hits]
    if situation == "Fechada temporariamente":
        reasons.append(situation)
    return round(100 * sum(PESOS[k] for k in hits) / best), reasons
