"""Rastreio de conexão da ponte: entra e sai do registro.

POR QUE (03/12/2026 — vazamento medido em produção)
    `exposed_stats_conexoes` mostrou, com o sistema rodando:

        aceitas=101  encerradas=100  abertas=101

    100 conexões entraram no registro e nunca saíram. A causa: o registro era
    um `set` de OBJETOS socket, e `discard(sock)` em `on_disconnect` comparava
    por identidade — o objeto que o rpyc entrega ao sair não é o mesmo que
    entregou ao entrar.

    Consequência observada: `ss -tn | grep -c 18812` = 15 ESTAB com Recv-Q=94,
    `positions_get` estourando timeout de 20 s via RPyC (respondendo 4,7 ms
    consultado direto no Wine), ciclo do core em 60.048 ms e captura parada.

    A chave passou a ser o FD, que é o recurso que de fato vaza e é estável
    durante a vida da conexão.
"""
from __future__ import annotations

import socket
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

# O módulo do servidor roda dentro do Wine na vida real, mas a lógica de
# contagem é Python puro — importável aqui.
sys.path.insert(0, str(CORE.parent / "bridge"))


class ConnFalsa:
    """Imita a forma que `_socket_de` percorre no rpyc.

    O socket é um WRAPPER, não o `socket` real: é o que acontece no rpyc, que
    expõe o stream através de outra camada. Com o socket cru, `discard`
    funcionaria por `__eq__` de socket (que compara fileno) e o teste passaria
    sem testar o defeito — foi o que aconteceu na primeira versão.
    """

    class _SockWrap:
        """Wrapper sem `__eq__`: comparação é por identidade, como no rpyc."""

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
    """O critério do documento: depois de fechar, `abertas` volta ao inicial."""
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
    """O caso real: rpyc entrega objetos distintos com connect e disconnect.

    É exatamente por isso que `discard(objeto)` falhava — setas de objetos
    comparam identidade. Com fd como chave, remove.
    """
    srv = _importa()
    srv._CONEXOES_ABERTAS.clear()
    srv._INICIO_CONEX.clear()

    par = socket.socketpair()
    servico = srv.MT5Service.__new__(srv.MT5Service)
    servico._registra_conexao(ConnFalsa(par[0]))

    # Outro objeto de conexão, MESMO socket.
    outro = ConnFalsa(par[0])
    servico._esquece_conexao(outro)

    assert len(srv._CONEXOES_ABERTAS) == 0, (
        "objeto diferente não removeu — a chave tem de ser o fd, não o objeto")
    par[0].close()
    par[1].close()


def test_cem_ciclos_nao_acumulam():
    """O critério de aceite: 100 ciclos, contagem volta ao patamar."""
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
