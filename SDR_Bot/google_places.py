"""Avaliações pela API oficial do Google (opcional, cobrada pelo Google).

Com o Chrome com janela, o próprio Maps já traz o total e 3 comentários (main.py).
Esta API só é chamada para quem ficou sem comentários, e se GOOGLE_PLACES_API_KEY estiver no .env.
"""

import functools
import os

import requests

print = functools.partial(print, flush=True)


def is_enabled() -> bool:
    return bool(os.getenv("GOOGLE_PLACES_API_KEY"))


def fetch_reviews(place_id: str) -> dict:
    """Nota, número de avaliações e até 5 comentários, no formato do lead."""
    if not is_enabled() or not str(place_id or "").startswith("ChIJ"):
        return {}
    try:
        res = requests.get(f"https://places.googleapis.com/v1/places/{place_id}",
                           params={"languageCode": "pt-BR"}, timeout=15,
                           headers={"X-Goog-Api-Key": os.environ["GOOGLE_PLACES_API_KEY"],
                                    "X-Goog-FieldMask": "rating,userRatingCount,reviews"})
        res.raise_for_status()
        data = res.json()
    except (requests.RequestException, ValueError) as e:
        print(f"  [AVISO] API do Google Places falhou: {e}")
        return {}
    found = {}
    if data.get("rating"):
        found["nota_google"] = f"{data['rating']:.1f}".replace(".", ",")
    if data.get("userRatingCount"):
        found["avaliacoes_google"] = str(data["userRatingCount"])
    reviews = [f"{r.get('rating')} estrelas: {r['text']['text']}"
               for r in data.get("reviews", []) if r.get("text", {}).get("text")]
    if reviews:
        found["reviews"] = reviews
    return found
