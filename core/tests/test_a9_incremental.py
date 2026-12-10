from __future__ import annotations

import os
import random
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio import a9  # noqa: E402
from winbookcore.dominio.a9_incremental import (  # noqa: E402
    DesvioIncremental, ZigZagIncremental, ZonasIncrementais,
)

def _serra(n: int, passo: int = 5, seed: int = 7) -> list[float]:
    rng = random.Random(seed)
    v = 170_000.0
    out = []
    for _ in range(n):
        v += rng.choice([-passo, passo, 0, passo * 2, -passo * 2])
        out.append(v)
    return out

def _tendencia(n: int, passo: float = 2.5) -> list[float]:
    return [170_000 + i * passo for i in range(n)]

@pytest.mark.parametrize("mids", [
    _serra(500),
    _serra(5_000),
    _tendencia(2_000),
    [170_000.0] * 300,
    [170_000, 170_100, 170_000],
    [170_000, 169_900, 170_000],
])
def test_zigzag_incremental_identico(mids):
    z = ZigZagIncremental(a9.FILTRO_ZIG)
    for m in mids:
        z.add(m)
    assert z.pernadas() == a9.zigzag(mids, a9.FILTRO_ZIG)

def test_zigzag_incremental_identico_em_dado_real_sintetico():
    mids = _serra(10_000, passo=5, seed=42)
    z = ZigZagIncremental(a9.FILTRO_ZIG)
    for m in mids:
        z.add(m)
    assert z.pernadas() == a9.zigzag(mids, a9.FILTRO_ZIG)

@pytest.mark.parametrize("mids", [
    _serra(500),
    _serra(3_000),
    _tendencia(1_000),
    [170_000.0] * 100,
])
def test_zonas_incremental_identico(mids):
    zn = ZonasIncrementais()
    for m in mids:
        zn.add(m)
    assert zn.zonas() == a9.zonas_de(mids)

def test_zonas_incremental_preserva_ordem_e_largura():
    zn = ZonasIncrementais()
    for m in _serra(4_000, seed=11):
        zn.add(m)
    zs = zn.zonas()
    for lo, hi in zs:
        assert lo <= hi
        assert hi - lo >= a9.TICK * 2
    assert zs == a9.zonas_de(_serra(4_000, seed=11))

def test_desvio_incremental_igual_a_varredura():
    mids = _serra(20_000, seed=3)
    d = DesvioIncremental()
    for m in mids:
        d.add(m)

    n = len(mids)
    media = sum(mids) / n
    var = sum((x - media) ** 2 for x in mids) / (n - 1)
    assert d.sigma() == round(var ** 0.5, 1)

def test_desvio_com_poucos_pontos_nao_quebra():
    d = DesvioIncremental()
    assert d.sigma() == 0.0
    d.add(170_000.0)
    assert d.sigma() == 0.0
    d.add(170_010.0)
    assert d.sigma() == 7.1

def test_percentis_nao_mudam():
    mids = _serra(8_000, seed=5)
    z = ZigZagIncremental(a9.FILTRO_ZIG)
    for m in mids:
        z.add(m)
    inc = z.pernadas()
    ref = a9.zigzag(mids, a9.FILTRO_ZIG)

    assert a9.pct(inc, a9.ALVO_PCT) == a9.pct(ref, a9.ALVO_PCT)
    assert a9.pct(inc, a9.STOP_PCT) == a9.pct(ref, a9.STOP_PCT)

def test_incremental_custa_o_do_mid_novo_nao_o_dia():
    import time

    mids = _serra(100_000, seed=9)

    def _carga_de_referencia() -> None:
        acc = 0.0
        prev = 0.0
        for m in mids:
            if m > prev:
                acc += m - prev
            prev = m

    t0 = time.perf_counter()
    _carga_de_referencia()
    dt_ref = time.perf_counter() - t0

    z = ZigZagIncremental(a9.FILTRO_ZIG)
    zn = ZonasIncrementais()
    d = DesvioIncremental()

    t0 = time.perf_counter()
    for m in mids:
        z.add(m)
        zn.add(m)
        d.add(m)
    dt = time.perf_counter() - t0

    razao = dt / max(dt_ref, 1e-6)

    assert razao < 60, (
        f"100 mil mids custaram {razao:.0f}x a carga de referência "
        f"({dt:.3f}s vs {dt_ref:.4f}s) — deixou de ser O(1). Medido em "
        f"máquina livre: ~20x.")

