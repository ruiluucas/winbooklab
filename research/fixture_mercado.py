from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

SEED = 20261201
BRT = timezone(timedelta(hours=-3))
TICK = 5.0
N_NIVEIS = 10
BASE = 179_000.0
N_MIN = 180

def gera_ticks(n_min: int = N_MIN, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=BRT)

    n = n_min * 60
    regime = np.ones(n)
    regime[int(n * 0.25):int(n * 0.45)] = 4.0
    regime[int(n * 0.60):int(n * 0.72)] = 0.2
    regime[int(n * 0.80):int(n * 0.88)] = 3.0

    passos = rng.normal(0, 1, n) * regime
    mid = BASE + np.round(np.cumsum(passos) / TICK) * TICK

    gap_ini, gap_fim = int(n * 0.50), int(n * 0.50) + 90
    manter = np.ones(n, dtype=bool)
    manter[gap_ini:gap_fim] = False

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

    df.loc[5, "last"] = 0.0
    df.loc[6, "last"] = 0.0

    df["time_msc"] = (df["ts"].astype("int64") // 10**6).astype("int64")
    return df

def gera_book(ticks: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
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
