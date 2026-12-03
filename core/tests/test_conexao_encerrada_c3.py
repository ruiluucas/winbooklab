"""C3 — `on_disconnect` não dispara no fechamento normal.

POR QUE ESTE TESTE (03/12/2026 — achado C3 da auditoria)
    `bridge/server.py:200` faz `on_disconnect` -> `_esquece_conexao` + print.
    Medido no log vivo da ponte: **5077 "cliente conectado" / 0 "cliente
    saiu"**.

    Causa na lib (rpyc 6.0.2, `protocol.py:837`): `_handle_close` ->
    `_cleanup()` -> `on_disconnect`. Mas o CLIENTE chama
    `sync_request(HANDLE_CLOSE)` antes de derrubar o canal, e esse caminho
    não passa por `close()` -> `_cleanup()`. Ou seja: quem fecha do jeito
    normal não gera `on_disconnect` no servidor.

O QUE JÁ EXISTE COMO DEFESA
    `exposed_stats_conexoes` filtra pelo estado REAL do fd:
    `if _fd_de(sock) is None: pop(fd); pop(_INICIO)`. Um fd cujo socket
    fechou não conta como conexão ativa.

O QUE ESTE TESTE PROVA
    1. O registro entra em `on_connect`.
    2. Um socket FECHADO sai do número de `abertas` (a defesa funciona).
    3. `encerradas` NÃO acompanha — é a assinatura do C3, e é por isso que
       `abertas` e `encerradas` divergem sem que haja vazamento real.
"""
from __future__ import annotations

import os
import socket
import sys

import pytest

# CORE = .../core  ·  RAIZ = .../winbooklab (o `bridge/` mora na raiz)
CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(CORE)
sys.path.insert(0, RAIZ)

pytest.importorskip("rpyc")

# `bridge/server.py` importa MetaTrader5, que não existe no Linux nativo.
# Importamos só as peças de contabilidade por `importlib` com um stub.
import types  # noqa: E402

if "MetaTrader5" not in sys.modules:
    stub = types.ModuleType("MetaTrader5")
    for nome in ("initialize", "login", "shutdown", "symbol_select",
                 "symbol_info", "symbol_info_tick", "copy_ticks_from",
                 "copy_ticks_range", "positions_get", "history_deals_get",
                 "order_send", "market_book_add", "market_book_get",
                 "last_error", "terminal_info", "account_info"):
        setattr(stub, nome, lambda *a, **k: None)
    for nome in ("TRADE_ACTION_DEAL", "ORDER_TYPE_BUY", "ORDER_TYPE_SELL",
                 "ORDER_TIME_GTC", "ORDER_FILLING_IOC", "COPY_TICKS_TRADE"):
        setattr(stub, nome, 0)
    sys.modules["MetaTrader5"] = stub


def _servidor():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "wbl_bridge_server", os.path.join(RAIZ, "bridge", "server.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Conn:
    """Conexão mínima: só o que `_socket_de` precisa.

    `_socket_de` procura o socket em `conn._channel.stream.sock` (ou variantes
    `.socket` / `conn._channel.sock`). Reproduzimos o primeiro caminho, que é
    o do rpyc 6.0.2.
    """

    def __init__(self, sock):
        self._channel = types.SimpleNamespace(
            stream=types.SimpleNamespace(sock=sock))


def test_c3_registro_entra_e_sai_quando_o_socket_fecha():
    mod = _servidor()
    mod._CONEXOES_ABERTAS.clear()
    mod._INICIO_CONEX.clear()

    # `_registra_conexao` é MÉTODO de `MT5Service`; os contadores são do
    # MÓDULO. Instanciar o serviço sem `__init__` porque o rpyc.Service não
    # precisa de estado para estes dois métodos.
    svc = mod.MT5Service.__new__(mod.MT5Service)

    a, b = socket.socketpair()
    try:
        svc._registra_conexao(Conn(a))
        assert len(mod._CONEXOES_ABERTAS) == 1, "on_connect não registrou"

        # Fecha o socket SEM chamar `on_disconnect` — é o que a lib faz no
        # fechamento normal (HANDLE_CLOSE, sem close() -> _cleanup()).
        a.close()

        # `exposed_stats_conexoes` passa por `_plano()`, que serializa em
        # JSON (é o contrato da ponte restrita, que trafega str).
        import json as _json
        stats = _json.loads(svc.exposed_stats_conexoes())
        assert stats["abertas"] == 0, (
            f"C3: {stats['abertas']} 'abertas' com o socket FECHADO. "
            f"A defesa por fileno() de `exposed_stats_conexoes` não pegou.")
        assert len(mod._CONEXOES_ABERTAS) == 0, (
            "o registro não foi limpo — cresce sem limite")
    finally:
        b.close()


def test_c3_encerradas_nao_acompanha_o_fechamento_normal():
    """A ASSINATURA do C3: `abertas` e `encerradas` divergem sem vazamento.

    Documenta o efeito observado (5077 conectados / 0 saíram) para que
    ninguém leia o log como vazamento quando é só o caminho de close.
    """
    mod = _servidor()
    mod._CONEXOES_ABERTAS.clear()
    mod._INICIO_CONEX.clear()
    antes = mod._CONTADOR_CONEX[1]

    svc = mod.MT5Service.__new__(mod.MT5Service)

    a, b = socket.socketpair()
    try:
        svc._registra_conexao(Conn(a))
        a.close()                     # fechamento normal, sem on_disconnect
        svc.exposed_stats_conexoes()

        depois = mod._CONTADOR_CONEX[1]
        assert depois == antes, (
            f"este teste assume que `on_disconnect` NÃO é chamado no "
            f"fechamento normal; se ele passou a ser, o C3 mudou de forma "
            f"e este teste precisa ser revisto. contador: {antes}->{depois}")
    finally:
        b.close()
