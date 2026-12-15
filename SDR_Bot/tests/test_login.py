"""Testes do login (auth.py): rotas fechadas sem sessão, senha errada e bloqueio por tentativas."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from werkzeug.security import generate_password_hash  # noqa: E402

_cwd = os.getcwd()
os.chdir(tempfile.mkdtemp())  # o banco de tarefas usa caminho relativo
import auth  # noqa: E402
import server  # noqa: E402
os.chdir(_cwd)


class LoginTest(unittest.TestCase):
    def setUp(self):
        patches = [mock.patch.object(auth, "USUARIO", "admin"),
                   mock.patch.object(auth, "SENHA_HASH", generate_password_hash("certa")),
                   mock.patch.object(auth.time, "sleep"),
                   mock.patch.dict(server.app.config, {"LOGIN_OBRIGATORIO": True})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        auth._falhas.clear()
        self.client = server.app.test_client()

    def entrar(self, senha="certa", usuario="admin"):
        return self.client.post("/api/login", json={"usuario": usuario, "senha": senha})

    def test_api_fechada_sem_login(self):
        self.assertEqual(self.client.get("/api/tasks").status_code, 401)
        self.assertFalse(self.client.get("/api/sessao").json["autenticado"])

    def test_login_abre_e_logout_fecha(self):
        self.assertEqual(self.entrar().status_code, 200)
        self.assertTrue(self.client.get("/api/sessao").json["autenticado"])
        self.assertNotEqual(self.client.get("/api/tasks").status_code, 401)
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/api/tasks").status_code, 401)

    def test_senha_ou_usuario_errado(self):
        self.assertEqual(self.entrar(senha="errada").status_code, 401)
        self.assertEqual(self.entrar(usuario="outro").status_code, 401)
        self.assertEqual(self.entrar(usuario=" ADMIN ").status_code, 200)

    def test_bloqueia_depois_de_5_erros(self):
        for _ in range(5):
            self.entrar(senha="errada")
        self.assertEqual(self.entrar().status_code, 429)  # nem a senha certa passa durante o bloqueio


if __name__ == "__main__":
    unittest.main()
