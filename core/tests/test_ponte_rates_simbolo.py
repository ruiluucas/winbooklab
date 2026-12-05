"""copy_rates_range e symbol_info: o que a ponte devolve a quem chama.

POR QUE ESTE TESTE EXISTE (05/12/2026)
    A auditoria MT5 x banco ficou 1 dia sem resposta porque a ponte nao
    expunha as duas funcoes que respondem "o que o MT5 acha que o candle e".
    Adiciona-las tem dois riscos que um teste de PRESENCA nao pega:

      1. `_plano` serializa em JSON. Uma funcao que devolvesse dict cru
         atravessaria o RPyC como `netref` e o `.get()` do cliente seria
         RECUSADO pela ponte restrita — falha silenciosa, longe da causa.
      2. `real_volume` e `tick_volume` sao campos distintos. Se o codigo so
         mandar um, a comparacao vira a razao 354x que confundiu o
         diagnostico em 05/12.

    O MT5 e substituido por um falso (`sys.modules`), porque o modulo real so
    existe dentro do Wine.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE.parent / "bridge"))


def _instala_mt5_falso(monkeypatch, rates=None, info=None):
    """Poe um MetaTrader5 falso no sys.modules e devolve o que foi pedido."""
    chamadas = {}

    def copy_rates_range(symbol, timeframe, de, ate):
        chamadas["rates"] = (symbol, timeframe, de, ate)
        return rates

    def symbol_info(symbol):
        chamadas["info"] = symbol
        return info

    falso = SimpleNamespace(copy_rates_range=copy_rates_range,
                            symbol_info=symbol_info)
    monkeypatch.setitem(sys.modules, "MetaTrader5", falso)
    return chamadas


def _servico():
    import server  # noqa: PLC0415

    return server.MT5Service


# --------------------------------------------------------------- copy_rates
def test_copy_rates_range_serializa_em_json_com_os_dois_volumes(monkeypatch):
    # struct array do numpy tem `.dtype.names`; replicamos o minimo.
    class Barra(dict):
        pass

    class Dtype:
        names = ("time", "open", "high", "low", "close",
                 "tick_volume", "real_volume", "spread")

    class Rates(list):
        dtype = Dtype()

    barra = Barra(time=1796387400, open=171225.0, high=172220.0, low=170895.0,
                  close=172215.0, tick_volume=49110, real_volume=491100,
                  spread=5)
    _instala_mt5_falso(monkeypatch, rates=Rates([barra]))

    srv = _servico()
    saida = srv.__new__(srv).exposed_copy_rates_range("WINZ26", 16408, 0, 1)

    # Contrato 1: JSON (str), nao dict — senao vira netref e `.get()` e recusado.
    assert isinstance(saida, str), "a ponte tem de serializar; senao o RPyC devolve netref"

    dados = json.loads(saida)
    assert len(dados) == 1
    b = dados[0]
    assert b["open"] == 171225.0 and b["high"] == 172220.0
    assert b["low"] == 170895.0 and b["close"] == 172215.0
    # Contrato 2: os DOIS volumes, separados. Trocar um pelo outro foi o que
    # gerou a razao 354x contra o banco.
    assert b["tick_volume"] == 49110
    assert b["real_volume"] == 491100
    assert b["tick_volume"] != b["real_volume"]


def test_copy_rates_range_sem_dado_devolve_lista_vazia_nao_none(monkeypatch):
    # `copy_rates_range` devolve None quando o simbolo/timeframe nao tem dado.
    # None pelo RPyC obriga quem chama a tratar; [] e o contrato combinado.
    _instala_mt5_falso(monkeypatch, rates=None)
    srv = _servico()
    saida = srv.__new__(srv).exposed_copy_rates_range("WINZ26", 1, 0, 1)
    assert json.loads(saida) == []


def test_copy_rates_range_sem_real_volume_no_dtype_nao_quebra(monkeypatch):
    # Simbolo com apenas tick_volume: `real_volume` nao existe no dtype.
    class Dtype:
        names = ("time", "open", "high", "low", "close", "tick_volume", "spread")

    class Rates(list):
        dtype = Dtype()

    _instala_mt5_falso(monkeypatch, rates=Rates([
        {"time": 1, "open": 1.0, "high": 2.0, "low": 1.0, "close": 2.0,
         "tick_volume": 7, "spread": 5},
    ]))
    srv = _servico()
    dados = json.loads(srv.__new__(srv).exposed_copy_rates_range("X", 1, 0, 1))
    assert dados[0]["real_volume"] == 0
    assert dados[0]["tick_volume"] == 7


# ---------------------------------------------------------------- symbol_info
def test_symbol_info_serializa_e_traz_o_nome_do_contrato(monkeypatch):
    info = SimpleNamespace(name="WINZ26", description="Futuro Mini Ibovespa",
                           path="B3\\FUT", digits=0, point=1.0, spread=5,
                           trade_tick_size=5.0, trade_tick_value=0.2,
                           volume_min=1.0, trade_contract_size=1.0,
                           session_deals=250000, session_buy_orders=100,
                           session_sell_orders=90, expiration_time=1798761600)
    _instala_mt5_falso(monkeypatch, info=info)

    srv = _servico()
    saida = srv.__new__(srv).exposed_symbol_info("WINZ26")
    assert isinstance(saida, str), "JSON, nao dict — mesma razao de copy_rates"

    dados = json.loads(saida)
    # O nome e o dado que resolve "e outro vencimento?": WINZ26 != WINF27.
    assert dados["name"] == "WINZ26"
    assert dados["digits"] == 0
    assert dados["point"] == 1.0
    assert dados["spread"] == 5


def test_symbol_info_de_simbolo_inexistente_devolve_none(monkeypatch):
    # Quando o contrato nao existe, o MT5 devolve None. A ponte tem de
    # repassar None (e nao "null" string, nem {}), para o chamador distinguir
    # "nao existe" de "existe e veio vazio".
    _instala_mt5_falso(monkeypatch, info=None)
    srv = _servico()
    assert srv.__new__(srv).exposed_symbol_info("NAOEXISTE") is None
