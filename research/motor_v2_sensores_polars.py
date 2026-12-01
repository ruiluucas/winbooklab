"""Sensores do motor v2 em Polars — `monta_sensores`.

O QUE ESTES NÚMEROS SÃO
    Todo gatilho da v2 é uma condição sobre colunas produzidas aqui:
    `z_agressao`, `impacto_preco`, `reload_ask/bid`, `ofi_norm`,
    `delta_microprice`. Se qualquer um deles desviar, o conjunto de eventos
    muda, e o alpha publicado deixa de ser o alpha medido.

TRADUÇÕES QUE MUDAM RESULTADO SE FEITAS NO AUTOMÁTICO

    diff()            pandas deixa NaN na 1ª linha; Polars também (se o
                      `DataFrame` for criado com null). A diferença aparece na
                      COMPARAÇÃO: `NaN > 0` no pandas é False; `null > 0` no
                      Polars é null, e num `when` isso cai no `otherwise`.
                      Toda comparação de `diff` precisa tratar null
                      explicitamente.

    rolling(n).sum()  pandas com `min_periods=1` soma o que existe; Polars
                      `rolling_sum(min_samples=1)` faz igual. O default do
                      Polars é `min_samples=None`, que EXIGE janela cheia —
                      usar o default zera 2 s do começo do dia.

    rolling(n).median()  ESTE é o sensor de regime. Em Polars, `rolling_median`
                      devolve f64 e aceita `min_samples`. Com `min_samples=60`
                      os primeiros 59 segundos ficam null — igual ao pandas,
                      que devolve NaN. Mantido de propósito: mudar isso muda o
                      conjunto de eventos da abertura.

    Series.diff().abs()  ->  `(pl.col(c) - pl.col(c).shift(1)).abs()`

    `.replace(0, np.nan)`  ->  `pl.when(pl.col(c) == 0).then(None).otherwise(c)`

    reindex(idx_seg)   O core deste arquivo: o book é indexado com
                       microssegundos e o tick é agregado por segundo. No
                       pandas isso é resample + reindex; em Polars é
                       `group_by_dynamic` + join pela chave truncada. O
                       `floor("s")` é obrigatório — sem ele o reindex não casa
                       e a agressão fica 0 em 100% das linhas (bug medido no
                       original antes de ser corrigido).

O QUE NÃO É PORTADO AQUI
    `pivot_book` (book em colunas) e os gatilhos ficam no arquivo do motor;
    este módulo recebe o pivot pronto, exatamente como o original.
"""
from __future__ import annotations

import numpy as np
import polars as pl

#: Janela curta de agressão, em segundos.
JANELA_AGRESSAO_S = 2
#: Mediana/MAD móvel do regime (15 min).
JANELA_Z_S = 15 * 60
#: 1,4826 = fator de consistência do MAD para distribuição normal.
FATOR_MAD = 1.4826


def _null_para_nan(col: str) -> pl.Expr:
    return pl.when(pl.col(col).is_null()).then(float("nan")).otherwise(pl.col(col))


def monta_sensores(ticks: pl.DataFrame, book_pivot: pl.DataFrame) -> pl.DataFrame:
    """Sensores por segundo, sobre a grade do book.

    Args:
        ticks: colunas `ts`, `lado`, `volume`, `last`.
        book_pivot: colunas `ts` e `bid0..bid4`, `ask0..ask4`,
            `qbid0..qbid4`, `qask0..qask4`. Ordenado por `ts`.

    Devolve o pivot enriquecido, ordenado por `ts`.
    """
    b = book_pivot.sort("ts")

    # --- mid, microprice, spread -------------------------------------------
    b = b.with_columns(
        pl.col("bid0").alias("bid"),
        pl.col("ask0").alias("ask"),
    ).with_columns(
        ((pl.col("bid") + pl.col("ask")) / 2.0).alias("mid"),
        (pl.col("ask") - pl.col("bid")).alias("spread"),
    )

    # --- OFI normalizado (topo) --------------------------------------------
    # A fórmula é ASSIMÉTRICA: os três casos (preço subiu / igual / desceu)
    # usam termos diferentes. `when/then` encadeado preserva a ordem —
    # `dpb > 0` primeiro. Inverter muda o sinal do OFI em toda a série.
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

    # --- microprice - mid ---------------------------------------------------
    tot0 = pl.col("qbid0") + pl.col("qask0")
    imb = pl.when(tot0 == 0).then(None).otherwise(pl.col("qbid0") / tot0)
    micro = imb * pl.col("ask") + (1 - imb) * pl.col("bid")
    b = b.with_columns((micro - pl.col("mid")).alias("delta_microprice"))

    # --- agressão por segundo ----------------------------------------------
    # O book é indexado com MICROSSEGUNDOS; o tick é agregado no segundo.
    # Sem o floor o join nunca casa e a agressão fica 0 em 100% das linhas.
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

    # --- janela curta de agressão (2 s) ------------------------------------
    w = int(JANELA_AGRESSAO_S)
    b = b.with_columns(
        pl.col("vol_compra").rolling_sum(w, min_samples=1).alias("agr_2s_c"),
        pl.col("vol_venda").rolling_sum(w, min_samples=1).alias("agr_2s_v"),
    ).with_columns(
        (pl.col("agr_2s_c") + pl.col("agr_2s_v")).alias("agr_2s"),
    )

    # --- z_agressao: mediana e MAD MÓVEL de 15 min -------------------------
    # `min_samples=60` de propósito: os primeiros 59 s ficam nulos, como o
    # original devolvia NaN. Mudar isso muda os eventos da abertura.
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

    # --- impacto_preco ------------------------------------------------------
    # |Δmid| na janela dividido pelo volume agredido, escala por 100 contratos.
    # `fillna(0.0)` quando a agressão é 0: é o comportamento do original e é o
    # bug registrado nº4 (metade dos segundos com impacto 0). Preservado.
    #
    # A 1ª linha não pode ser nula: `rolling_sum` do Polars devolve null nela
    # (sem valor anterior), e `null / agr` propaga. O original preenche 0.0 via
    # `fillna`, então o `otherwise` precisa cobrir o null do rolling também —
    # não só o da divisão.
    dp_jan = ((pl.col("mid") - pl.col("mid").shift(1)).abs()
              .rolling_sum(w, min_samples=1).fill_null(0.0))
    agr = pl.when(pl.col("agr_2s") == 0).then(None).otherwise(pl.col("agr_2s"))
    b = b.with_columns(
        pl.when(agr.is_null() | dp_jan.is_null()).then(0.0)
          .otherwise((dp_jan / agr) * 100.0).fill_null(0.0)
          .alias("impacto_preco"),
    )

    # --- reload_rate_l2: reposição nos 3 níveis ----------------------------
    dq_ask = (pl.col("qask0") + pl.col("qask1") + pl.col("qask2")).diff()
    dq_bid = (pl.col("qbid0") + pl.col("qbid1") + pl.col("qbid2")).diff()
    b = b.with_columns(
        (dq_ask + pl.col("vol_compra")).fill_null(0.0).alias("reload_ask"),
        (dq_bid + pl.col("vol_venda")).fill_null(0.0).alias("reload_bid"),
    )

    # --- VWAP acumulado do dia ---------------------------------------------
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
    # O original faz ffill por segundo; sem isso, segundos sem tick ficam nulos
    # e todo limiar que dependa do vwap recusa o evento.
    b = b.with_columns(pl.col("_vwap").fill_null(strategy="forward").alias("vwap"))
    b = b.drop("_vwap")

    return b.drop("_s")
