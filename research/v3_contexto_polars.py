"""`cortes_contexto` em Polars — anotação de contexto por evento.

O QUE ESTA FUNÇÃO FAZ
    Cada evento ganha: distância à estrutura mais próxima, hora, força da
    pernada (amplitude do mid em 5 min antes) e as marcas `manha`, `perto` e
    `forca` (tercil de `esticada`).

VIÉS CONHECIDO, PRESERVADO DE PROPÓSITO
    Os tercis são calculados sobre o CONJUNTO INTEIRO (quantile da coluna
    `esticada`), não dia a dia. Isso já foi apontado na auditoria de 01/12: a
    classificação de um evento de teste usa a distribuição que inclui os
    eventos de treino.

    Este arquivo NÃO corrige o viés. Corrigir o comportamento durante um port
    destrói o teste de equivalência — deixaria de ser "o mesmo código em outra
    biblioteca" e passaria a ser "outro código". O viés está registrado aqui e
    no relatório; a correção é decisão separada, com o resultado medido antes
    e depois.

DIFERENÇAS DE API QUE EXIGIRAM CUIDADO
    quantile([1/3, 2/3])  ->  quantile(1/3) e quantile(2/3) separados.
    A interpolação é a mesma (linear) nas duas bibliotecas.

    np.where aninhado  ->  when/then/otherwise encadeado.
    A comparação é `<=` nas DUAS pontas: um evento exatamente no q1 é "fraca",
    não "media". Trocar por `<` move eventos de fronteira e muda o filtro
    `forca == "fraca"`, que é um dos cortes do relatório.

    s.iloc[i]  ->  acesso por coluna no índice i. Polars é colunar: puxar a
    linha inteira custaria todas as colunas; aqui só se lê `mid`.
"""
from __future__ import annotations

import numpy as np
import polars as pl

#: Distância (pts) para considerar o preço "na estrutura".
PERTO_PTS = 50.0
#: Contexto da pernada: amplitude do mid nos 300 s anteriores.
JANELA_PERGADA = 300


def cortes_contexto(df: pl.DataFrame, ev: list[dict], poc: float, vah: float,
                    val: float, vwap: float) -> pl.DataFrame:
    """Anota cada evento com o contexto em que ele nasceu.

    Args:
        df: colunas `ts` e `mid`, ordenada por `ts`.
        ev: eventos com `i` (índice/posição) e `ts`.
        poc, vah, val, vwap: estruturas do dia (escalares, como no original).

    Devolve um DataFrame com uma linha por evento e as colunas originais mais
    `dist_estrutura`, `hora`, `esticada`, `manha`, `forca`, `perto`.

    Premissa herdada do original: `e["i"]` é posição em `df`, não label.
    """
    if not ev:
        return pl.DataFrame()

    mid_np = df["mid"].to_numpy()
    n = len(mid_np)

    linhas = []
    for e in ev:
        i = int(e["i"])
        if i < 0 or i >= n:
            # O original deixaria o pandas estourar aqui. Deixar estourar é
            # melhor que inventar linha: um índice inválido significa que a
            # lista de eventos e a série saíram de sincronia.
            raise IndexError(f"evento com i={i} fora da série de {n} pontos")
        m = float(mid_np[i])
        dist = min(abs(m - vah), abs(m - val), abs(m - poc), abs(m - vwap))
        hora = e["ts"].hour
        # OFF-BY-ONE QUE O TESTE PEGOU (01/12/2026)
        #   O original é `i0 = max(0, i - 300)`, e `iloc[i0:i+1]` é INCLUSIVO
        #   nas duas pontas: 301 pontos. Eu tinha escrito `- 300 + 1` (300
        #   pontos). Num ponto qualquer isso é invisível; no fixture, o ponto
        #   j=50 perdia a máxima da janela e `esticada` caía de 25 para 20 —
        #   um único valor deslocava o q1 de 25,0 para 21,67 e mudava a
        #   classificação de 15 eventos.
        #
        #   A janela é em PONTOS, não em segundos, apesar do nome da constante:
        #   depois de um gap de 90 s, 300 pontos cobrem mais que 5 minutos.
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

    # Tercis DENTRO do conjunto — mesmos quantis, mesma interpolação.
    #
    # ARMADILHA MEDIDA (01/12/2026): o `quantile` do Polars NÃO usa
    # interpolação linear por padrão — o default é `nearest`, que devolve um
    # valor OBSERVADO. No fixture, isso dá:
    #
    #     q=1/3   pandas (linear) 21,6667   polars (nearest) 20,0
    #     q=2/3   pandas (linear) 38,3333   polars (nearest) 40,0
    #
    # Efeito medido na classificação: 43 "fraca" vs 28. O filtro
    # `forca == "fraca"` passa a selecionar outro conjunto de eventos e o
    # alpha muda sem nenhum erro aparecer.
    #
    # `interpolation="linear"` é obrigatório para equivalência com pandas.
    q1 = float(base["esticada"].quantile(1 / 3, interpolation="linear"))
    q2 = float(base["esticada"].quantile(2 / 3, interpolation="linear"))
    base = base.with_columns(
        pl.when(pl.col("esticada") <= q1).then(pl.lit("fraca"))
          .when(pl.col("esticada") <= q2).then(pl.lit("media"))
          .otherwise(pl.lit("forte")).alias("forca"),
        (pl.col("dist_estrutura") <= PERTO_PTS).alias("perto"),
    )
    return base
