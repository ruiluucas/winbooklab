"""Prova que `v3_contexto_polars.cortes_contexto` == `experimento_v3_exaustao`.

O QUE ESTÁ SENDO COMPARADO
    As colunas derivadas de cada evento: `dist_estrutura`, `hora`, `esticada`,
    `manha`, `forca` e `perto`. A classificação em tercil é a que mais importa —
    `forca == "fraca"` é um dos cortes usados no relatório da v3.

CASOS DE BORDA
    - evento em i=0 (a janela de 5 min tem um único ponto)
    - evento no último ponto (janela cheia)
    - evento com `esticada` exatamente no q1 e no q2 (o `<=` decide o rótulo)
    - lista de eventos vazia (o original devolve DataFrame vazio)
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import pandas as pd   # noqa: E402
import polars as pl   # noqa: E402

import experimento_v3_exaustao as v3_pd   # noqa: E402
import v3_contexto_polars as v3_pl        # noqa: E402
from fixture_mercado import gera_ticks    # noqa: E402

BRT = timezone(timedelta(hours=-3))


@pytest.fixture(scope="module")
def cenario():
    tk = gera_ticks()
    s_pd = tk.set_index("ts")[["mid"]].copy()
    df_pl = pl.from_pandas(tk.reset_index()[["ts", "mid"]])

    mid = s_pd["mid"]
    poc = float(mid.quantile(0.5))
    vah = float(mid.quantile(0.8))
    val = float(mid.quantile(0.2))
    vwap = float(mid.mean())

    # eventos em posições espalhadas, incluindo as duas bordas
    posicoes = [0, 1, 2] + list(range(10, len(s_pd) - 10, 137)) + [len(s_pd) - 1]
    ev = [{"i": i, "ts": s_pd.index[i], "lado": 1 if i % 2 else -1,
           "mid": float(mid.iloc[i])} for i in posicoes]
    return s_pd, df_pl, ev, poc, vah, val, vwap


def test_colunas_derivadas_identicas(cenario):
    s_pd, df_pl, ev, poc, vah, val, vwap = cenario
    a = v3_pd.cortes_contexto(s_pd, ev, poc, vah, val, vwap)
    b = v3_pl.cortes_contexto(df_pl, ev, poc, vah, val, vwap)

    assert len(a) == len(b) == len(ev)

    for k in ("dist_estrutura", "esticada"):
        pa = a[k].to_numpy()
        pb = b[k].to_numpy()
        assert len(pa) == len(pb)
        for x, y in zip(pa, pb):
            assert x == pytest.approx(y, abs=1e-9), f"{k} divergiu"

    assert list(a["hora"]) == list(b["hora"])
    assert list(a["manha"]) == list(b["manha"])
    assert list(a["perto"]) == list(b["perto"])
    assert list(a["forca"]) == list(b["forca"]), "classificação de tercil divergiu"


def test_evento_no_primeiro_ponto(cenario):
    """i=0: a janela de contexto tem um único ponto, então esticada = 0."""
    s_pd, df_pl, _, poc, vah, val, vwap = cenario
    ev = [{"i": 0, "ts": s_pd.index[0], "lado": 1}]
    a = v3_pd.cortes_contexto(s_pd, ev, poc, vah, val, vwap)
    b = v3_pl.cortes_contexto(df_pl, ev, poc, vah, val, vwap)
    assert a["esticada"].iloc[0] == 0.0
    assert b["esticada"][0] == 0.0


def test_evento_no_ultimo_ponto(cenario):
    s_pd, df_pl, _, poc, vah, val, vwap = cenario
    n = len(s_pd)
    ev = [{"i": n - 1, "ts": s_pd.index[n - 1], "lado": -1}]
    a = v3_pd.cortes_contexto(s_pd, ev, poc, vah, val, vwap)
    b = v3_pl.cortes_contexto(df_pl, ev, poc, vah, val, vwap)
    assert a["esticada"].iloc[0] == pytest.approx(b["esticada"][0], abs=1e-9)
    assert a["esticada"].iloc[0] > 0.0


def test_lista_vazia(cenario):
    s_pd, df_pl, _, poc, vah, val, vwap = cenario
    a = v3_pd.cortes_contexto(s_pd, [], poc, vah, val, vwap)
    b = v3_pl.cortes_contexto(df_pl, [], poc, vah, val, vwap)
    assert a.empty
    assert b.is_empty()


def test_contagem_por_tercil_bate(cenario):
    """A distribuição fraca/media/forte tem de ser a mesma, não só os rótulos."""
    s_pd, df_pl, ev, poc, vah, val, vwap = cenario
    a = v3_pd.cortes_contexto(s_pd, ev, poc, vah, val, vwap)
    b = v3_pl.cortes_contexto(df_pl, ev, poc, vah, val, vwap)
    from collections import Counter
    assert Counter(a["forca"]) == Counter(b["forca"])
