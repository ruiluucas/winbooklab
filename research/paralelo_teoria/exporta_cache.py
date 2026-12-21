from __future__ import annotations

"""Onda 0 — exporta UM cache parquet (polars) dos 5 dias para
research/paralelo_teoria/cache_202612/ para os 16 agentes (zero SQL na Onda 1).

Uso:
  env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/exporta_cache.py

Saida (research/paralelo_teoria/cache_202612/):
  ticks_YYYYMMDD.parquet : ts_ns, last, vol, flags_tick, lado_valido (-1/0/+1),
                           is_gap_after (bool: gap > GAP_ALERTA_S depois deste)
  book_YYYYMMDD.parquet  : ts_ns, n_linhas, mid, spread, Q_b0..Q_b9,
                           Q_a0..Q_a9, P_b0..P_b9, P_a0..P_a9, is_gap_after
  (BID = lado 2, nivel 0..9; ASK = lado 1, nivel 10..19.)

Fontes: research/cache/win_YYYYMMDD.parquet (loader cache_loader) e a tabela
tick do TimescaleDB. Sanitizacao: ask < bid e last <= 0 excluidos; flags em
3 baldes: lado_valido = ((flags & 96) in (32, 64)) ? (BUY ? +1 : -1) : 0.
"""
import os
import sys

import numpy as np
import polars as pl

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RAIZ + "/research")

import cache_loader as C  # noqa: E402
import sanitizacao as S  # noqa: E402

SAIDA = os.path.join(RAIZ, "research", "paralelo_teoria", "cache_202612")
DIAS = list(C.DIAS)
GAP_S = S.GAP_ALERTA_S


def _lado_valido(flags):
    f = np.asarray(flags).astype(np.int64)
    buy = (f & 32) > 0
    sell = (f & 64) > 0
    out = np.zeros(len(f), dtype=np.int8)
    out[buy & ~sell] = 1
    out[sell & ~buy] = -1
    return out


def exporta_tick(dia: str):
    d = C.carrega(dia, janela=False)
    _ts, _last, _vol = d._ts_all, d._last_all, d._vol_all
    _bid, _ask, _flags = d._bid_all, d._ask_all, d._flags_all
    ok = np.isfinite(_last) & (_last > 0) & np.isfinite(_bid) & np.isfinite(_ask)
    ok &= (_bid > 0) & (_ask > 0) & (_ask >= _bid)
    ts_ns = (_ts * 1e9).astype(np.int64)[ok]
    # is_gap_after REAL: diff(ts_ns) > GAP_ALERTA_S nos ticks ja filtrados.
    # (bug anterior: escrevia zeros; achado pelo agente 2B.)
    gap = np.zeros(len(ts_ns), dtype=bool)
    if len(ts_ns) > 1:
        gap[:-1] = (np.diff(ts_ns) / 1e9) > GAP_S
    df = pl.DataFrame({
        "ts_ns": ts_ns,
        "last": _last[ok].astype(np.float64),
        "vol": _vol[ok].astype(np.float64),
        "flags_tick": _flags[ok].astype(np.int32),
        "lado_valido": _lado_valido(_flags[ok]),
        "is_gap_after": gap,
    })
    return df


def exporta_book(dia: str):
    d = C.carrega(dia, janela=False)
    pb, qb, pa, qa = d._pb_all, d._qb_all, d._pa_all, d._qa_all
    n = len(d._bts_all)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    spread = pa[:, 0] - pb[:, 0]
    tot_b = qb.sum(axis=1)
    tot_a = qa.sum(axis=1)
    tot = np.maximum(tot_b + tot_a, 1.0)
    dados = {
        "ts_ns": (d._bts_all * 1e9).astype(np.int64),
        "n_linhas": d.nlin.astype(np.int16),
        "mid": mid.astype(np.float64),
        "spread": spread.astype(np.float64),
        "is_gap_after": d.gap_apos.astype(bool),
    }
    for k in range(10):
        dados[f"Q_b{k}"] = qb[:, k].astype(np.float64)
        dados[f"P_b{k}"] = (qb[:, k] / tot).astype(np.float64)
        dados[f"Q_a{k}"] = qa[:, k].astype(np.float64)
        dados[f"P_a{k}"] = (qa[:, k] / tot).astype(np.float64)
    return pl.DataFrame(dados)


def main():
    os.makedirs(SAIDA, exist_ok=True)
    for dia in DIAS:
        dd = dia.replace("-", "")
        t = exporta_tick(dia)
        b = exporta_book(dia)
        t.write_parquet(os.path.join(SAIDA, f"ticks_{dd}.parquet"))
        b.write_parquet(os.path.join(SAIDA, f"book_{dd}.parquet"))
        print(f"{dia}: ticks={t.height} book={b.height} "
              f"lado_valido: +1={int((t['lado_valido']==1).sum())} "
              f"-1={int((t['lado_valido']==-1).sum())} "
              f"0={int((t['lado_valido']==0).sum())} "
              f"gaps_book={int(b['is_gap_after'].sum())}", flush=True)
    print("->", SAIDA)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
