"""A ponte expõe os métodos que o cliente PRECISA — inclusive `ping`.

POR QUE (03/12/2026 — quebrei a ponte editando)
    Numa substituição de trecho eu apaguei `exposed_ping` do servidor. A
    ponte continuou subindo e respondendo tudo — MAS o cliente decide qual
    RPyC usar por este método:

        self._restrita = getattr(conn.root, "exposed_ping", None) is not None

    Sem ele, o cliente conclui "ponte antiga", tenta `rpyc.classic.connect`,
    que exige `getmodule`/`eval` do servidor. A ponte restrita não expõe os
    dois (de propósito), então:

        conexao 127.0.0.1:18812: cannot access 'getmodule'

    E RECONECTA. Medido: 14.921 conexões aceitas, ~90 novas a cada 24 s,
    `abertas` crescendo sem parar, ponte soterrada, captura parada.

    O modo de falha é o pior possível: tudo funciona, menos o cliente.

    Este teste fecha esse buraco — e é o tipo de teste que nunca teria me
    ocorrido escrever: ele não testa comportamento, testa PRESENÇA do
    contrato mínimo da ponte.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE.parent / "bridge"))


#: Contrato mínimo que `ClienteMT5` e o coletor precisam. Se algum sumir, a
#: ponte pode continuar subindo — e o cliente quebra de formas obscuras.
EXIGIDOS = [
    "exposed_ping",                # handshake: define ponte restrita vs antiga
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
    # Auditoria de divergencia OHLC (05/12/2026). `copy_rates_range` e o que o
    # MT5 ACHA que o candle e; `symbol_info` diz QUAL contrato o terminal tem.
    # Sem os dois, toda divergencia OHLC termina em hipotese: nao da para
    # separar filtro do terminal, tick orfao da ponte e outro vencimento.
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
    """A restrição é de SEGURANÇA: nada de `execute`/`eval`/`modules`."""
    srv = _servico()
    for proibido in ("exposed_execute", "exposed_eval", "exposed_getattr",
                     "exposed_getmodule"):
        assert not hasattr(srv, proibido), (
            f"{proibido} exposto: quem alcança a porta roda código dentro do "
            f"Wine com o MT5 logado")


def test_nao_ha_metodo_publico_ALEM_do_rpyc_e_do_ciclo_de_vida():
    """O que o serviço ACRESCENTA ao `rpyc.Service` é só `exposed_*`.

    `rpyc.Service` já traz `on_connect`/`on_disconnect`/`get_service_name`/
    `get_service_aliases` — esses não são meus e não contam. O que importa é
    que EU não acrescente nada alcançável que não seja `exposed_` ou privado
    por `_`.
    """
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
