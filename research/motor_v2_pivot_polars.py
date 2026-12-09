"""`pivot_book` em Polars — o book de 5+5 níveis em uma linha por ts.

O QUE ESTA FUNÇÃO PRODUZ
    Um DataFrame com `ts` e, por lado, `bid0..2`/`qbid0..2` e
    `ask0..2`/`qask0..2`. Todo sensor da v2 (OFI, microprice, reload) lê
    destas colunas.

CONVENÇÃO DE LADO (não mexer)
    lado 2 = BID, lado 1 = ASK. É a convenção do MT5 e está travada por teste
    no core (`test_arquitetura`, `contrato.js`). Inverter troca compra por
    venda em silêncio — inclusive aqui, onde o `n` normalizado depende dela.

TRADUÇÕES
    pivot_table(index, columns=[lado, n], aggfunc=max)
        -> group_by([ts, lado, n]).agg(max) + pivot.
        O `pivot` do Polars exige o `on` como coluna, não como índice.

    `out[out["ask0"] > out["bid0"]]`
        Filtro de book cruzado. Em Polars, `filter` com null retorna False
        automaticamente — mas isso PRECISA ser explícito no raciocínio: uma
        linha com `ask0` nulo seria descartada, e é o que queremos (book
        incompleto não serve para medir OFI).

    `fillna(0.0)`
        Os níveis que não existiram viram 0. O original faz isso DEPOIS do
        filtro de book cruzado; a ordem importa — se fosse antes, o filtro de
        `ask0 > bid0` receberia 0 em vez de NaN e reteria linha inválida.
"""
from __future__ import annotations

import polars as pl

#: Quantos níveis de cada lado entram no pivot (o motor usa 3).
N_NIVEIS = 3


def pivot_book(book: pl.DataFrame, n_niveis: int = N_NIVEIS) -> pl.DataFrame:
    """Uma linha por ts, com `bid0..{n-1}` e `ask0..{n-1}` do topo.

    Args:
        book: colunas `ts`, `lado`, `nivel`, `preco`, `volume`.
        n_niveis: quantos níveis por lado manter (default 3, como o motor).

    Devolve o pivot ordenado por `ts`, só com linhas onde o topo dos dois
    lados existe e `ask0 > bid0`, com os demais níveis em 0.0.
    """
    # O `n` normalizado separa os dois lados ANTES de subtrair 5: o
    # `when/then` do Polars avalia o `otherwise` sobre a coluna inteira, então
    # subtrair de tudo e filtrar depois cria níveis negativos para o BID
    # (`{1,-5}`, `{1,-4}`...). Filtrar por lado primeiro evita isso.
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

    # `maintain_order` NÃO é detalhe (medido 01/12/2026)
    #   O `pivot` do Polars não garante a ordem das linhas que o `group_by`
    #   produziu. Sem `maintain_order=True`, a saída pode vir em outra ordem, e
    #   como o motor usa POSIÇÃO (`.shift(1)`, `rolling`), todas as séries de
    #   diff/rolling ficam deslocadas — o valor existe, só cai na linha errada.
    #
    #   Sintoma medido no teste de equivalência: `delta_microprice` com 8,58 e
    #   `reload_ask` com 686 de diferença, com os vizinhos trocados. Nenhum
    #   erro, nenhum aviso — só números diferentes.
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

    # Nomes que o `pivot` do Polars produz para chave (lado, n).
    def _col(lado: int, k: int) -> str:
        return f"{{{lado},{k}}}"

    out = preco.select("ts")
    for k in range(n_niveis):
        out = out.with_columns(
            preco[_col(2, k)].alias(f"bid{k}"),
            preco[_col(1, k)].alias(f"ask{k}"),
        )
    for k in range(n_niveis):
        # níveis ausentes viram 0.0 — igual ao original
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
