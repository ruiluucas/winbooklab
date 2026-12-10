from __future__ import annotations

import socket
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

sys.path.insert(0, str(CORE.parent / "bridge"))

class ConnFalsa:

    class _SockWrap:

        def __init__(self, sock):
            self._s = sock

        def fileno(self) -> int:
            return self._s.fileno()

        def close(self) -> None:
            self._s.close()

    def __init__(self, sock):
        class _Stream:
            pass

        class _Channel:
            pass

        s = _Stream()
        s.sock = self._SockWrap(sock)
        c = _Channel()
        c.stream = s
        self._channel = c

def _importa():
    import server  # noqa: PLC0415 — bridge/server.py

    return server

def test_fd_extraido_do_socket():
    srv = _importa()
    a, b = socket.socketpair()
    try:
        fd = srv._fd_de(a)
        assert fd == a.fileno()
        assert srv._fd_de(None) is None
    finally:
        a.close()
        b.close()

def test_fd_de_socket_fechado_e_none():
    srv = _importa()
    a, b = socket.socketpair()
    a.close()
    b.close()
    assert srv._fd_de(a) is None, "socket fechado não pode virar chave válida"

def test_conexao_entra_e_sai_do_registro():
    srv = _importa()
    srv._CONEXOES_ABERTAS.clear()
    srv._INICIO_CONEX.clear()

    par = socket.socketpair()
    conn = ConnFalsa(par[0])
    srv.MT5Service._registra_conexao(srv.MT5Service.__new__(srv.MT5Service), conn)
    assert len(srv._CONEXOES_ABERTAS) == 1

    srv.MT5Service._esquece_conexao(srv.MT5Service.__new__(srv.MT5Service), conn)
    assert len(srv._CONEXOES_ABERTAS) == 0, (
        "a conexão saiu mas continuou no registro — é o vazamento de "
        "101 abertas com 100 encerradas")
    par[0].close()
    par[1].close()

def test_objeto_DIFERENTE_mas_mesmo_fd_remove():
    srv = _importa()
    srv._CONEXOES_ABERTAS.clear()
    srv._INICIO_CONEX.clear()

    par = socket.socketpair()
    servico = srv.MT5Service.__new__(srv.MT5Service)
    servico._registra_conexao(ConnFalsa(par[0]))

    outro = ConnFalsa(par[0])
    servico._esquece_conexao(outro)

    assert len(srv._CONEXOES_ABERTAS) == 0, (
        "objeto diferente não removeu — a chave tem de ser o fd, não o objeto")
    par[0].close()
    par[1].close()

def test_cem_ciclos_nao_acumulam():
    srv = _importa()
    srv._CONEXOES_ABERTAS.clear()
    srv._INICIO_CONEX.clear()
    servico = srv.MT5Service.__new__(srv.MT5Service)

    for _ in range(100):
        par = socket.socketpair()
        servico._registra_conexao(ConnFalsa(par[0]))
        servico._esquece_conexao(ConnFalsa(par[0]))
        par[0].close()
        par[1].close()

    assert len(srv._CONEXOES_ABERTAS) == 0, (
        f"acumulou {len(srv._CONEXOES_ABERTAS)} após 100 ciclos")
    assert srv._INICIO_CONEX == {}

def test_esquece_sem_registrar_nao_quebra():
    srv = _importa()
    srv._CONEXOES_ABERTAS.clear()
    par = socket.socketpair()
    srv.MT5Service._esquece_conexao(
        srv.MT5Service.__new__(srv.MT5Service), ConnFalsa(par[0]))
    assert len(srv._CONEXOES_ABERTAS) == 0
    par[0].close()
    par[1].close()
