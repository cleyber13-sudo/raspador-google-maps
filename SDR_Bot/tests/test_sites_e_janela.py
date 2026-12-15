"""Testes da janela do Maps, das avaliações e da leitura segura de sites. Sem internet."""

import http.server
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import browser  # noqa: E402
import safe_http  # noqa: E402
import website  # noqa: E402
from main import apply_panel, parse_card  # noqa: E402

URL = "https://clinica.example/"
WHATS = '<a href="https://wa.me/5585999990000">Fale conosco</a>'
INSTA = '<a href="https://www.instagram.com/clinicaexemplo">Instagram</a>'


class Janela(unittest.TestCase):
    def headless(self, platform, **env):
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, "platform", platform):
            return browser.maps_headless()

    def test_padrao_e_com_janela(self):
        self.assertFalse(self.headless("win32"))
        self.assertFalse(self.headless("win32", MAPS_SEM_JANELA="0"))
        self.assertTrue(self.headless("win32", MAPS_SEM_JANELA="1"))

    def test_servidor_sem_tela_nao_quebra(self):
        self.assertTrue(self.headless("linux"))
        self.assertFalse(self.headless("linux", DISPLAY=":99"))


class Avaliacoes(unittest.TestCase):
    def test_total_e_comentarios_do_painel(self):
        lead = parse_card({"nome": "Clínica X", "texto": "Clínica X\n4,8(2.086)\nDentista", "nota": "", "links": []})
        self.assertEqual(lead["avaliacoes_google"], "2.086")
        apply_panel(lead, {"nota": "4,8 estrelas ", "categoria": "", "itens": [], "avaliacoes": "2.087",
                           "comentarios": [{"nota": "1 estrela", "texto": "Demorou\nmuito"}]})
        self.assertEqual(lead["avaliacoes_google"], "2.087")
        self.assertEqual(lead["reviews"], ["1 estrela: Demorou muito"])


class RedeInterna(unittest.TestCase):
    def test_enderecos_recusados(self):
        for url in ("http://127.0.0.1/", "http://localhost:5000/", "http://10.0.0.5/", "http://192.168.0.1/",
                    "http://169.254.169.254/latest/meta-data", "http://[::1]/", "http://[::ffff:127.0.0.1]/",
                    "http://100.64.0.1/", "file:///etc/passwd", "http://user:senha@8.8.8.8/", "http://"):
            with self.subTest(url), self.assertRaises(safe_http.UnsafeAddress):
                safe_http.check_public(url)
        safe_http.check_public("http://8.8.8.8/")

    def test_basta_um_ip_interno_para_recusar(self):
        answers = [(2, 1, 6, "", ("8.8.8.8", 0)), (2, 1, 6, "", ("10.0.0.1", 0))]
        with mock.patch("socket.getaddrinfo", return_value=answers), self.assertRaises(safe_http.UnsafeAddress):
            safe_http.check_public("http://misto.example/")

    def test_conexao_interna_e_cortada_antes_do_pedido(self):
        """Cobre redirecionamento e DNS que muda depois da primeira conferência."""
        received = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                received.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with safe_http.public_session() as session, self.assertRaises(safe_http.UnsafeAddress):
                session.get(f"http://127.0.0.1:{server.server_port}/segredo", timeout=5)
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(received, [])


class SitePeloChrome(unittest.TestCase):
    def visit(self, simple, rendered=None):
        chrome = mock.Mock()
        chrome.read.side_effect = rendered if isinstance(rendered, Exception) else None
        chrome.read.return_value = rendered
        with mock.patch.object(website, "_download", side_effect=simple):
            return website.visit_website(URL, chrome), chrome

    def test_chrome_completa_o_que_faltou(self):
        found, _ = self.visit([(INSTA, URL)], (WHATS, URL))
        self.assertEqual(found, {"instagram": "https://www.instagram.com/clinicaexemplo",
                                 "whatsapp": "5585999990000"})

    def test_chrome_le_site_que_recusou_a_leitura_simples(self):
        self.assertIn("whatsapp", self.visit([None], (WHATS, URL))[0])
        self.assertIn("whatsapp", self.visit([OSError("recusado")], (WHATS, URL))[0])

    def test_chrome_nao_abre_sem_necessidade(self):
        _, chrome = self.visit([(WHATS + INSTA, URL)])
        chrome.read.assert_not_called()

    def test_erro_no_chrome_nao_perde_o_que_ja_achou(self):
        found, _ = self.visit([(INSTA, URL)], RuntimeError("travou"))
        self.assertIn("instagram", found)

    def test_chrome_nao_abre_endereco_interno(self):
        with mock.patch.object(website, "new_chrome") as new_chrome:
            with self.assertRaises(safe_http.UnsafeAddress):
                website.SiteBrowser().read("http://127.0.0.1:5000/")
        new_chrome.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class VerificacaoAntiRoboTest(unittest.TestCase):
    """Página de verificação (ex.: Cloudflare) não é o site: não pode gerar diagnóstico."""

    def test_reconhece_verificacao(self):
        from website import is_bot_challenge
        self.assertTrue(is_bot_challenge('<html><head><title>Just a moment...</title></head>'))
        self.assertTrue(is_bot_challenge('<script src="https://challenges.cloudflare.com/turnstile/v0/api.js">'))
        self.assertFalse(is_bot_challenge('<html><title>Clínica Sorriso</title><a href="https://wa.me/5585999990000">'))
