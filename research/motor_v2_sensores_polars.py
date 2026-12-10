from __future__ import annotations

import numpy as np
import polars as pl

JANELA_AGRESSAO_S = 2
JANELA_Z_S = 15 * 60
FATOR_MAD = 1.4826

def monta_sensores(ticks: pl.DataFrame, book_pivot: pl.DataFrame) -> pl.DataFrame:
    b = book_pivot.sort("ts")

    b = b.with_columns(
        pl.col("bid0").alias("bid"),
        pl.col("ask0").alias("ask"),
    ).with_columns(
        ((pl.col("bid") + pl.col("ask")) / 2.0).alias("mid"),
        (pl.col("ask") - pl.col("bid")).alias("spread"),
    )

    dpb = pl.col("bid") - pl.col("bid").shift(1)
    dpa = pl.col("ask") - pl.col("ask").shift(1)
    dqb = pl.col("qbid0") - pl.col("qbid0").shift(1)
    dqa = pl.col("qask0") - pl.col("qask0").shift(1)
    qb1 = pl.col("qbid0").shift(1)
    qa1 = pl.col("qask0").shift(1)

    b = b.with_columns(
        pl.when(dpb > 0).then(pl.col("qbid0"))
          .when(dpb == 0).then(dqb)
          .otherwise(-qb1).alias("_dwb"),
        pl.when(dpa > 0).then(-qa1)
          .when(dpa == 0).then(dqa)
          .otherwise(pl.col("qask0")).alias("_dwa"),
    ).with_columns(
        (pl.col("_dwb") - pl.col("_dwa")).alias("_ofi"),
    )

    prof = ((pl.col("qbid0") + pl.col("qask0")) / 2.0)
    b = b.with_columns(
        pl.when(prof == 0).then(None).otherwise(prof).alias("_prof"),
    ).with_columns(
        pl.when(pl.col("_prof").is_null()).then(None)
          .otherwise(pl.col("_ofi") / pl.col("_prof")).alias("ofi_norm"),
    ).drop(["_dwb", "_dwa", "_ofi", "_prof"])

    tot0 = pl.col("qbid0") + pl.col("qask0")
    imb = pl.when(tot0 == 0).then(None).otherwise(pl.col("qbid0") / tot0)
    micro = imb * pl.col("ask") + (1 - imb) * pl.col("bid")
    b = b.with_columns((micro - pl.col("mid")).alias("delta_microprice"))

    por_seg = (
        ticks.with_columns(pl.col("ts").dt.truncate("1s").alias("_s"))
             .group_by("_s")
             .agg(
                 pl.when(pl.col("lado") > 0).then(pl.col("volume"))
                   .otherwise(0.0).sum().alias("vol_compra"),
                 pl.when(pl.col("lado") < 0).then(pl.col("volume"))
                   .otherwise(0.0).sum().alias("vol_venda"),
             )
    )
    b = b.with_columns(pl.col("ts").dt.truncate("1s").alias("_s"))
    b = b.join(por_seg, on="_s", how="left")
    b = b.with_columns(
        pl.col("vol_compra").fill_null(0.0),
        pl.col("vol_venda").fill_null(0.0),
    ).with_columns(
        (pl.col("vol_compra") + pl.col("vol_venda")).alias("vol_agressor"),
    )

    w = int(JANELA_AGRESSAO_S)
    b = b.with_columns(
        pl.col("vol_compra").rolling_sum(w, min_samples=1).alias("agr_2s_c"),
        pl.col("vol_venda").rolling_sum(w, min_samples=1).alias("agr_2s_v"),
    ).with_columns(
        (pl.col("agr_2s_c") + pl.col("agr_2s_v")).alias("agr_2s"),
    )

    n = int(JANELA_Z_S)
    b = b.with_columns(
        pl.col("agr_2s").rolling_median(n, min_samples=60).alias("_med"),
    ).with_columns(
        (pl.col("agr_2s") - pl.col("_med")).abs().alias("_desvio"),
    ).with_columns(
        pl.col("_desvio").rolling_median(n, min_samples=60).alias("_mad"),
    ).with_columns(
        pl.when(pl.col("_mad") == 0).then(None)
          .otherwise((pl.col("agr_2s") - pl.col("_med"))
                     / (FATOR_MAD * pl.col("_mad"))).alias("z_agressao"),
    ).drop(["_med", "_desvio", "_mad"])

    dp_jan = ((pl.col("mid") - pl.col("mid").shift(1)).abs()
              .rolling_sum(w, min_samples=1).fill_null(0.0))
    agr = pl.when(pl.col("agr_2s") == 0).then(None).otherwise(pl.col("agr_2s"))
    b = b.with_columns(
        pl.when(agr.is_null() | dp_jan.is_null()).then(0.0)
          .otherwise((dp_jan / agr) * 100.0).fill_null(0.0)
          .alias("impacto_preco"),
    )

    dq_ask = (pl.col("qask0") + pl.col("qask1") + pl.col("qask2")).diff()
    dq_bid = (pl.col("qbid0") + pl.col("qbid1") + pl.col("qbid2")).diff()
    b = b.with_columns(
        (dq_ask + pl.col("vol_compra")).fill_null(0.0).alias("reload_ask"),
        (dq_bid + pl.col("vol_venda")).fill_null(0.0).alias("reload_bid"),
    )

    vwap_ticks = (
        ticks.with_columns(
            (pl.col("last") * pl.col("volume")).cum_sum().alias("_tp"),
            pl.col("volume").cum_sum().alias("_vv"),
        ).with_columns(
            pl.when(pl.col("_vv") == 0).then(None)
              .otherwise(pl.col("_tp") / pl.col("_vv")).alias("_vwap"),
            pl.col("ts").dt.truncate("1s").alias("_s"),
        ).select(["_s", "_vwap"])
         .group_by("_s").agg(pl.col("_vwap").last())
    )
    b = b.join(vwap_ticks, on="_s", how="left")
    b = b.with_columns(pl.col("_vwap").fill_null(strategy="forward").alias("vwap"))
    b = b.drop("_vwap")

    return b.drop("_s")
