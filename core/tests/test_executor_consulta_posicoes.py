"""O guardião recebe o EXECUTOR: ele precisa saber consultar posições.

POR QUE (03/12/2026 — defeito medido ao vivo)
    `posicoes()` e `negocios()` estavam só em `FonteMT5`. O guardião recebe o
    `ExecutorMT5`, então `getattr(executor, "posicoes")` devolvia None.

    Efeito no painel real: `risco.permitido = false` com
    `fonte = "indisponivel"`, apesar de a ponte estar saudável
    (`last_error = Success`). A proteção bloqueava tudo — silenciosamente
    errada, mas pelo menos fechada.

    Este teste falha se a delegação sumir.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.adaptadores.mt5 import ExecutorMT5  # noqa: E402


class FonteFalsa:
    """Imita `FonteMT5`: só os métodos de consulta e a ordem."""

    def __init__(self, posicoes=None, deals=None):
        self._pos = list(posicoes or [])
        self._deals = list(deals or [])

    def posicoes(self, symbol=None):
        return [dict(p) for p in self._pos]

    def negocios(self, de, ate, symbol=None):
        return [dict(d) for d in self._deals]


def test_executor_delega_posicoes():
    ex = ExecutorMT5(FonteFalsa(posicoes=[{"ticket": 1, "volume": 1.0}]))
    assert ex.posicoes() == [{"ticket": 1, "volume": 1.0}], (
        "ExecutorMT5 nao sabe consultar posicoes — o guardiao conclui "
        "'P&L indisponivel' com a ponte saudavel")


def test_executor_delega_negocios():
    ex = ExecutorMT5(FonteFalsa(deals=[{"ticket": 9, "profit": -10.0}]))
    assert ex.negocios(0, 1) == [{"ticket": 9, "profit": -10.0}]


def test_guarda_nao_fica_cego_com_executor_real():
    """A ligação que importa: guardião + executor de verdade."""
    from winbookcore.aplicacao.guardiao_risco import (
        MAGIC_WINBOOKLAB,
        GuardiaoDeRisco,
    )
    from winbookcore.dominio.risco import LimitesRisco

    fonte = FonteFalsa(
        posicoes=[{"ticket": 5, "symbol": "WINZ26", "magic": MAGIC_WINBOOKLAB,
                   "type": 0, "volume": 1.0, "profit": -5.0,
                   "price_current": 178000.0}],
        deals=[],
    )
    g = GuardiaoDeRisco(ExecutorMT5(fonte), LimitesRisco(), symbol="WINZ26",
                        intervalo_s=0.0)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["fonte"] == "corretora", (
        f"guardiao ficou cego ({d['fonte']}) com a ponte respondendo — "
        f"nenhum limite seria avaliado")
    assert d["resultado_dia_pts"] == -5.0
    assert d["permitido"] is True
