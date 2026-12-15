"""Testes da planilha Excel: formatação, links e proteção contra fórmulas vindas de sites de terceiros."""

import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openpyxl import load_workbook  # noqa: E402

from planilha import gerar_xlsx  # noqa: E402


class PlanilhaTest(unittest.TestCase):
    def ler(self, colunas, linhas):
        return load_workbook(io.BytesIO(gerar_xlsx(colunas, linhas))).active

    def test_cabecalho_valores_e_links(self):
        ws = self.ler(["Pontuação", "Empresa", "Website", "Nota"],
                      [[87, "Padaria São João", "https://padaria.com.br", "4,9"], [None, "Sem site", "", True]])
        self.assertEqual([c.value for c in ws[1]], ["Pontuação", "Empresa", "Website", "Nota"])
        self.assertTrue(ws["A1"].font.bold)
        self.assertEqual(ws["A2"].value, 87)  # número continua número (dá para ordenar e somar)
        self.assertEqual(ws["B2"].value, "Padaria São João")
        self.assertEqual(ws["C2"].hyperlink.target, "https://padaria.com.br")
        self.assertEqual(ws["D3"].value, "Sim")
        self.assertEqual(ws.freeze_panes, "A2")
        self.assertIsNotNone(ws.auto_filter.ref)

    def test_texto_nunca_vira_formula(self):
        ws = self.ler(["Reclamação", "Telefone"], [['=HYPERLINK("http://mal.com","x")', "+55 85 99999-0000"]])
        self.assertEqual(ws["A2"].value, '\'=HYPERLINK("http://mal.com","x")')
        self.assertEqual(ws["A2"].data_type, "s")
        self.assertEqual(ws["B2"].value, "'+55 85 99999-0000")

    def test_planilha_vazia_e_caracteres_invalidos(self):
        ws = self.ler(["Empresa"], [["Loja\x00\x07 X"]])
        self.assertEqual(ws["A2"].value, "Loja X")
        self.assertEqual(self.ler(["Empresa"], []).max_row, 1)


if __name__ == "__main__":
    unittest.main()
