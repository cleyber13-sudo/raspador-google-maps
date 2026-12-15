"""Testes de perfil sem dono, empresa fechada ou nova e diagnóstico do site. Sem internet."""

import os
import sys
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import diagnosis  # noqa: E402
import main  # noqa: E402
import safe_http  # noqa: E402
import supabase_client as supa  # noqa: E402
import website  # noqa: E402
from scoring import score_lead  # noqa: E402
from utils import known_fields, normalize_lead  # noqa: E402

TEXT = "Cuidamos do seu sorriso com carinho e tecnologia. " * 8
GOOD = f'<meta name="viewport" content="width=device-width"><p>{TEXT}</p><footer>© 2015 - {date.today().year}</footer>'
URL = "https://clinica.example/"


def panel(*ids, linhas=()):
    return {"nota": "", "categoria": "", "linhas": list(linhas),
            "itens": [{"id": i, "rotulo": "", "href": ""} for i in ids]}


class Situacao(unittest.TestCase):
    def card(self, nome, *lines):
        return main.parse_card({"nome": nome, "texto": "\n".join((nome,) + lines), "nota": "", "links": []})

    def test_fechada_pela_linha_e_nao_pelo_nome(self):
        self.assertEqual(self.card("Bar X", "4,0(12)", "Permanentemente fechado")["situacao_google"],
                         main.FECHADA_PERMANENTEMENTE)
        self.assertEqual(self.card("Bar X", "Temporariamente fechado · (85) 3222-0000")["situacao_google"],
                         main.FECHADA_TEMPORARIAMENTE)
        for nome, linha in (("loja fechada permanente", "4,0(12)"), ("Bar X", "Fechado · Abre às 18:00"),
                            ("Bar X", "Permanentemente fechado aos domingos")):
            self.assertEqual(self.card(nome, linha)["situacao_google"], main.FUNCIONANDO)

    def test_fechada_de_vez_nao_vira_lead(self):
        cards = [{"nome": n, "texto": f"{n}\n{t}\n(85) 3222-000{i}", "nota": "", "links": []}
                 for i, (n, t) in enumerate((("Bar A", "Permanentemente fechado"), ("Bar B", "Aberto"), ("Bar C", "Aberto")))]
        bot = main.GoogleMapsScraper.__new__(main.GoogleMapsScraper)
        bot._open_search, bot.closed = lambda q: cards, []
        self.assertEqual([l["empresa"] for l in bot.run("q", max_leads=2)], ["Bar B", "Bar C"])
        self.assertEqual([l["empresa"] for l in bot.closed], ["Bar A"])

    def test_perfil_sem_dono(self):
        for ids, expected in ((("address", "merchant"), True), (("address",), False)):
            lead = self.card("Bar X", "4,0(12)")
            self.assertNotIn("perfil_sem_dono", lead)  # só o painel diz
            main.apply_panel(lead, panel(*ids))
            self.assertIs(lead["perfil_sem_dono"], expected)
            self.assertIs(known_fields(lead)["perfil_sem_dono"], expected)  # False também é gravado

    def test_fechada_so_altera_quem_ja_esta_no_banco(self):
        with mock.patch.object(supa, "missing_columns", return_value=frozenset()), \
                mock.patch.object(supa, "update", return_value=1) as update:
            supa.mark_closed([{"place_id": "ChIJ1", "situacao_google": "Fechada permanentemente"}, {"place_id": ""}])
        update.assert_called_once_with(supa.LEADS_TABLE, {"situacao_google": "Fechada permanentemente"}, {"place_id": "ChIJ1"})


class Pontos(unittest.TestCase):
    def reasons(self, **lead):
        return score_lead(normalize_lead({"empresa": "A", **lead}))

    def test_nova(self):
        recent, old = (str(date.today() - timedelta(days=d)) for d in (100, 900))
        self.assertIn("Pode ser nova", self.reasons(avaliacoes_google="7")[1])
        self.assertIn("Pode ser nova", self.reasons(data_abertura=recent, avaliacoes_google="300")[1])
        self.assertEqual(self.reasons(data_abertura=old, avaliacoes_google="7")[1], [])
        self.assertEqual(self.reasons(avaliacoes_google="2.086")[1], [])
        self.assertEqual(self.reasons()[1], [])

    def test_motivos_e_fechada(self):
        self.assertEqual(self.reasons(perfil_sem_dono=True, website=URL, diagnostico_site="Sem botão de WhatsApp")[1],
                         ["Site com problema", "Perfil sem dono"])
        self.assertEqual(self.reasons(website=URL, diagnostico_site=diagnosis.SEM_PROBLEMAS)[1], [])
        self.assertEqual(self.reasons(telefone="85999990000", situacao_google="Fechada permanentemente")[0], 0)


class Diagnostico(unittest.TestCase):
    def check(self, html, url=URL, whatsapp=True, error=None, lacks_https=False, visible=""):
        return diagnosis.diagnose((html + " " * 2000, url), error, None, whatsapp, lacks_https, visible)

    def test_site_bom(self):
        self.assertEqual(self.check(GOOD), diagnosis.SEM_PROBLEMAS)

    def test_problemas_vistos(self):
        bad = f"<p>{TEXT}</p><footer>Copyright 2016</footer>"
        result = self.check(bad, whatsapp=False, lacks_https=True, visible="Copyright 2016")
        for part in ("sem conexão segura", "celular", "WhatsApp", "2016"):
            self.assertIn(part, result)

    def test_ano_escondido_no_codigo_nao_conta(self):
        self.assertEqual(self.check(GOOD + "<p hidden>© 2016</p>", visible=TEXT), diagnosis.SEM_PROBLEMAS)

    def test_http_so_e_problema_se_nao_houver_versao_segura(self):
        self.assertFalse(website._lacks_https(URL))
        for answer, expected in (((GOOD, URL), False), (website.SiteError(403), False),
                                 (website.requests.Timeout("x"), False), (website.requests.ConnectionError("x"), True)):
            with mock.patch.object(website, "_download", side_effect=[answer]):
                self.assertIs(website._lacks_https("http://clinica.example/"), expected)

    def test_botao_de_whatsapp_sem_link_nao_e_acusado(self):
        self.assertEqual(self.check(GOOD + '<div class="whatsapp-widget"></div>', whatsapp=False), diagnosis.SEM_PROBLEMAS)

    def test_na_duvida_nao_diz_nada(self):
        self.assertEqual(self.check("<p>Carregando</p>", whatsapp=False), "")
        self.assertEqual(diagnosis.diagnose(None, website.SiteError(403), OSError("tempo esgotado"), False), "")

    def test_pagina_de_erro_so_quando_mostra_erro(self):
        self.assertIn("404", self.check(f"<h1>Página não encontrada</h1>{TEXT}", error=website.SiteError(404)))
        self.assertEqual(self.check(GOOD, error=website.SiteError(404)), diagnosis.SEM_PROBLEMAS)

    def test_endereco_inexistente_so_com_a_nossa_internet_funcionando(self):
        error = safe_http.UnsafeAddress("x", not_found=True)
        with mock.patch.object(diagnosis, "internet_works", return_value=True):
            self.assertIn("não abre", diagnosis.diagnose(None, error, error, False))
        with mock.patch.object(diagnosis, "internet_works", return_value=False):
            self.assertEqual(diagnosis.diagnose(None, error, error, False), "")

    def test_rede_interna_nao_e_site_fora_do_ar(self):
        self.assertEqual(diagnosis.diagnose(None, safe_http.UnsafeAddress("x"), None, False), "")

    def test_pagina_de_terceiros(self):
        self.assertIn("linktr.ee", self.check(GOOD, "https://linktr.ee/x"))

    def test_sem_chrome_nao_ha_diagnostico(self):
        with mock.patch.object(website, "_download", return_value=(GOOD, URL)):
            self.assertNotIn("diagnostico_site", website.visit_website(URL))


if __name__ == "__main__":
    unittest.main()
