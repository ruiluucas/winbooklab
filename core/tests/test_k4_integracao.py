from __future__ import annotations

import datetime as dt
import os
import sys
import time

CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(CORE, "python"))

from winbookcore.aplicacao.guardiao_risco import GuardiaoDeRisco  # noqa: E402
from winbookcore.dominio.risco import LimitesRisco  # noqa: E402

SIMB = "WINZ26"
MAGIC = GuardiaoDeRisco(
    type("E", (), {"posicoes": lambda self, symbol=None: []})(),
    symbol=SIMB,
).magic

def _instante_no_dia(segundos_atras: float) -> int:
    agora = int(time.time())
    inicio = int(time.mktime(time.localtime(agora)[:3] + (0, 0, 0, 0, 0, -1)))
    recuo = min(float(segundos_atras), float(agora - inicio))
    return int(agora - max(recuo, 0.0))

class Corretora:

    def __init__(self, deals):
        self._deals = deals
        self.consultas = 0

    def posicoes(self, symbol=None):
        return []

    def negocios(self, de, ate, symbol=None):
        self.consultas += 1
        return list(self._deals)

def _deal(profit, quando, symbol=SIMB, magic=None):
    return {
        "time": quando,
        "profit": profit,
        "entry": 1,
        "symbol": symbol,
        "magic": MAGIC if magic is None else magic,
    }

def _guarda(deals, **limites):
    g = GuardiaoDeRisco(Corretora(deals), LimitesRisco(**limites),
                        symbol=SIMB, intervalo_s=0.0)
    return g

def test_k4_tres_perdas_reais_bloqueiam_a_entrada():
    deals = [
        _deal(-100.0, _instante_no_dia(3000)),
        _deal(-50.0, _instante_no_dia(2000)),
        _deal(-80.0, _instante_no_dia(1000)),
    ]

    d = _guarda(deals).avaliar(idade_dado_s=0.1)

    assert d["permitido"] is False, (
        "3 perdas seguidas NÃO bloquearam — é o K4 de volta: a sequência "
        "está sendo derivada dos deals mas não chega em `pode_operar`")
    assert "perdas_consecutivas" in d["regras"], d["regras"]
    assert d["zerar"] is False, (
        "pausa por sequência bloqueia ENTRADA, não zera posição")

def test_k4_ganho_no_meio_libera_a_entrada():
    deals = [
        _deal(-100.0, _instante_no_dia(4000)),
        _deal(-50.0, _instante_no_dia(3000)),
        _deal(+30.0, _instante_no_dia(2000)),
        _deal(-80.0, _instante_no_dia(1000)),
    ]

    d = _guarda(deals).avaliar(idade_dado_s=0.1)

    assert d["permitido"] is True, f"bloqueou sem sequência: {d['motivo']}"

def test_k4_duas_perdas_nao_bloqueiam():
    deals = [
        _deal(-100.0, _instante_no_dia(2000)),
        _deal(-50.0, _instante_no_dia(1000)),
    ]

    d = _guarda(deals).avaliar(idade_dado_s=0.1)

    assert d["permitido"] is True, d["motivo"]

def test_k4_deals_de_outro_symbol_nao_bloqueiam():
    deals = [
        _deal(-100.0, _instante_no_dia(3000), symbol="WDOZ26"),
        _deal(-50.0, _instante_no_dia(2000), symbol="WDOZ26"),
        _deal(-80.0, _instante_no_dia(1000), symbol="WDOZ26"),
    ]

    d = _guarda(deals).avaliar(idade_dado_s=0.1)

    assert d["permitido"] is True, (
        f"deals de OUTRO ativo pausaram a operação: {d['motivo']}")

def test_k4_corretora_sem_negocios_bloqueia_por_pnl_indisponivel():
    g = GuardiaoDeRisco(
        type("E", (), {"posicoes": lambda self, symbol=None: []})(),
        LimitesRisco(), symbol=SIMB, intervalo_s=0.0)

    d = g.avaliar(idade_dado_s=0.1)

    assert d["permitido"] is False, (
        "sem P&L conhecido, operar é o erro perigoso")
    assert "perdas_consecutivas" not in d["regras"], (
        "atribuiu o bloqueio a perdas seguidas sem ter deals — motivo falso")
    assert "P&L" in d["motivo"] or "indisponivel" in d["motivo"].lower(), d["motivo"]

def test_k4_valor_explicito_continua_valendo():
    d = _guarda([]).avaliar(idade_dado_s=0.1, perdas_consecutivas=3)

    assert d["permitido"] is False, (
        "o valor explícito foi sobrescrito pela derivação dos deals")
    assert "perdas_consecutivas" in d["regras"]
