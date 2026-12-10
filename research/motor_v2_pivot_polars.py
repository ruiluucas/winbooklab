from __future__ import annotations

import polars as pl

N_NIVEIS = 3

def pivot_book(book: pl.DataFrame, n_niveis: int = N_NIVEIS) -> pl.DataFrame:
    bid = (
        book.filter(pl.col("lado") == 2)
            .filter(pl.col("nivel") <= n_niveis - 1)
            .with_columns(pl.col("nivel").alias("n"))
    )
    ask = (
        book.filter(pl.col("lado") == 1)
            .filter(pl.col("nivel") - 10 <= n_niveis - 1)
            .filter(pl.col("nivel") >= 10)
            .with_columns((pl.col("nivel") - 10).alias("n"))
    )
    b = pl.concat([bid, ask])

    preco = (
        b.group_by(["ts", "lado", "n"], maintain_order=True)
         .agg(pl.col("preco").max())
         .pivot(values="preco", index="ts", on=["lado", "n"],
                aggregate_function="max", maintain_order=True)
    )
    vol = (
        b.group_by(["ts", "lado", "n"], maintain_order=True)
         .agg(pl.col("volume").sum())
         .pivot(values="volume", index="ts", on=["lado", "n"],
                aggregate_function="sum", maintain_order=True)
    )

    def _col(lado: int, k: int) -> str:
        return f"{{{lado},{k}}}"

    out = preco.select("ts")
    for k in range(n_niveis):
        out = out.with_columns(
            preco[_col(2, k)].alias(f"bid{k}"),
            preco[_col(1, k)].alias(f"ask{k}"),
        )
    for k in range(n_niveis):
        out = out.with_columns(
            (vol[_col(2, k)] if _col(2, k) in vol.columns
             else pl.lit(0.0)).fill_null(0.0).alias(f"qbid{k}"),
            (vol[_col(1, k)] if _col(1, k) in vol.columns
             else pl.lit(0.0)).fill_null(0.0).alias(f"qask{k}"),
        )

    out = out.filter(
        pl.col("bid0").is_not_null()
        & pl.col("ask0").is_not_null()
        & (pl.col("ask0") > pl.col("bid0"))
    ).sort("ts")

    return out.with_columns(
        pl.col(c).fill_null(0.0)
        for c in out.columns if c.startswith(("bid", "ask", "qbid", "qask"))
    )
