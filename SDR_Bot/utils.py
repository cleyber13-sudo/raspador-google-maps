"""Funções utilitárias compartilhadas do SDR_Bot."""

import re
import functools

print = functools.partial(print, flush=True)


NAO_IDENTIFICADO = "Não identificado"
SEM_SITE = "Sem site"  # conferido no Maps; diferente de "não sabemos"

# Só o usuário altera estes campos: nenhuma varredura ou IA pode gravar neles
USER_FIELDS = ("status", "ultimo_contato", "proximo_contato", "anotacoes")
# Campos que o próprio banco preenche
DB_FIELDS = ("id", "created_at", "updated_at")

# Valores que significam "não sabemos". Nunca devem sobrescrever um dado já salvo.
LEAD_DEFAULTS = {
    "empresa": NAO_IDENTIFICADO,
    "telefone": NAO_IDENTIFICADO,
    "website": NAO_IDENTIFICADO,
    "instagram": NAO_IDENTIFICADO,
    "tipo_tel": NAO_IDENTIFICADO,
    "decisor": NAO_IDENTIFICADO,
    "email": NAO_IDENTIFICADO,
    "dores": [],
    "reclamacao": "Sem reclamações recorrentes",
    "status": "Novo",
    "reviews": [],
    "nota_google": NAO_IDENTIFICADO,
    "avaliacoes_google": NAO_IDENTIFICADO,
    "categoria_google": NAO_IDENTIFICADO,
    "endereco": NAO_IDENTIFICADO,
}

_VAZIOS = (None, "", "None", "null", NAO_IDENTIFICADO, "Sem reclamações ocorrentes")


def is_valid_phone(phone) -> bool:
    """Indica se há um telefone de verdade (e não um marcador de ausência)."""
    return phone is not None and str(phone).strip() not in _VAZIOS


def _national_digits(phone) -> str:
    """Só os dígitos, sem o DDI 55. Cuidado: 55 também é DDD (Santa Maria/RS)."""
    digits = re.sub(r'\D', '', str(phone))
    if digits.startswith('55') and len(digits) in (12, 13):
        digits = digits[2:]
    if len(digits) in (11, 12) and digits[0] == '0' and digits[1:4] not in ('800', '300', '500'):
        digits = digits[1:]  # zero de longa distância: 085 3222-0000
    return digits


def is_mobile_brazil(phone) -> bool:
    """Verifica se um número de telefone brasileiro é celular (tem o dígito 9)."""
    if not is_valid_phone(phone):
        return False
    digits = _national_digits(phone)
    return len(digits) == 11 and digits[2] == '9'


def format_phone(phone: str) -> str:
    """Formato único de gravação: só dígitos, com DDI 55 quando há DDD."""
    if not is_valid_phone(phone):
        return phone
    clean = _national_digits(phone)
    if len(clean) in (10, 11) and not clean.startswith('0'):  # 0800 não leva DDI
        clean = f"55{clean}"
    return clean


def phone_variants(phone) -> list[str]:
    """Todas as grafias com que o mesmo telefone pode já estar salvo no banco."""
    if not is_valid_phone(phone):
        return []
    digits = _national_digits(phone)
    variants = {str(phone).strip(), format_phone(phone), digits}
    if len(digits) in (10, 11):
        ddd, start, end = digits[:2], digits[2:-4], digits[-4:]
        variants |= {
            f"{area}{space}{start}{sep}{end}"
            for area in (f"({ddd})", ddd)
            for space in (" ", "")
            for sep in ("-", " ", "")
        }
    elif len(digits) in (8, 9):
        variants.add(f"{digits[:-4]}-{digits[-4:]}")
    return sorted(variants)


def known_fields(lead: dict) -> dict:
    """Só os campos com informação real, seguros para gravar sobre um lead existente.

    Deixa de fora os valores padrão, os campos do usuário e do banco, e as chaves
    internas, que começam com "_".
    """
    return {
        k: v for k, v in lead.items()
        if not k.startswith("_") and k not in USER_FIELDS + DB_FIELDS
        and v not in _VAZIOS and v != [] and v != LEAD_DEFAULTS.get(k)
    }


def is_known(lead: dict, field: str) -> bool:
    """O campo tem informação real?"""
    return field in known_fields({field: lead.get(field)})


def normalize_lead(lead: dict) -> dict:
    """Padroniza chaves para minúsculo e garante valores padrão."""
    norm = {k.lower(): v for k, v in lead.items()}
    for k, v in LEAD_DEFAULTS.items():
        if norm.get(k) in (None, "None", ""):
            norm[k] = list(v) if isinstance(v, list) else v

    # Versões antigas gravavam as linhas do cartão (nome, nota, endereço) como avaliações
    if norm["reviews"] and norm["reviews"][0] == norm["empresa"]:
        norm["reviews"] = []

    norm["telefone"] = format_phone(norm["telefone"])

    # Ajustar tipo de telefone se identificado
    if is_valid_phone(norm["telefone"]) and norm["tipo_tel"] == NAO_IDENTIFICADO:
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
