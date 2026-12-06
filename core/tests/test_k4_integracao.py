"""K4 de ponta a ponta: deals da corretora -> guardião bloqueia a entrada.

POR QUE ESTE TESTE EXISTE, ALÉM DOS UNITÁRIOS DE `realizado.perdas_consecutivas`
    Aqueles provam que a CONTAGEM está certa. Este prova que a contagem
    CHEGA na decisão — que era exatamente o defeito: a função existe, o
    limite existe, e nada os liga.

    O achado K4 era: `LimitesRisco.perdas_consecutivas_max = 3` configurado,
    `pode_operar` comparando com `r.perdas_consecutivas`, e esse campo
    alimentado por um default `0` que ninguém substituía.

    Aqui o guardião é o REAL, e a única coisa falsa é o adaptador da
    corretora (que devolve deals). O caminho `avaliar()` -> retrato ->
    `pode_operar` é o de produção.
"""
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
MAGIC = GuardiaoDeRisco(  # pega o mesmo magic que o guardião usa por padrão
    type("E", (), {"posicoes": lambda self, symbol=None: []})(),
    symbol=SIMB,
).magic


def _instante_no_dia(segundos_atras: float) -> int:
    """Epoch DENTRO de [meia-noite local, agora] — nunca no dia anterior.

    DEFEITO DE TESTE CORRIGIDO (06/12/2026 — 00:21 local)
        Os deals usavam `agora - 3000` ("fechou 50 min atrás"). Às 00:21 isso
        é 23:31 de ONTEM, e `soma_realizado` filtra por `janela_do_dia`, que
        começa na meia-noite local. Os deals eram descartados e o teste
        acusava "3 perdas seguidas NÃO bloquearam" sem nenhum defeito no
        guardião — passava 23 h por dia e falhava na primeira hora após a
        meia-noite.

    O guardião está certo; era a prova que oscilava com o relógio.
    """
    agora = int(time.time())
    inicio = int(time.mktime(time.localtime(agora)[:3] + (0, 0, 0, 0, 0, -1)))
    recuo = min(float(segundos_atras), float(agora - inicio))
    return int(agora - max(recuo, 0.0))


class Corretora:
    """Adaptador mínimo: sem posições abertas, com um histórico de deals."""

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
        "entry": 1,                      # SAÍDA
        "symbol": symbol,
        "magic": MAGIC if magic is None else magic,
    }


def _guarda(deals, **limites):
    g = GuardiaoDeRisco(Corretora(deals), LimitesRisco(**limites),
                        symbol=SIMB, intervalo_s=0.0)
    return g


def test_k4_tres_perdas_reais_bloqueiam_a_entrada():
    """O caso do achado: 3 perdas seguidas e o limite manda parar."""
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
    """Duas perdas, um ganho, uma perda: sequência = 1, entrada permitida."""
    deals = [
        _deal(-100.0, _instante_no_dia(4000)),
        _deal(-50.0, _instante_no_dia(3000)),
        _deal(+30.0, _instante_no_dia(2000)),
        _deal(-80.0, _instante_no_dia(1000)),
    ]

    d = _guarda(deals).avaliar(idade_dado_s=0.1)

    assert d["permitido"] is True, f"bloqueou sem sequência: {d['motivo']}"


def test_k4_duas_perdas_nao_bloqueiam():
    """O limite é 3: com 2 a entrada segue."""
    deals = [
        _deal(-100.0, _instante_no_dia(2000)),
        _deal(-50.0, _instante_no_dia(1000)),
    ]

    d = _guarda(deals).avaliar(idade_dado_s=0.1)

    assert d["permitido"] is True, d["motivo"]


def test_k4_deals_de_outro_symbol_nao_bloqueiam():
    """Sequência de outro ativo não pausa o nosso."""
    deals = [
        _deal(-100.0, _instante_no_dia(3000), symbol="WDOZ26"),
        _deal(-50.0, _instante_no_dia(2000), symbol="WDOZ26"),
        _deal(-80.0, _instante_no_dia(1000), symbol="WDOZ26"),
    ]

    d = _guarda(deals).avaliar(idade_dado_s=0.1)

    assert d["permitido"] is True, (
        f"deals de OUTRO ativo pausaram a operação: {d['motivo']}")


def test_k4_corretora_sem_negocios_bloqueia_por_pnl_indisponivel():
    """Adaptador sem `negocios()` não vira erro de sequência.

    O guardião BLOQUEIA, mas pelo motivo certo: sem `negocios()` o P&L do dia
    é desconhecido, e desconhecido no limite diário significa bloqueio —
    nunca zero (o erro perigoso). O que este teste garante é que a falta de
    `negocios()` não explode e não vira um motivo de PERDAS SEGUIDAS, que
    seria uma afirmação sem evidência.
    """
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
    """Um `int` passado pelo chamador NÃO pode ser sobrescrito pela derivação.

    Este é o contrapositivo do defeito que eu mesmo criei ao implementar:
    derivar sempre apagava o valor de quem passou `perdas_consecutivas=3`,
    e o teste de regra antigo (`test_perdas_consecutivas.py`) quebrou.
    """
    d = _guarda([]).avaliar(idade_dado_s=0.1, perdas_consecutivas=3)

    assert d["permitido"] is False, (
        "o valor explícito foi sobrescrito pela derivação dos deals")
    assert "perdas_consecutivas" in d["regras"]
