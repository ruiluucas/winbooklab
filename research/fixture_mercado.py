"""Fixture determinístico do mercado, em pandas — a REFERÊNCIA da migração.

POR QUE NÃO USAR O BANCO
    O banco tem 3 minutos de coleta (10:11–10:14 de 01/12) e nada mais: os
    4 dias que sustentaram a v2 foram perdidos. Congelar baseline em cima de
    uma amostra que muda a cada segundo não prova nada — a próxima leitura já
    é outro mercado.

    Este gerador produz ticks e book com semente fixa e propriedades escolhidas
    para exercitar os pontos onde pandas e Polars divergem:

      - microprice e book_skew (precisa de par bid/ask nos 5 níveis)
      - agressão em janela (expiração por tempo, não por linha)
      - absorção (volume alto, deslocamento baixo)
      - exaustão (agressão que seca)
      - gap de dados no meio (o caso que já custou um dia inteiro de análise)
      - leilão com preço 0 (o que degenerava POC/VAH/VAL)

GERADOR É A ESPECIFICAÇÃO
    Qualquer diferença entre pandas e Polars sobre ESTES dados é diferença de
    implementação, não de mercado. É o que permite tolerância de 1e-9 em vez de
    "parece igual".
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

SEED = 20261201
BRT = timezone(timedelta(hours=-3))
TICK = 5.0          # tamanho do tick do WIN
#: Níveis por lado no book. 10 é o que o COLETOR grava (medido 08/12:
#: BID 0..9, ASK 10..19). Era 5 no coletor antigo — se este número mudar,
#: `carrega_book` e `pivot_book` precisam mudar junto.
N_NIVEIS = 10
BASE = 179_000.0    # preço inicial
N_MIN = 180         # 3 horas de pregão em minutos


def gera_ticks(n_min: int = N_MIN, seed: int = SEED) -> pd.DataFrame:
    """Ticks do WIN com regimes: calmo, tendência, absorção, seca e gap."""
    rng = np.random.default_rng(seed)
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=BRT)

    # ---- preço: passeio aleatório com regimes ---------------------------------
    n = n_min * 60
    regime = np.ones(n)
    regime[int(n * 0.25):int(n * 0.45)] = 4.0      # tendência
    regime[int(n * 0.60):int(n * 0.72)] = 0.2      # absorção: quase parado
    regime[int(n * 0.80):int(n * 0.88)] = 3.0      # seca: anda e para

    passos = rng.normal(0, 1, n) * regime
    mid = BASE + np.round(np.cumsum(passos) / TICK) * TICK

    # ---- gap de dados: 90 s ausentes (o caso do 19/11 e do 24/11) -------------
    gap_ini, gap_fim = int(n * 0.50), int(n * 0.50) + 90
    manter = np.ones(n, dtype=bool)
    manter[gap_ini:gap_fim] = False

    # ---- agressão: compra/venda, com seca no fim do movimento -----------------
    força = np.abs(rng.normal(1.0, 0.4, n)).clip(0.1, 4.0)
    lado = np.sign(passos + rng.normal(0, 0.3, n))
    lado[lado == 0] = 1

    df = pd.DataFrame({
        "ts": [t0 + timedelta(seconds=i) for i in range(n)],
        "mid": mid,
        "bid": mid - 2.5,
        "ask": mid + 2.5,
        "last": np.where(lado > 0, mid + 2.5, mid - 2.5),
        "volume": np.maximum(1, (força * rng.integers(1, 6, n)).astype(float)),
        "lado": lado.astype(int),
    })[manter].reset_index(drop=True)

    # ---- leilão: dois segundos com last = 0 (não pode entrar no perfil) -------
    df.loc[5, "last"] = 0.0
    df.loc[6, "last"] = 0.0

    df["time_msc"] = (df["ts"].astype("int64") // 10**6).astype("int64")
    return df


def gera_book(ticks: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    """Book de 10 níveis por lado, alinhado aos ticks (um snapshot por segundo).

    CONVENÇÃO DE `nivel` (não é índice de linha) — CORRIGIDA 08/12/2026
        BID usa **0..9** e ASK usa **10..19**. É o que o COLETOR grava hoje:
        medido no banco de 08/12, `lado=2` ocupa 0..9 e `lado=1` ocupa 10..19,
        com 2.314.440 linhas cada.

        Esta fixture gerava 5 níveis por lado (ASK em 5..9) — o formato do
        coletor ANTIGO. Enquanto isso, `carrega_book` filtrava o banco em
        5..9 também, e os dois concordavam com um formato que o dado real não
        tem. Quando `carrega_book` foi corrigido, o teste passou a acusar
        divergência entre pandas (certo) e polars (certo para a fixture velha).

        A fixture agora espelha o DADO REAL. Se o coletor mudar de novo, este
        é o ponto que falha primeiro — e é bom que seja, porque a partir daqui
        todo o resto herda a convenção.
    """
    rng = np.random.default_rng(seed + 1)
    linhas = []
    for _, t in ticks.iterrows():
        centro = round(t["mid"] / TICK) * TICK
        for nivel in range(N_NIVEIS):
            linhas.append((t["ts"], 2, nivel, centro - TICK * (nivel + 1),
                           float(rng.integers(10, 200))))
            linhas.append((t["ts"], 1, N_NIVEIS + nivel,
                           centro + TICK * (nivel + 1),
                           float(rng.integers(10, 200))))
    return pd.DataFrame(linhas, columns=["ts", "lado", "nivel", "preco", "volume"])


if __name__ == "__main__":
    import hashlib

    tk = gera_ticks()
    bk = gera_book(tk)
    sha = hashlib.sha256(
        pd.util.hash_pandas_object(tk, index=True).values.tobytes()).hexdigest()
    print(f"ticks: {len(tk)} linhas | book: {len(bk)} linhas")
    print(f"intervalo: {tk['ts'].iloc[0]} -> {tk['ts'].iloc[-1]}")
    print(f"gap de linhas: {len(tk)} de {N_MIN*60} "
          f"({len(tk)/(N_MIN*60):.1%} mantidas)")
    print(f"sha256(ticks) = {sha}")
    print(f"mid: min {tk['mid'].min():.0f} max {tk['mid'].max():.0f}")
