from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl

GAP_ALERTA_S = 3.0
QUARENTENA_S = 10.0

def detecta_gaps(ts: pl.Series) -> list[dict]:
    if ts.len() == 0:
        return []
    dt = ts.diff().dt.total_seconds().to_numpy()
    valores = ts.to_list()
    gaps = []
    for i in np.flatnonzero(dt > GAP_ALERTA_S):
        ini = valores[i - 1] if i > 0 else valores[i]
        fim = valores[i]
        dur = float((fim - ini).total_seconds())
        gaps.append({
            "ini": ini, "fim": fim, "dur": dur,
            "fim_quarentena": fim + timedelta(seconds=QUARENTENA_S),
        })
    return gaps

def cruza_gap(gaps: list[dict], t0: datetime, horizonte_s: float) -> dict | None:
    t1 = t0 + timedelta(seconds=horizonte_s)
    for g in gaps:
        if t0 <= g["fim_quarentena"] and t1 >= g["ini"]:
            return g
    return None

def _posicao(ts: pl.Series, t: datetime) -> int:
    ts_utc = ts.dt.convert_time_zone("UTC") if ts.dtype.time_zone else ts
    alvo = t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)
    alvo = alvo.astimezone(timezone.utc)
    if not ts.dtype.time_zone:
        alvo = alvo.replace(tzinfo=None)
    return int(ts_utc.search_sorted(alvo, side="left"))

def mede_ativos(s, i0: int, lado: int):
    from limpeza_gap import mede_ativos as _pandas_mede
    return _pandas_mede(s, i0, lado)

def controle_horario(df: pl.DataFrame, ts: pl.Series, ts0: datetime,
                     lado: int, rng, gaps: list[dict],
                     n_controle: int, horizonte_s: float) -> float:
    vals = []
    for _ in range(n_controle):
        t = ts0 + timedelta(seconds=int(rng.integers(-120, 121)))
        if cruza_gap(gaps, t, horizonte_s):
            continue
        i = _posicao(ts, t)
        if i >= ts.len():
            continue
        v = mede_ativos(df, i, lado)
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else float("nan")

def controle_drift(df: pl.DataFrame, ts: pl.Series, lado: int, rng,
                   gaps: list[dict], n: int, horizonte_s: float) -> float:
    vals = []
    tentativas = 0
    total = ts.len()
    while len(vals) < n and tentativas < n * 20:
        tentativas += 1
        i = int(rng.integers(0, total))
        t = ts[i]
        if cruza_gap(gaps, t, horizonte_s):
            continue
        v = mede_ativos(df, i, lado)
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else float("nan")
