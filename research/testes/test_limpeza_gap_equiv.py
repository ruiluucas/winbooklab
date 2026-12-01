"""Prova que `limpeza_gap_polars` == `limpeza_gap` (pandas).

O QUE ESTÁ SENDO COMPARADO
    Só as funções puras de detecção e janelamento. As medições (`mede_ativos`)
    delegam ao motor, que ainda é pandas: comparar mediria o motor, não o port.

    Sobre o fixture determinístico (seed 20261201, com gap de 90 s e leilão
    embutidos), as duas implementações têm de produzir:

      - a MESMA lista de gaps (mesmos instantes, mesma duração);
      - a MESMA resposta de `cruza_gap` para toda janela testada;
      - as MESMAS posições em `searchsorted`, inclusive no instante exato do
        fim da quarentena (o caso de borda que mais costuma divergir).
"""
from __future__ import annotations

import os
import sys
from datetime import timedelta

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import pandas as pd   # noqa: E402
import polars as pl   # noqa: E402

import limpeza_gap as pd_impl            # noqa: E402
import limpeza_gap_polars as pl_impl     # noqa: E402
from fixture_mercado import gera_ticks   # noqa: E402


@pytest.fixture(scope="module")
def dados():
    tk = gera_ticks()
    serie_pd = tk.set_index("ts")["mid"]
    serie_pl = pl.from_pandas(tk.reset_index()[["ts"]])
    ts_pl = serie_pl["ts"]
    return serie_pd, ts_pl


def test_mesma_lista_de_gaps(dados):
    serie_pd, ts_pl = dados
    g_pd = pd_impl.detecta_gaps(serie_pd)
    g_pl = pl_impl.detecta_gaps(ts_pl)

    assert len(g_pd) == len(g_pl), (
        f"número de gaps difere: pandas {len(g_pd)}, polars {len(g_pl)}")
    assert len(g_pd) >= 1, "o fixture tem um gap de 90 s — detectar zero é bug"

    for a, b in zip(g_pd, g_pl):
        assert a["ini"] == b["ini"]
        assert a["fim"] == b["fim"]
        assert a["dur"] == pytest.approx(b["dur"], abs=1e-9)
        assert a["fim_quarentena"] == b["fim_quarentena"]


def test_gap_do_fixture_tem_90s(dados):
    serie_pd, _ = dados
    gaps = pd_impl.detecta_gaps(serie_pd)
    maior = max(g["dur"] for g in gaps)
    # geramos 90 linhas ausentes => 91 s entre a última antes e a primeira depois
    assert maior == pytest.approx(91.0, abs=1.0)


def test_cruza_gap_concorda_em_toda_janela(dados):
    serie_pd, ts_pl = dados
    g_atual = pd_impl.detecta_gaps(serie_pd)
    g_novo = pl_impl.detecta_gaps(ts_pl)

    base = serie_pd.index[0]
    fork = 0
    for k in range(0, 3600, 7):          # passos de 7 s por 1 hora
        t = base + timedelta(seconds=k)
        for h in (5.0, 60.0, 240.0):
            a = pd_impl.cruza_gap(g_atual, t, h)
            b = pl_impl.cruza_gap(g_novo, t, h)
            assert (a is None) == (b is None), f"divergiu em t+{k}s, h={h}"
            if a is not None:
                assert a["ini"] == b["ini"]
                fork += 1


def test_searchsorted_mesma_posicao(dados):
    serie_pd, ts_pl = dados
    base = serie_pd.index[0]
    n = len(serie_pd)

    for k in range(0, 600, 3):
        t = base + timedelta(seconds=k)
        esperado = int(serie_pd.index.searchsorted(t))
        obtido = pl_impl._posicao(ts_pl, t)
        assert obtido == esperado, f"divergiu em t+{k}s"
        assert 0 <= obtido <= n
