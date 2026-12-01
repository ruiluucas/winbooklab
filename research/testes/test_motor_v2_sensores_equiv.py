"""Prova que o pivot e os sensores da v2 em Polars == os pandas.

ESTE É O TESTE MAIS LARGO DA MIGRAÇÃO ATÉ AGORA
    Compara o DataFrame inteiro de sensores, coluna por coluna, sobre o
    fixture: `bid/ask/mid/spread`, `ofi_norm`, `delta_microprice`,
    `vol_compra/venda`, `agr_2s`, `z_agressao`, `impacto_preco`,
    `reload_ask/bid` e `vwap`.

    NaN e null são tratados como o MESMO estado "ausente". O pandas usa NaN,
    o Polars usa null; comparar `NaN != NaN` produziria 10.000 falhas falsas.

O TESTE DO BUG MEDIDO
    `test_agressao_nao_fica_zero`: se o `floor("s")` sumir, a agressão fica 0
    em 100% das linhas. Esse bug já aconteceu no original e está documentado
    no cabeçalho de `monta_sensores`. Aqui ele é travado nos dois lados.
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import pandas as pd   # noqa: E402
import polars as pl   # noqa: E402

import motor_v2_microestrutura as mv2        # noqa: E402
import motor_v2_pivot_polars as pv_pl        # noqa: E402
import motor_v2_sensores_polars as sn_pl     # noqa: E402
from fixture_mercado import gera_book, gera_ticks  # noqa: E402

COLUNAS = [
    "bid", "ask", "mid", "spread", "ofi_norm", "delta_microprice",
    "vol_compra", "vol_venda",
    "agr_2s_c", "agr_2s_v", "agr_2s",
    "z_agressao", "impacto_preco", "reload_ask", "reload_bid", "vwap",
]


@pytest.fixture(scope="module")
def dados():
    tk = gera_ticks()
    bk = gera_book(tk)
    pivot_pd = mv2.pivot_book(bk)
    sens_pd = mv2.monta_sensores(tk, pivot_pd)

    pivot_pl = pv_pl.pivot_book(pl.from_pandas(bk))
    sens_pl = sn_pl.monta_sensores(pl.from_pandas(tk), pivot_pl)
    return pivot_pd, sens_pd, pivot_pl, sens_pl


def test_pivot_mesmas_linhas(dados):
    pivot_pd, _, pivot_pl, _ = dados
    assert len(pivot_pd) == len(pivot_pl), (
        f"linhas: pandas {len(pivot_pd)}, polars {len(pivot_pl)}")
    assert list(pivot_pd.index) == pivot_pl["ts"].to_list()


def _para_numpy(col_pd, col_pl):
    a = np.asarray(col_pd, dtype=float)
    b = np.asarray(col_pl.to_numpy(), dtype=float).astype(float)
    # null do Polars vira NaN aqui; compara ausência com ausência
    b = np.where(pd.isna(col_pl.to_numpy().astype(object)), np.nan, b)
    return a, b


def test_sensores_identicos_coluna_a_coluna(dados):
    _, sens_pd, _, sens_pl = dados
    assert len(sens_pd) == len(sens_pl)

    problemas = []
    for c in COLUNAS:
        if c not in sens_pl.columns:
            problemas.append((c, "AUSENTE no polars"))
            continue
        a = np.asarray(sens_pd[c], dtype=float)
        b = sens_pl[c].cast(pl.Float64).to_numpy()
        nulos_a = np.isnan(a)
        nulos_b = pd.isna(b)
        if not np.array_equal(nulos_a, nulos_b):
            problemas.append((c, f"nulos diferem: pandas {nulos_a.sum()} "
                                 f"polars {nulos_b.sum()}"))
            continue
        mask = ~nulos_a
        if mask.any():
            d = np.abs(a[mask] - b[mask])
            if d.max() > 1e-9 * max(1.0, np.abs(a[mask]).max()):
                problemas.append((c, f"max diff {d.max():.6g}"))
    assert not problemas, f"divergências: {problemas}"


def test_agressao_nao_fica_zero(dados):
    """O bug do floor: sem `truncate('1s')` a agressão seria 0 em tudo."""
    _, sens_pd, _, sens_pl = dados
    assert sens_pd["agr_2s"].sum() > 0
    assert float(sens_pl["agr_2s"].sum()) > 0
    assert float(sens_pl["agr_2s"].sum()) == pytest.approx(
        float(sens_pd["agr_2s"].sum()), rel=1e-12)


def test_z_agressao_tem_nulos_no_comeco(dados):
    """`min_samples=60`: os primeiros 59 s não têm regime — nos dois lados."""
    _, sens_pd, _, sens_pl = dados
    a = sens_pd["z_agressao"].isna()
    b = sens_pl["z_agressao"].is_null().to_numpy()
    assert int(a.sum()) == int(b.sum())
    assert a.iloc[:59].all() and b[:59].all()
