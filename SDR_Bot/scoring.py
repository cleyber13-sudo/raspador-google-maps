"""Pontuação do lead: quanto maior, mais vale a pena falar primeiro.

Ajuste os pesos ao que você vende. Ex.: se não vende sites, zere "sem_site".
"""

from utils import SEM_SITE, is_known, is_mobile_brazil

PESOS = {
    "celular": 30,          # dá para chamar no WhatsApp
    "sem_site": 20,         # confirmado no Maps que não tem site
    "nota_baixa": 15,       # nota menor que NOTA_BAIXA
    "reclamacao": 10,       # a IA achou reclamação em avaliações reais
    "decisor": 15,          # sabemos com quem falar
    "email": 5,
    "instagram": 5,
}
NOTA_BAIXA = 4.2

_MOTIVOS = {
    "celular": "Tem celular", "sem_site": "Não tem site", "nota_baixa": "Nota baixa no Google",
    "reclamacao": "Tem reclamação", "decisor": "Decisor conhecido", "email": "Tem e-mail",
    "instagram": "Tem Instagram",
}


def _rating(lead) -> float | None:
    try:
        return float(str(lead.get("nota_google")).replace(",", "."))
    except ValueError:
        return None


def score_lead(lead: dict) -> tuple[int, list[str]]:
    """Retorna (pontos de 0 a 100, motivos)."""
    rating = _rating(lead)
    facts = {
        "celular": is_mobile_brazil(lead.get("telefone")),
        "sem_site": lead.get("website") == SEM_SITE,
        "nota_baixa": rating is not None and rating < NOTA_BAIXA,
        "reclamacao": is_known(lead, "reclamacao"),
        "decisor": is_known(lead, "decisor"),
        "email": is_known(lead, "email"),
        "instagram": is_known(lead, "instagram"),
    }
    hits = [key for key, is_true in facts.items() if is_true]
    return round(100 * sum(PESOS[k] for k in hits) / sum(PESOS.values())), [_MOTIVOS[k] for k in hits]
