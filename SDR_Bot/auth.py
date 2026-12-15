"""Login do raspador: sessão por cookie, protegendo todas as rotas /api.

Liga quando o .env tem RASPADOR_USUARIO e RASPADOR_SENHA_HASH. Sem eles (uso local
no PC), a API continua aberta como antes. Gerar o hash da senha:
    python -c "from werkzeug.security import generate_password_hash as g; print(g(input('Senha: ')))"
"""

import hmac
import os
import secrets
import threading
import time
from datetime import timedelta

from dotenv import load_dotenv
from flask import current_app, jsonify, request, session
from werkzeug.security import check_password_hash

load_dotenv(override=True)

USUARIO = os.getenv("RASPADOR_USUARIO", "").strip()
SENHA_HASH = os.getenv("RASPADOR_SENHA_HASH", "").strip()
ATIVO = bool(USUARIO and SENHA_HASH)

ROTAS_LIVRES = {"/api/login", "/api/sessao"}
MAX_FALHAS, JANELA_FALHAS = 5, 15 * 60  # 5 senhas erradas bloqueiam o IP por 15 minutos
_falhas: dict[str, list[float]] = {}
_lock = threading.Lock()


def _ip() -> str:
    # O Flask só escuta em 127.0.0.1: quem chega é o nginx, que informa o IP real
    return request.headers.get("X-Real-IP") or request.remote_addr or "?"


def _bloqueado(ip: str) -> bool:
    with _lock:
        recentes = [t for t in _falhas.get(ip, []) if time.time() - t < JANELA_FALHAS]
        _falhas[ip] = recentes
        return len(recentes) >= MAX_FALHAS


def _registrar_falha(ip: str):
    with _lock:
        _falhas.setdefault(ip, []).append(time.time())


def _credenciais_ok(usuario: str, senha: str) -> bool:
    usuario_ok = hmac.compare_digest(usuario.strip().lower(), USUARIO.lower())
    senha_ok = check_password_hash(SENHA_HASH, senha)  # roda sempre: não revela qual dos dois errou
    return usuario_ok and senha_ok


def _ativo() -> bool:
    return current_app.config["LOGIN_OBRIGATORIO"]


def init_auth(app):
    app.config["LOGIN_OBRIGATORIO"] = ATIVO
    app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)  # sem SECRET_KEY, reiniciar desloga
    app.config.update(
        SESSION_COOKIE_NAME="raspador_sessao",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )
    if ATIVO and not os.getenv("SECRET_KEY"):
        print("[AVISO] Defina SECRET_KEY no .env: sem ela, cada reinício derruba o login.", flush=True)

    @app.before_request
    def exigir_login():
        if (_ativo() and request.path.startswith("/api/") and request.path not in ROTAS_LIVRES
                and request.method != "OPTIONS" and not session.get("usuario")):
            return jsonify({"error": "Sessão expirada. Entre novamente."}), 401
        return None

    @app.route("/api/sessao", methods=["GET"])
    def sessao():
        return jsonify({"login_obrigatorio": _ativo(),
                        "autenticado": (not _ativo()) or bool(session.get("usuario")),
                        "usuario": session.get("usuario")})

    @app.route("/api/login", methods=["POST"])
    def login():
        if not _ativo():
            return jsonify({"autenticado": True, "usuario": None})
        ip = _ip()
        if _bloqueado(ip):
            return jsonify({"error": "Muitas tentativas. Aguarde 15 minutos e tente de novo."}), 429
        body = request.get_json(silent=True) or {}
        if not _credenciais_ok(str(body.get("usuario", "")), str(body.get("senha", ""))):
            _registrar_falha(ip)
            time.sleep(0.5)  # atrasa quem tenta adivinhar
            return jsonify({"error": "Usuário ou senha incorretos."}), 401
        with _lock:
            _falhas.pop(ip, None)
        session.clear()
        session["usuario"] = USUARIO
        session.permanent = bool(body.get("lembrar"))
        return jsonify({"autenticado": True, "usuario": USUARIO})

    @app.route("/api/logout", methods=["POST"])
    def logout():
        session.clear()
        return jsonify({"autenticado": False})
