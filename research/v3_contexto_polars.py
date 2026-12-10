from __future__ import annotations

import numpy as np
import polars as pl

PERTO_PTS = 50.0
JANELA_PERGADA = 300

def cortes_contexto(df: pl.DataFrame, ev: list[dict], poc: float, vah: float,
                    val: float, vwap: float) -> pl.DataFrame:
    if not ev:
        return pl.DataFrame()

    mid_np = df["mid"].to_numpy()
    n = len(mid_np)

    linhas = []
    for e in ev:
        i = int(e["i"])
        if i < 0 or i >= n:
            raise IndexError(f"evento com i={i} fora da série de {n} pontos")
        m = float(mid_np[i])
        dist = min(abs(m - vah), abs(m - val), abs(m - poc), abs(m - vwap))
        hora = e["ts"].hour
        i0 = max(0, i - JANELA_PERGADA)
        janela = mid_np[i0:i + 1]
        esticada = float(janela.max() - janela.min()) if len(janela) else 0.0
        linhas.append({
            **{k: v for k, v in e.items() if k not in ("i",)},
            "dist_estrutura": dist,
            "hora": hora,
            "esticada": esticada,
            "manha": 9 <= hora < 12,
        })

    base = pl.DataFrame(linhas)

    q1 = float(base["esticada"].quantile(1 / 3, interpolation="linear"))
    q2 = float(base["esticada"].quantile(2 / 3, interpolation="linear"))
    base = base.with_columns(
        pl.when(pl.col("esticada") <= q1).then(pl.lit("fraca"))
          .when(pl.col("esticada") <= q2).then(pl.lit("media"))
          .otherwise(pl.lit("forte")).alias("forca"),
        (pl.col("dist_estrutura") <= PERTO_PTS).alias("perto"),
    )
    return base
