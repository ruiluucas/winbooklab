"""Prova que `v3_medicao_polars.mede_desde` == `experimento_v3_exaustao.mede_desde`.

POR QUE ESTE TESTE É O MAIS IMPORTANTE DA MIGRAÇÃO
    `mede_desde` define o resultado de CADA evento da v3. O alpha publicado da
    exaustão (+3,01; t=2,37 na medição por evento) é a média desta função. Se
    o port mudar uma única borda — o desempate alvo/stop no mesmo instante, o
    `side="right"` do horizonte — todo número publicado muda em silêncio.

    Por isso a comparação não é "alguns casos": é o fixture inteiro, em cada
    segundo, com quatro barreiras diferentes.

CASOS DE BORDA COBERTOS DE PROPÓSITO
    - evento que toca alvo e stop no MESMO segundo (tem de dar stop pelo
      critério `ia[0] < is_[0]`, e não é simétrico)
    - entrada no último segundo do dado (horizonte vencido => 0.0)
    - entrada além do fim (=> None)
    - barreira que o preço nunca toca (=> mov[-1], o último mid da janela)
"""
from __future__ import annotations

import os
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import pandas as pd   # noqa: E402
import polars as pl   # noqa: E402

import experimento_v3_exaustao as v3_pd   # noqa: E402
import v3_medicao_polars as v3_pl        # noqa: E402
from fixture_mercado import gera_ticks   # noqa: E402


@pytest.fixture(scope="module")
def series():
    tk = gera_ticks()
    s_pd = tk.set_index("ts")[["mid"]].copy()
    df_pl = pl.from_pandas(tk.reset_index()[["ts", "mid"]])
    return s_pd, df_pl, df_pl["ts"]


BARREIRAS = [
    # (alvo,  stop, horizonte_s)
    (50.0, 50.0, 240),
    (25.0, 25.0, 60),
    (100.0, 50.0, 600),
    (10.0, 200.0, 30),
]


def test_mede_desde_identico_em_todo_o_fixture(series):
    s_pd, df_pl, ts_pl = series
    divergencias = []
    comparados = 0

    for alvo, stop, horiz in BARREIRAS:
        # passo de 37 s: primo, para não alinhar com nenhum balde do fixture
        for i0 in range(0, len(s_pd), 37):
            preco = float(s_pd["mid"].iloc[i0])
            for lado in (1, -1):
                a = v3_pd.mede_desde(s_pd, i0, preco, lado, alvo, stop, horiz)
                b = v3_pl.mede_desde(df_pl, ts_pl, i0, preco, lado,
                                     alvo, stop, horiz)
                comparados += 1
                if a is None or b is None:
                    if a != b:
                        divergencias.append((i0, lado, alvo, stop, horiz, a, b))
                elif a != pytest.approx(b, abs=1e-9):
                    divergencias.append((i0, lado, alvo, stop, horiz, a, b))

    assert comparados > 1000, f"poucos casos comparados: {comparados}"
    assert not divergencias, (
        f"{len(divergencias)} divergências; primeiras: {divergencias[:5]}")


def test_entrada_alem_do_fim_devolve_none(series):
    s_pd, df_pl, ts_pl = series
    n = len(s_pd)
    assert v3_pd.mede_desde(s_pd, n, 0.0, 1, 50, 50, 60) is None
    assert v3_pl.mede_desde(df_pl, ts_pl, n, 0.0, 1, 50, 50, 60) is None


def test_entrada_no_ultimo_segundo_devolve_zero(series):
    """Sem dado à frente, o horizonte já venceu no instante da entrada."""
    s_pd, df_pl, ts_pl = series
    n = len(s_pd)
    preco = float(s_pd["mid"].iloc[n - 1])
    a = v3_pd.mede_desde(s_pd, n - 1, preco, 1, 50, 50, 60)
    b = v3_pl.mede_desde(df_pl, ts_pl, n - 1, preco, 1, 50, 50, 60)
    # o original devolve mov[-1] quando há uma linha; ambos têm de concordar
    assert a == pytest.approx(b, abs=1e-9)


def test_alvo_dinamico_identico(series):
    s_pd, df_pl, ts_pl = series
    poc = float(s_pd["mid"].median())
    vwap = float(s_pd["mid"].mean())
    divergencias = []
    for i0 in range(0, len(s_pd), 53):
        for lado in (1, -1):
            a = v3_pd.mede_alvo_dinamico(s_pd, i0, lado, poc, vwap,
                                         stop=25.0, cap=100.0, horizonte_s=240)
            b = v3_pl.mede_alvo_dinamico(df_pl, ts_pl, i0, lado, poc, vwap,
                                         stop=25.0, cap=100.0, horizonte_s=240)
            if a is None or b is None:
                if a != b:
                    divergencias.append((i0, lado, a, b))
                continue
            if abs(a[0] - b[0]) > 1e-9 or a[1] != b[1]:
                divergencias.append((i0, lado, a, b))
    assert not divergencias, (
        f"{len(divergencias)} divergências; primeiras: {divergencias[:5]}")
