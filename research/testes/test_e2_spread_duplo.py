
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "research"))
sys.path.insert(0, str(RAIZ / "core" / "python"))

from winbookcore.dominio.parametros import (  # noqa: E402
    CORRETAGEM_PTS, EMOL_PTS, SLIPPAGE_PTS, SPREAD_PTS,
)
from wbl_research.execucao.simulador import (  # noqa: E402
    LivroParaExecucao, PerfilDeExecucao, custo_por_contrato, executa_mercado,
)

CUSTO_DOMINIO = SPREAD_PTS + EMOL_PTS + CORRETAGEM_PTS + SLIPPAGE_PTS

def _livro(bid: float = 171_000.0, ask: float = 171_005.0, vol: float = 10_000):
    ladder = [(2, bid - 5 * i, vol) for i in range(5)] + \
             [(1, ask + 5 * i, vol) for i in range(5)]
    return LivroParaExecucao(ladder, bid, ask)

def _round_trip_pts(perfil, livro=None):
    livro = livro or _livro()
    fluxo = 1e12
    compra = executa_mercado(perfil, livro, 1, 1, fluxo)
    venda = executa_mercado(perfil, livro, -1, 1, fluxo)
    assert compra.preco_medio is not None and venda.preco_medio is not None
    cruzamento = compra.preco_medio - venda.preco_medio
    return cruzamento + custo_por_contrato(perfil)

def test_perfil_default_custa_o_custo_dominio_na_ida_e_volta():
    p = PerfilDeExecucao()
    custo = _round_trip_pts(p)
    assert custo == pytest.approx(CUSTO_DOMINIO, abs=1e-6), (
        f"round trip do perfil default = {custo:.2f} pts, esperado "
        f"{CUSTO_DOMINIO:.2f}. A diferenca de {custo - CUSTO_DOMINIO:.2f} pts "
        f"e o spread cobrado duas vezes: uma no preco do book (ASK/BID) e "
        f"outra no `slippage_pts`.")

def test_spread_nao_entra_duas_vezes():
    p = PerfilDeExecucao()
    estreito = _round_trip_pts(p, _livro(171_000.0, 171_002.0))
    largo = _round_trip_pts(p, _livro(171_000.0, 171_010.0))
    assert largo - estreito == pytest.approx(8.0, abs=1e-6), (
        f"variar o spread do book em 8 pts mudou o custo em "
        f"{largo - estreito:.2f}: algum componente esta somando o spread de novo")

def test_componentes_somam_ao_dominio_uma_vez_cada():
    p = PerfilDeExecucao(slippage_pts=0.0)
    sem_spread = _round_trip_pts(p, _livro(171_000.0, 171_000.0))
    assert sem_spread == pytest.approx(EMOL_PTS + CORRETAGEM_PTS, abs=1e-6), (
        f"com book de spread zero o custo devia ser so taxa "
        f"({EMOL_PTS + CORRETAGEM_PTS:.2f}); deu {sem_spread:.2f}")

    com_spread = _round_trip_pts(p, _livro(171_000.0, 171_005.0))
    assert com_spread == pytest.approx(SPREAD_PTS + EMOL_PTS + CORRETAGEM_PTS,
                                       abs=1e-6), (
        f"spread de 5 no book devia custar 5 + taxas; deu {com_spread:.2f}")

def test_estresse_custa_mais_e_nao_e_o_default():
    base = PerfilDeExecucao()
    duro = PerfilDeExecucao(slippage_pts=base.slippage_pts + 2.5)
    custo_duro = _round_trip_pts(duro)

    assert custo_duro > _round_trip_pts(base), (
        "o cenario de estresse tem de custar MAIS que o base")
    assert custo_duro - _round_trip_pts(base) == pytest.approx(5.0, abs=1e-6)

def test_estresse_nunca_afrouxa():
    with pytest.raises(ValueError):
        PerfilDeExecucao(estresse=0.8)
