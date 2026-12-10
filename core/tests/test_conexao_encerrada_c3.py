from __future__ import annotations

import os
import socket
import sys

import pytest

CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(CORE)
sys.path.insert(0, RAIZ)

pytest.importorskip("rpyc")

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

    def __init__(self, sock):
        self._channel = types.SimpleNamespace(
            stream=types.SimpleNamespace(sock=sock))

def test_c3_registro_entra_e_sai_quando_o_socket_fecha():
    mod = _servidor()
    mod._CONEXOES_ABERTAS.clear()
    mod._INICIO_CONEX.clear()

    svc = mod.MT5Service.__new__(mod.MT5Service)

    a, b = socket.socketpair()
    try:
        svc._registra_conexao(Conn(a))
        assert len(mod._CONEXOES_ABERTAS) == 1, "on_connect não registrou"

        a.close()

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
    mod = _servidor()
    mod._CONEXOES_ABERTAS.clear()
    mod._INICIO_CONEX.clear()
    antes = mod._CONTADOR_CONEX[1]

    svc = mod.MT5Service.__new__(mod.MT5Service)

    a, b = socket.socketpair()
    try:
        svc._registra_conexao(Conn(a))
        a.close()
        svc.exposed_stats_conexoes()

        depois = mod._CONTADOR_CONEX[1]
        assert depois == antes, (
            f"este teste assume que `on_disconnect` NÃO é chamado no "
            f"fechamento normal; se ele passou a ser, o C3 mudou de forma "
            f"e este teste precisa ser revisto. contador: {antes}->{depois}")
    finally:
        b.close()
