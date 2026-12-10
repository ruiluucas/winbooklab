from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl

def _ts_utc(ts: pl.Series) -> pl.Series:
    return ts.dt.convert_time_zone("UTC") if ts.dtype.time_zone else ts

def _posicao(ts: pl.Series, t: datetime, side: str = "right") -> int:
    ts_utc = _ts_utc(ts)
    alvo = t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)
    alvo = alvo.astimezone(timezone.utc)
    if not ts.dtype.time_zone:
        alvo = alvo.replace(tzinfo=None)
    return int(ts_utc.search_sorted(alvo, side=side))

def mede_desde(df: pl.DataFrame, ts: pl.Series, i0: int, preco: float,
               lado: int, alvo: float, stop: float,
               horizonte_s: int) -> float | None:
    n = ts.len()
    if i0 >= n:
        return None
    fim = ts[i0] + timedelta(seconds=horizonte_s)
    i_fim = _posicao(ts, fim, side="right")
    if i_fim <= i0:
        return 0.0

    mov = (df["mid"].slice(i0, i_fim - i0).to_numpy() - preco) * lado
    ia = np.flatnonzero(mov >= alvo)
    is_ = np.flatnonzero(mov <= -stop)
    if len(ia) and (not len(is_) or ia[0] < is_[0]):
        return float(alvo)
    if len(is_):
        return float(-stop)
    return float(mov[-1])

def mede_alvo_dinamico(df: pl.DataFrame, ts: pl.Series, i0: int, lado: int,
                       poc: float, vwap: float, stop: float, cap: float,
                       horizonte_s: int) -> tuple[float, str] | None:
    if i0 >= ts.len():
        return None
    p0 = float(df["mid"][i0])
    alvos = [v for v in (poc, vwap) if np.isfinite(v)]
    cand = [(v - p0) * lado for v in alvos]
    cand = [c for c in cand if c > 0]
    alvo = min(min(cand), cap) if cand else cap
    r = mede_desde(df, ts, i0, p0, lado, alvo, stop, horizonte_s)
    if r is None:
        return None
    return r, ("estrutura" if cand and min(cand) <= cap else "cap")
