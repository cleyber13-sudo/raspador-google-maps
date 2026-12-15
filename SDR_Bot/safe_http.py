"""Acesso a sites de terceiros sem alcançar a rede interna.

O endereço do site vem do Maps ou da API. Sem esta proteção, alguém poderia apontar para
um serviço interno da VPS (ex.: 127.0.0.1) e fazer o raspador acessá-lo.
"""

import ipaddress
import socket
from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool

# Identificação própria: muitos sites recusam (erro 406) o "Mozilla/5.0" incompleto
USER_AGENT = "SDRBot/1.0"
# "Não existe", diferente de falha passageira do DNS (EAI_AGAIN)
_NO_SUCH_HOST = (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", socket.EAI_NONAME))


class UnsafeAddress(Exception):
    """O endereço não é de um site público."""

    def __init__(self, message, not_found=False):
        super().__init__(message)
        self.not_found = not_found  # o domínio não existe


def _is_public(ip: str) -> bool:
    address = ipaddress.ip_address(ip.split('%')[0])
    if address.version == 6 and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_global and not address.is_multicast


def check_public(url: str):
    """Levanta UnsafeAddress se a URL não for de um site público."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise UnsafeAddress(f"Endereço recusado: {url[:100]}")
    try:
        found = socket.getaddrinfo(parts.hostname, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as e:
        raise UnsafeAddress(f"Site não encontrado: {parts.hostname}",
                            not_found=getattr(e, "errno", None) in _NO_SUCH_HOST) from e
    if not all(_is_public(info[4][0]) for info in found):
        raise UnsafeAddress(f"Endereço de rede interna recusado: {parts.hostname}")


class _PublicOnly:
    """Confere o IP em que de fato conectou, antes de enviar o pedido. Vale a cada redirecionamento."""

    def _new_conn(self):
        sock = super()._new_conn()
        ip = sock.getpeername()[0]
        if not _is_public(ip):
            sock.close()
            raise UnsafeAddress(f"Endereço de rede interna recusado: {self.host}")
        return sock


class _HTTP(_PublicOnly, HTTPConnection):
    pass


class _HTTPS(_PublicOnly, HTTPSConnection):
    pass


class _HTTPPool(HTTPConnectionPool):
    ConnectionCls = _HTTP


class _HTTPSPool(HTTPSConnectionPool):
    ConnectionCls = _HTTPS


class _Adapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {"http": _HTTPPool, "https": _HTTPSPool}


def public_session() -> requests.Session:
    session = requests.Session()
    session.trust_env = False  # com proxy, o IP conferido seria o do proxy
    session.headers["User-Agent"] = USER_AGENT
    session.mount("http://", _Adapter())
    session.mount("https://", _Adapter())
    return session
