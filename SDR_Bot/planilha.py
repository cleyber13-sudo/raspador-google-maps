"""Monta a planilha Excel (.xlsx) da exportação de leads.

As colunas e os valores vêm prontos do front-end (lead.ts), o mesmo lugar que define
o que aparece na tela; aqui só se cuida da formatação.
"""

import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROXO = "4F46E5"
_URL = re.compile(r"^https?://", re.I)
_INVALIDO = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # caracteres que o Excel não aceita
_FORMULA = ("=", "+", "-", "@")  # texto que o Excel executaria como fórmula
LARGURA_MAX = 60


def _celula(valor):
    """Número continua número; texto é limpo e nunca vira fórmula."""
    if valor is None or isinstance(valor, bool):
        return "" if valor is None else ("Sim" if valor else "Não")
    if isinstance(valor, (int, float)):
        return valor
    texto = _INVALIDO.sub("", str(valor))[:32000]
    if texto.startswith(_FORMULA) and not re.fullmatch(r"[+-]?\d[\d.,]*", texto):
        texto = "'" + texto
    return texto


def gerar_xlsx(colunas: list[str], linhas: list[list], titulo: str = "Leads") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\[\]:*?/\\]", "", titulo)[:31] or "Leads"

    ws.append([str(c) for c in colunas])
    for linha in linhas:
        ws.append([_celula(v) for v in linha])

    borda = Border(bottom=Side(style="thin", color="E2E8F0"))
    for cel in ws[1]:
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor=ROXO)
        cel.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
    ws.row_dimensions[1].height = 30

    larguras = [len(str(c)) for c in colunas]
    for linha in ws.iter_rows(min_row=2):
        for i, cel in enumerate(linha):
            texto = str(cel.value or "")
            larguras[i] = max(larguras[i], min(len(texto), LARGURA_MAX))
            cel.alignment = Alignment(vertical="top", wrap_text=len(texto) > LARGURA_MAX)
            cel.border = borda
            if _URL.match(texto):
                cel.hyperlink = texto
                cel.font = Font(color=ROXO, underline="single")

    for i, largura in enumerate(larguras, start=1):
        ws.column_dimensions[get_column_letter(i)].width = largura + 3
    ws.freeze_panes = "A2"
    if linhas:
        ws.auto_filter.ref = ws.dimensions

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
