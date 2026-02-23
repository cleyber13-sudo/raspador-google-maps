"""Funções utilitárias compartilhadas do SDR_Bot."""

import re
import functools

print = functools.partial(print, flush=True)


def is_mobile_brazil(phone) -> bool:
    """Verifica se um número de telefone brasileiro é celular (tem o dígito 9)."""
    if not phone or phone == "Não identificado":
        return False
    clean_phone = re.sub(r'\D', '', str(phone))
    if clean_phone.startswith('55') and len(clean_phone) > 10:
        clean_phone = clean_phone[2:]
    return len(clean_phone) == 11 and clean_phone[2] == '9'


def format_phone(phone: str) -> str:
    """Limpa e formata um número de telefone brasileiro, adicionando DDI 55 se necessário."""
    if not phone or phone == "Não identificado":
        return phone
    clean = re.sub(r'\D', '', str(phone))
    if len(clean) in (10, 11):
        clean = f"55{clean}"
    return clean


def normalize_lead(lead: dict) -> dict:
    """Padroniza chaves para minúsculo e garante valores padrão."""
    norm = {k.lower(): v for k, v in lead.items()}
    defaults = {
        "empresa": "Não identificado",
        "telefone": "Não identificado",
        "website": "Não identificado",
        "instagram": "Não identificado",
        "tipo_tel": "Não identificado",
        "decisor": "Não identificado",
        "email": "Não identificado",
        "dores": [],
        "reclamacao": "Sem reclamações recorrentes",
        "status": "Novo",
        "reviews": [],          
        "nota_google": "Não identificado",
        "avaliacoes_google": "Não identificado",
        "categoria_google": "Não identificado",
    }
    for k, v in defaults.items():
        if k not in norm or norm[k] is None or norm[k] == "None" or norm[k] == "":
            norm[k] = v

    # Ajustar tipo de telefone se identificado
    if norm["telefone"] != "Não identificado" and norm.get("tipo_tel") == "Não identificado":
        norm["tipo_tel"] = "Celular" if is_mobile_brazil(norm["telefone"]) else "Fixo"

    return norm


def extract_json_from_text(text: str):
    """Extrai JSON válido de uma resposta de IA, removendo markdown e texto extra."""
    if not text:
        return None
    text = text.strip()

    # Remover blocos de código markdown
    if "```json" in text:
        text = text.split("```json")[-1].split("```")[0].strip()
    elif "```" in text:
        parts = text.split("```")
        text = parts[1].strip() if len(parts) >= 3 else parts[-1].strip()

    # Tentar encontrar array ou objeto JSON
    for start_char, end_char in [('[', ']'), ('{', '}')]:
        start_idx = text.find(start_char)
        if start_idx != -1:
            depth = 0
            for i in range(start_idx, len(text)):
                if text[i] == start_char:
                    depth += 1
                elif text[i] == end_char:
                    depth -= 1
                    if depth == 0:
                        return text[start_idx:i + 1]

    return text
