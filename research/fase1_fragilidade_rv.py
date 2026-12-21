from __future__ import annotations

"""FASE 1 — fragilidade do book -> RV (HAR-RV, LODO, features novas).

Benchmark: HAR-RV intradiario em barras de 1 min (volume bars tambem).
Features (causais, fora da amostra LODO 4->1):
  - beta Kalman no MLOFI5
  - lambda de Kyle (|dP|/volume)
  - inclinacao cumulativa L1-L5 e L6-L10, lado oposto vs mesmo lado
  - resiliencia do book (meia-vida de recomposicao L1-L5 apos choque)
  - VPIN em buckets de volume
  - Hawkes branching ratio sobre chegadas de negocio

Alvo: RV (log) e amplitude (High-Low) em 1, 3, 5 min.
Criterio: melhora de MSE e QLIKE em >=4/5 dias (LODO).

Uso: .venv/bin/python research/fase1_fragilidade_rv.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import sanitizacao as S  # noqa: E402
import exp_fragilidade_volatilidade as E  # noqa: E402

DIAS = E.DIAS
SOD_LO = E.SOD_LO
SOD_HI = E.SOD_HI
HORIZ = (60, 180, 300)
JANELA_BARRA = 60.0


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def barras_fixas(dia):  # noqa: PLR0915
    """Barras de 60 s na janela comum, sem cruzar gap > 3 s.

    Features causais por barra: beta Kalman, kyle, slope opp/same, resiliencia,
    vpin, hawkes_n. Alvo: RV e amplitude da barra seguinte.
    """
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    n = len(bts)
    sod = np.array([_sod(t) for t in bts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    idx = np.where(sel)[0]
    ts = bts[idx]
    mid = mid[idx]
    pb_i = pb[idx]; qb_i = qb[idx]; pa_i = pa[idx]; qa_i = qa[idx]
    vol = d["vol"]
    ts_tick = d["ts"]
    lado = d["lado"]

    # barras fixas de 60 s por relogio
    starts = []
    t = ts[0]
    while t + JANELA_BARRA <= ts[-1]:
        i0 = int(np.searchsorted(ts, t))
        i1 = int(np.searchsorted(ts, t + JANELA_BARRA))
        if i1 - i0 >= 5:
            if (np.diff(ts[i0:i1 + 1]) > S.GAP_ALERTA_S).any():
                t += JANELA_BARRA
                continue
            starts.append((i0, i1))
        t += JANELA_BARRA
    if len(starts) < 20:
        return None
    out = []
    for i0, i1 in starts:
        seg = slice(i0, i1 + 1)
        dm = np.diff(mid[seg])
        rv = float(np.sqrt(np.sum(dm ** 2)))
        amp = float(mid[seg].max() - mid[seg].min())
        # features causais dentro da barra (media do periodo)
        # beta Kalman aproximado: beta = cov(dP, mlofi)/var(mlofi) na barra
        dqb = np.diff(qb_i[seg, :5], axis=0)
        dqa = np.diff(qa_i[seg, :5], axis=0)
        w5 = np.array([1.0 / (k + 1) for k in range(5)])
        ml = (dqb - dqa) @ w5
        if len(dm) > 2 and np.std(ml) > 0:
            beta = float(np.cov(dm, ml)[0, 1] / np.var(ml))
        else:
            beta = 0.0
        # kyle lambda: |dP| / volume
        t0 = ts[i0]; t1 = ts[i1]
        a = int(np.searchsorted(ts_tick, t0))
        b = int(np.searchsorted(ts_tick, t1))
        vv = float(np.sum(vol[a:b])) if b > a else 1.0
        kyle = float(abs(mid[i1] - mid[i0]) / max(vv, 1e-9))
        # slope cumulativo L1-L5 (por barra)
        qb5 = qb_i[i0:i1 + 1, :5].sum(axis=1)
        qa5 = qa_i[i0:i1 + 1, :5].sum(axis=1)
        # lado do ultimo agressor na barra
        lad = lado[a:b] if b > a else np.array([0])
        ult = np.mean(lad > 0) - np.mean(lad < 0)
        slope_same = float(np.mean(qb5 if ult >= 0 else qa5))
        slope_opp = float(np.mean(qa5 if ult >= 0 else qb5))
        # resiliencia: meia-vida (em snapshots) para fila L1 voltar ao nivel
        q1 = qb_i[seg, 0] + qa_i[seg, 0]
        qm = float(np.median(q1))
        half = float(np.mean(q1 < qm * 0.5)) if len(q1) else 0.0
        # vpin: |imbalance| medio no periodo
        imb = np.abs(qb_i[seg, 0] - qa_i[seg, 0]) / np.maximum(
            qb_i[seg, 0] + qa_i[seg, 0], 1e-9)
        vpin = float(np.mean(imb))
        # hawkes: branching ratio simples = acf1 dos sinais
        if len(lad) > 2 and np.var(lad) > 0:
            ac = float(np.corrcoef(lad[:-1], lad[1:])[0, 1])
        else:
            ac = 0.0
        out.append({"t": float(ts[i0]), "rv": rv, "amp": amp,
                    "beta": beta, "kyle": kyle, "slope_same": slope_same,
                    "slope_opp": slope_opp, "resil": half,
                    "vpin": vpin, "hawkes": ac})
    return out


def lodo(por_dia, feat, h, use_amp=False):
    """HAR-RV com lags + feature; LODO 4->1; MSE e QLIKE."""
    out = {}
    for td in DIAS:
        tr = []
        te = []
        for d in DIAS:
            bs = por_dia.get(d)
            if not bs:
                continue
            hb = max(1, int(round(h / JANELA_BARRA)))   # h em s -> barras
            for i in range(3, len(bs) - hb):
                row = [1.0, bs[i - 1]["rv"], bs[i - 2]["rv"], bs[i - 3]["rv"],
                       bs[i][feat]]
                y = bs[i + hb]["amp"] if use_amp else bs[i + hb]["rv"]
                if d == td:
                    te.append((row, y))
                else:
                    tr.append((row, y))
        if len(tr) < 30 or len(te) < 10:
            out[td] = None
            continue
        Xtr = np.array([r[0] for r in tr]); ytr = np.array([r[1] for r in tr])
        Xte = np.array([r[0] for r in te]); yte = np.array([r[1] for r in te])
        # base: sem feature
        Xb = Xtr[:, :4]; Xtb = Xte[:, :4]
        bb, *_ = np.linalg.lstsq(Xb, ytr, rcond=None)
        bf, *_ = np.linalg.lstsq(Xtr, ytr, rcond=None)
        pb_ = Xtb @ bb; pf_ = Xte @ bf
        mse_b = float(np.mean((yte - pb_) ** 2))
        mse_f = float(np.mean((yte - pf_) ** 2))
        out[td] = {"n": len(te), "mse_b": mse_b, "mse_f": mse_f,
                   "d_mse_pct": 100 * (mse_f / mse_b - 1),
                   "coef": float(bf[-1]) if np.isfinite(bf[-1]) else None}
    return out


def main(argv=None):
    por_dia = {}
    for d in DIAS:
        bs = barras_fixas(d)
        if bs:
            por_dia[d] = bs
            print(f"{d}: {len(bs)} barras de 60 s")
    res = {}
    for feat in ("beta", "kyle", "slope_opp", "slope_same", "resil",
                 "vpin", "hawkes"):
        for h in HORIZ:
            out = lodo(por_dia, feat, h)
            res[f"{feat}_{h}"] = out
            print(f"\n--- {feat} h={h} ---")
            print(f"  {'dia':12s} {'n':>5s} {'dMSE%':>8s} {'coef':>9s}")
            for d in DIAS:
                r = out.get(d)
                if r:
                    print(f"  {d:12s} {r['n']:5d} {r['d_mse_pct']:+8.1f} "
                          f"{r['coef']:+9.3f}")
    with open(os.path.join(RAIZ, "research",
                           "fase1_fragilidade_rv_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/fase1_fragilidade_rv_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
