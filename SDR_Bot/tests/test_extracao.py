"""Testes da leitura do Maps, dos sites e dos dados públicos. Sem rede.

Rodar, na pasta SDR_Bot:  python -m unittest discover tests
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import public_data  # noqa: E402
from links import classify_link  # noqa: E402
from main import GoogleMapsScraper, MapsPageError, apply_panel, parse_card  # noqa: E402
from scoring import score_lead  # noqa: E402
from utils import format_phone, normalize_lead  # noqa: E402
from website import extract_contacts, is_valid_cnpj  # noqa: E402

CNPJ_BB = "00.000.000/0001-91"
MAPS_URL = ("https://www.google.com.br/maps/place/X/data=!4m7!3m6!1s0x7c7:0xac7!8m2!3d-3.7!4d-38.5"
            "!16s%2Fg%2F11j!19sChIJexemplo000000000000000?authuser=0&hl=pt-BR")


def card(text, nome="Clínica X", nota="3,1 estrelas", links=(MAPS_URL,)):
    return {"nome": nome, "texto": text, "nota": nota, "links": list(links)}


class Maps(unittest.TestCase):
    def test_cartao_no_formato_atual(self):
        lead = parse_card(card("Clínica X\nClínica X\n3,1\nClínica odontológica · \ue934 · Av. Exemplo, 100\n"
                               "Aberto 24 horas · (85) 99999-0000\n\ue52e\nRotas"))
        self.assertEqual((lead["nota_google"], lead["categoria_google"], lead["endereco"], lead["telefone"],
                          lead["place_id"], lead["website"]),
                         ("3,1", "Clínica odontológica", "Av. Exemplo, 100", "(85) 99999-0000",
                          "ChIJexemplo000000000000000", "Não identificado"))

    def test_anuncio_nao_vira_site(self):
        lead = parse_card(card("Clínica X\nPatrocinado\n5,0\nDentista · Rua A\nFechado · Abre às 09:00 · (85) 3222-0000",
                               links=(MAPS_URL, "https://www.google.com.br/aclk?sa=L&ai=abc")))
        self.assertEqual((lead["website"], lead["categoria_google"]), ("Não identificado", "Dentista"))

    def test_formato_antigo_com_numero_de_avaliacoes(self):
        lead = parse_card(card("Clínica X\n4,8 (1.234)\nDentista · Rua A", nota=""))
        self.assertEqual((lead["nota_google"], lead["avaliacoes_google"]), ("4,8", "1.234"))

    def test_painel_completa_telefone_e_distingue_instagram_de_site(self):
        lead = parse_card(card("Clínica X"))
        apply_panel(lead, {"nota": "4,5 estrelas ", "categoria": "Dentista", "itens": [
            {"id": "phone:tel:08532220000", "rotulo": "Telefone: (85) 3222-0000 ", "href": ""},
            {"id": "address", "rotulo": "Endereço: Rua A: fundos, 1 - Centro, Juazeiro do Norte - CE, 63010-010", "href": ""},
            {"id": "authority", "rotulo": "Website: instagram.com ", "href": "https://www.instagram.com/clinicax/?hl=pt"}]})
        lead = normalize_lead(lead)
        self.assertEqual((lead["telefone"], lead["instagram"], lead["website"], lead["endereco"]),
                         ("558532220000", "https://www.instagram.com/clinicax", "Sem site",
                          "Rua A: fundos, 1 - Centro, Juazeiro do Norte - CE, 63010-010"))
        self.assertEqual((lead["cidade"], lead["estado"]), ("Juazeiro do Norte", "CE"))
        self.assertEqual(format_phone("0800 123 4567"), "08001234567")


class Busca(unittest.TestCase):
    """O navegador é simulado: cada item de `pages` é a lista de cartões após uma rolagem."""

    def scraper(self, pages, panel=None, text=""):
        bot = GoogleMapsScraper.__new__(GoogleMapsScraper)
        bot.driver = mock.Mock(current_url="https://www.google.com.br/maps/search/x")
        state = {"page": 0}

        def script(code):
            if "f.scrollTop" in code:
                state["page"] = min(state["page"] + 1, len(pages) - 1)
            return text
        bot.driver.execute_script.side_effect = script
        bot._cards = lambda: pages[state["page"]]
        bot._panel = lambda: panel
        bot._wait_for = lambda read, _: read()
        return bot

    @staticmethod
    def named(*ids):
        return [card(f"X\n5,0\nDentista · Rua {i}\nAberto · (85) 3222-{i:04d}", nome="Mesma Rede",
                     links=[MAPS_URL.replace("ChIJexemplo000000000000000", f"ChIJ{i}")]) for i in ids]

    def test_filiais_com_o_mesmo_nome_sao_mantidas_e_volume_e_respeitado(self):
        bot = self.scraper([self.named(1, 2), self.named(1, 2, 3, 4, 5)])
        seen = set()
        self.assertEqual(len(bot.run("q", max_leads=4, seen=seen)), 4)
        self.assertEqual([l["place_id"] for l in bot.run("q", max_leads=4, seen=seen)], ["ChIJ5"])

    def test_modo_rapido_so_abre_quem_esta_sem_telefone(self):
        cards = self.named(1, 2)
        cards[1]["texto"] = "Mesma Rede"
        bot = self.scraper([cards], panel={"nota": "", "categoria": "", "itens": [
            {"id": "phone:tel:08532229999", "rotulo": "", "href": ""}]})
        leads = bot.run("q", max_leads=2)
        self.assertEqual(leads[1]["telefone"], "08532229999")
        bot.driver.get.assert_any_call(cards[1]["links"][0])
        self.assertNotIn(mock.call(cards[0]["links"][0]), bot.driver.get.call_args_list)

    def test_lista_travada_volta_a_carregar(self):
        bot = self.scraper([self.named(1, 2)])
        state = {"subiu": False, "cards": self.named(1, 2)}

        def script(code):
            if "scrollTop -=" in code:
                state["subiu"] = True
            elif "f.scrollTop" in code and state["subiu"]:
                state["cards"] = self.named(1, 2, 3, 4)
            return ""
        bot.driver.execute_script.side_effect = script
        bot._cards = lambda: state["cards"]
        with mock.patch("time.sleep"):
            self.assertEqual(len(bot.run("q", max_leads=4)), 4)

    def test_sem_resultado_e_diferente_de_pagina_mudada(self):
        self.assertEqual(self.scraper([[]], text="O Google Maps não encontrou x").run("q"), [])
        with self.assertRaisesRegex(MapsPageError, "mudado"):
            self.scraper([[]], text="qualquer outra coisa").run("q")
        blocked = self.scraper([[]])
        blocked.driver.current_url = "https://www.google.com/sorry/index"
        with self.assertRaisesRegex(MapsPageError, "verificação"):
            blocked.run("q")


class Links(unittest.TestCase):
    def test_classificacao(self):
        for url, expected in {
            "https://clinica.com.br/": ("website", "https://clinica.com.br/"),
            "https://instagram.com/p/abc": ("", ""),
            "https://wa.me/5585999990000?text=oi": ("whatsapp", "5585999990000"),
            "https://api.whatsapp.com/send?phone=+55 (85) 99999-0000": ("whatsapp", "5585999990000"),
            "https://wa.me/14155550100": ("", ""),
            "https://www.facebook.com/x": ("", ""),
            "https://www.google.com/url?q=https://clinica.com.br/&sa=U": ("website", "https://clinica.com.br/"),
            "javascript:alert(1)": ("", ""),
        }.items():
            with self.subTest(url):
                self.assertEqual(classify_link(url), expected)


class Site(unittest.TestCase):
    def test_contatos(self):
        found = extract_contacts(f'''<a href="https://wa.me/5585999990000">Zap</a>
            <script>var ig="https://www.instagram.com/clinicax/"</script>
            <img src="logo@2x.png"> agencia@gmail.com <a href="mailto:Contato@clinicax.com.br?subject=a">e</a>
            <footer>CNPJ {CNPJ_BB}</footer>''', "https://www.clinicax.com.br/")
        self.assertEqual(found, {"whatsapp": "5585999990000", "instagram": "https://www.instagram.com/clinicax",
                                 "email": "contato@clinicax.com.br", "cnpj": "00000000000191"})

    def test_cnpj_duvidoso_e_ignorado(self):
        self.assertTrue(is_valid_cnpj(CNPJ_BB))
        self.assertFalse(is_valid_cnpj("00.000.000/0001-92"))
        two = f"{CNPJ_BB} e 33.000.167/0001-01"  # dois donos possíveis
        self.assertNotIn("cnpj", extract_contacts(two, "https://clinicax.com.br"))
        self.assertNotIn("cnpj", extract_contacts(CNPJ_BB, "https://www.doctoralia.com.br/clinica"))


class DadosPublicos(unittest.TestCase):
    def test_decisor(self):
        socios = [{"identificador_de_socio": 1, "nome_socio": "HOLDING SA"},
                  {"identificador_de_socio": 2, "nome_socio": "JOSE LIMA", "qualificacao_socio": "Sócio"},
                  {"identificador_de_socio": 2, "nome_socio": "ANA DE SOUZA", "qualificacao_socio": "Sócio-Administrador"}]
        self.assertEqual(public_data.decision_maker({"qsa": socios}), "Ana de Souza (Sócio-Administrador)")
        # O CPF que vem na razão social do MEI não pode ser guardado
        mei = {"qsa": [], "natureza_juridica": "Empresário (Individual)", "razao_social": "MARIA SILVA 12345678901"}
        self.assertEqual(public_data.decision_maker(mei), "Maria Silva (Titular)")
        self.assertEqual(public_data.decision_maker({"qsa": socios[:1]}), "")

    def test_bairros_por_populacao_e_distritos_como_reserva(self):
        def get(path):
            if path.endswith("/municipios"):
                return [{"id": 2304400, "nome": "Fortaleza"}, {"id": 3550308, "nome": "São Paulo"}]
            return [{"nome": "Água Rasa"}, {"nome": "Sé"}]
        with mock.patch.object(public_data, "_get", side_effect=get), \
                mock.patch.object(public_data, "_all_bairros", return_value=[("2304400001", "Pequeno"), ("2304400002", "Grande")]), \
                mock.patch.object(public_data, "_population", return_value={"2304400001": 1, "2304400002": 9}):
            public_data.list_bairros.cache_clear()
            self.assertEqual(public_data.list_bairros("fortaleza", "ce"), ("Grande", "Pequeno"))
            self.assertEqual(public_data.list_bairros("Sao Paulo", "SP"), ("Água Rasa", "Sé"))
            with self.assertRaisesRegex(ValueError, "Confira a grafia"):
                public_data.list_bairros("Fortalesa", "CE")
        public_data.list_bairros.cache_clear()


class Pontuacao(unittest.TestCase):
    def test_desconhecido_nao_pontua(self):
        self.assertEqual(score_lead(normalize_lead({"empresa": "A"})), (0, []))

    def test_fatos_pontuam(self):
        lead = normalize_lead({"empresa": "A", "telefone": "(85) 99999-0000", "website": "Sem site", "nota_google": "3,9"})
        points, reasons = score_lead(lead)
        self.assertEqual((points, reasons), (52, ["Tem celular", "Não tem site", "Nota baixa no Google"]))


if __name__ == "__main__":
    unittest.main()
