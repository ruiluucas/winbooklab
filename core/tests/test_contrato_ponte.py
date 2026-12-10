from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE.parent / "bridge"))

EXIGIDOS = [
    "exposed_ping",
    "exposed_initialize",
    "exposed_symbol_info_tick",
    "exposed_copy_ticks_from",
    "exposed_market_book_get",
    "exposed_market_book_add",
    "exposed_positions_get",
    "exposed_history_deals_get",
    "exposed_order_send",
    "exposed_agora_servidor",
    "exposed_last_error",
    "exposed_copy_rates_range",
    "exposed_symbol_info",
]

def _servico():
    import server  # noqa: PLC0415

    return server.MT5Service

def test_metodos_do_contrato_existem():
    srv = _servico()
    faltando = [m for m in EXIGIDOS if not hasattr(srv, m)]
    assert not faltando, (
        f"a ponte perdeu {faltando}. Sem `exposed_ping` o cliente conclui "
        f"'ponte antiga', cai em classic.connect, recebe 'cannot access "
        f"getmodule' e reconecta em loop — 14.921 conexoes medidas")

def test_ping_e_o_handshake_e_devolve_pong():
    srv = _servico()
    instancia = srv.__new__(srv)
    assert instancia.exposed_ping() == "pong", (
        "exposed_ping mudou de resposta; o cliente só checa a PRESENÇA, "
        "mas o valor é contrato de diagnóstico")

def test_servico_e_restrito_nao_expoe_execucao_remota():
    srv = _servico()
    for proibido in ("exposed_execute", "exposed_eval", "exposed_getattr",
                     "exposed_getmodule"):
        assert not hasattr(srv, proibido), (
            f"{proibido} exposto: quem alcança a porta roda código dentro do "
            f"Wine com o MT5 logado")

def test_nao_ha_metodo_publico_ALEM_do_rpyc_e_do_ciclo_de_vida():
    import rpyc

    srv = _servico()
    herdados = {n for n in dir(rpyc.Service)}
    meus = {
        n for n in dir(srv)
        if n not in herdados and not n.startswith("_")
        and callable(getattr(srv, n, None))
    }
    nao_exposed = {n for n in meus if not n.startswith("exposed_")}
    assert not nao_exposed, (
        f"método meu sem prefixo `exposed_` fica alcançável por quem tem a "
        f"porta: {nao_exposed}")
