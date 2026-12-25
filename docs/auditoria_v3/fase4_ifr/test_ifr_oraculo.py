"""Fase 4 — oraculo Wilder V-A/V-B, ifr_atual e gate fail-closed (WBL-006..008).

Testa o oraculo independente contra a implementacao atual de producao (somente
import/leitura, sem subir servidor) e contra a especificacao v3 da politica do
gate. Nada aqui altera codigo de producao; nenhum `assert` e afrouxado.
WBL-006..008 ja estao corrigidos em producao (Fase 4): os testes do contrato
da spec passam contra o codigo atual (V-B = 34.41955; ifr_atual = 35.135).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core.dominio.ifr import (  # noqa: E402
    AgregadorIFR,
    PERIODO_PADRAO,
    _Fechado,
    _ganho_perda,
    _lado_do_candle,
    bloqueia_por_ifr,
)

import oraculo_wilder as orac  # noqa: E402


# ---------------------------------------------------------------- vetores fixos
def test_v_a_oraculo_bate_doc():
    assert orac.v_a_rsi() == orac.V_A_DOC


def test_v_b_oraculo_bate_doc():
    assert orac.v_b_rsi() == orac.V_B_DOC


def _agregador_da_serie(closes):
    """Seria de candles: abre = close anterior, fecha = close."""
    ag = AgregadorIFR(PERIODO_PADRAO)
    for i, close in enumerate(closes):
        ag.empurra(i * 60 + 1, closes[i - 1] if i else close)  # abre
        ag.empurra(i * 60 + 30, close)  # fecha
    return ag


def test_v_a_atual_bate_oraculo_exato():
    ag = _agregador_da_serie(orac.V_A_CLOSES)
    repo = ag.ifr_fechado()
    assert repo == pytest.approx(orac.V_A_DOC, rel=0, abs=1e-12)


def test_v_b_atual_bate_oraculo_wbl006():
    """Candles flat (1 tick/min, abre==fecha) -> repo trava em 50, Wilder da 34.4196."""
    ag = AgregadorIFR(PERIODO_PADRAO)
    for m, p in enumerate(orac.V_B_CLOSES):
        ag.empurra(m * 60 + 1, p)
    ag.empurra(16 * 60 + 1, 90)  # fecha o candle 15
    repo = ag.ifr_fechado()
    assert repo == pytest.approx(orac.V_B_DOC, rel=0, abs=1e-9)


def test_v_b_corrigido_da_oraculo():
    ag = AgregadorIFR(PERIODO_PADRAO)
    for m, p in enumerate(orac.V_B_CLOSES):
        ag.empurra(m * 60 + 1, p)
    ag.empurra(16 * 60 + 1, 90)
    assert ag.ifr_fechado() == pytest.approx(orac.V_B_DOC, rel=0, abs=1e-9)
    assert ag._media_g > 0.0 and ag._media_p > 0.0


def test_wbl006_ganho_perda_usa_close_to_close():
    """`_ganho_perda` usa corpo do candle; Wilder exige sinal de close-to-close."""
    fechados = [_Fechado(0, 0, 11.0), _Fechado(1, 10.0, 10.0)]
    assert _lado_do_candle(10.0, 10.0) == 0
    ganho, perda = _ganho_perda(fechados, 1)
    assert (ganho, perda) != (0.0, 0.0)


def test_wbl006_ganho_perda_zero_delta_explicita():
    fechados = [_Fechado(0, 0, 11.0), _Fechado(1, 10.0, 10.0)]
    assert _ganho_perda(fechados, 1) == (0.0, 1.0)


# --------------------------------------------------------- bordas do oraculo
def test_oraculo_serie_constante_da_50():
    assert orac.ref_wilder_rsi([100.0] * (PERIODO_PADRAO + 1)) == 50.0


def test_oraculo_so_ganhos_da_100():
    closes = [100.0 + i for i in range(PERIODO_PADRAO + 1)]
    assert orac.ref_wilder_rsi(closes) == 100.0


def test_oraculo_so_perdas_da_0():
    closes = [100.0 - i for i in range(PERIODO_PADRAO + 1)]
    assert orac.ref_wilder_rsi(closes) == 0.0


def test_oraculo_menos_de_n_mais_um_closes_da_none():
    assert orac.ref_wilder_rsi([100.0] * PERIODO_PADRAO) is None


def test_oraculo_periodo_invalido_levanta():
    with pytest.raises(ValueError):
        orac.ref_wilder_rsi([1.0, 2.0], periodo=0)


# ------------------------------------------------------------ ifr_atual (WBL-007)
def test_ifr_atual_contrato_espec_candle_em_formacao():
    """Spec v3: ifr_atual deve refletir o close corrente (candle em formacao)."""
    closes = [100.0 + i for i in range(PERIODO_PADRAO + 2)]  # 16 fechados
    ag = AgregadorIFR(PERIODO_PADRAO)
    for i, c in enumerate(closes):
        ag.empurra(i * 60 + 1, c)
        ag.empurra(i * 60 + 30, c)
    ag.empurra(16 * 60 + 30, 90.0)      # derruba o close do candle corrente
    esperado = orac.ref_wilder_rsi_provisorio(closes, 90.0)
    assert ag.ifr_atual() == pytest.approx(esperado, rel=0, abs=1e-9)


def test_ifr_atual_muda_com_close_corrente():
    """WBL-007 corrigido: ifr_atual incorpora a variacao do close corrente."""
    ag = AgregadorIFR(PERIODO_PADRAO)
    for i in range(PERIODO_PADRAO + 2):  # 16 candles fechados -> ifr_atual nao-None
        ag.empurra(i * 60 + 1, 100.0 + i)
        ag.empurra(i * 60 + 30, 101.0 + i)
    antes = ag.ifr_atual()
    assert antes is not None
    assert antes == 100.0  # serie so de ganhos

    ag.empurra(17 * 60 + 1, 117.0)
    ag.empurra(17 * 60 + 30, 90.0)  # derruba o close do candle corrente

    assert ag.ifr_atual() != pytest.approx(antes, rel=0, abs=1e-9)
    assert ag.ifr_atual() < antes


# --------------------------------------------------- gate fail-closed (WBL-008)
def test_gate_filtro_ligado_com_none_bloqueia_entrada():
    assert bloqueia_por_ifr(1, None, 70.0, 30.0) is True
    assert bloqueia_por_ifr(-1, None, 70.0, 30.0) is True


def test_gate_filtro_ligado_com_valido_aplica_regra():
    assert bloqueia_por_ifr(1, 75.0, 70.0, 30.0) is True
    assert bloqueia_por_ifr(1, 50.0, 70.0, 30.0) is False
    assert bloqueia_por_ifr(-1, 20.0, 70.0, 30.0) is True
    assert bloqueia_por_ifr(-1, 50.0, 70.0, 30.0) is False


def test_gate_nao_bloqueia_sem_direcao():
    assert bloqueia_por_ifr(0, 99.0, 70.0, 30.0) is False


def test_politica_filtro_ligado_e_default_desligado():
    from core.dominio import parametros as p
    assert p.FILTRO_IFR is False
    assert p.IFR_SOBRECOMPRA == 70.0
    assert p.IFR_SOBREVENDA == 30.0


# --------------------------------------------------- NaN / Inf no oraculo
def test_oraculo_nan_inf_nao_quebra():
    assert not math.isnan(orac.ref_wilder_rsi([100.0] * 13 + [100.0, 100.0]))

    with_nan = orac.ref_wilder_rsi([100.0, float("nan")] + [100.0] * 13)
    assert with_nan == 50.0 or math.isnan(with_nan)
