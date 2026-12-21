from __future__ import annotations

"""Checagem 3 — Signature Plot (Var(dmid_tau)/tau) e H da log-volatilidade.

Signature Plot: para tau de 0,1 s a 15 min, Var(P[t+tau]-P[t])/tau
(com mid; leitura em ticks e pts). Localiza onde o bid-ask bounce morre.

H da log-vol (Gatheral et al): variograma log-log de
  m(2, Delta) = E[|log RV_{t+Delta} - log RV_t|^2] ~ Delta^{2H}
sobre log-RV em janelas disjuntas de 10 s e 30 s; compara com H do preco.

Uso: .venv/bin/python research/checa_fase3_signature.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import exp_fragilidade_volatilidade as E  # noqa: E402

DIAS = E.DIAS
SOD_LO = E.SOD_LO
SOD_HI = E.SOD_HI
TAUS = (0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 900)
DELTAS10 = (1, 2, 5, 10, 20, 50, 100)
DELTAS30 = (1, 2, 5, 10, 20, 50)


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def carrega(dia):
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    sod = np.array([_sod(t) for t in bts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    return bts[sel], mid[sel]


def signature(ts, mid):
    out = {}
    for tau in TAUS:
        j = np.searchsorted(ts, ts + tau)
        j = np.clip(j, 0, len(ts) - 1)
        ok = j > np.arange(len(ts))
        if ok.sum() < 20:
            continue
        d = (mid[j[ok]] - mid[ok]) ** 2
        out[str(tau)] = float(np.mean(d) / tau)
    return out


def h_logrv(ts, mid, delta_s=10.0):
    """log-RV em janelas disjuntas de delta_s; variograma log-log."""
    # RV por janela disjunta
    t0 = ts[0]
    t_end = ts[-1]
    starts = np.arange(t0, t_end - delta_s, delta_s)
    rv = []
    for s in starts:
        i0 = int(np.searchsorted(ts, s))
        i1 = int(np.searchsorted(ts, s + delta_s))
        if i1 - i0 < 2:
            continue
        seg = mid[i0:i1 + 1]
        if len(seg) < 2:
            continue
        rv.append(float(np.sqrt(np.sum(np.diff(seg) ** 2))))
    rv = np.array(rv)
    rv = rv[rv > 0]
    if len(rv) < 20:
        return None
    lrv = np.log(rv)
    # variograma: m(k) = E[(lrv[t+k]-lrv[t])^2]
    m = []
    ds = []
    for k in DELTAS10 if delta_s == 10 else DELTAS30:
        if k >= len(lrv) // 2:
            break
        v = np.mean((lrv[k:] - lrv[:-k]) ** 2)
        m.append(v); ds.append(k)
    ds = np.array(ds, float); m = np.array(m)
    ok = m > 0
    if ok.sum() < 2:
        return None
    slope = float(np.polyfit(np.log(ds[ok] * delta_s), np.log(m[ok]), 1)[0])
    return {"H": slope / 2.0, "n_rv": int(len(lrv)),
            "deltas_s": [float(x * delta_s) for x in ds[ok]],
            "m": [float(x) for x in m[ok]]}


def h_price(ts, mid, delta_s=10.0):
    """H do preco pelo variograma log-log de |dmid| em janelas disjuntas."""
    t0 = ts[0]; t_end = ts[-1]
    starts = np.arange(t0, t_end - delta_s, delta_s)
    px = []
    for s in starts:
        i0 = int(np.searchsorted(ts, s))
        if i0 < len(mid):
            px.append(float(mid[i0]))
    px = np.array(px)
    if len(px) < 20:
        return None
    m = []; ds = []
    for k in (1, 2, 5, 10, 20, 50):
        if k >= len(px) // 2:
            break
        v = np.mean((px[k:] - px[:-k]) ** 2)
        m.append(v); ds.append(k)
    ds = np.array(ds, float); m = np.array(m)
    ok = m > 0
    if ok.sum() < 2:
        return None
    slope = float(np.polyfit(np.log(ds[ok] * delta_s), np.log(m[ok]), 1)[0])
    return {"H": slope / 2.0, "n": int(len(px))}


def main(argv=None):
    res = {}
    for dia in DIAS:
        ts, mid = carrega(dia)
        sg = signature(ts, mid)
        h10 = h_logrv(ts, mid, 10.0)
        h30 = h_logrv(ts, mid, 30.0)
        hp = h_price(ts, mid, 10.0)
        res[dia] = {"sig": sg, "H_logrv10": h10, "H_logrv30": h30,
                    "H_price": hp}
        print(f"\n=== {dia} ===")
        print("  Signature: " + " ".join(
            f"{t}:{sg[str(t)]:.2f}" for t in TAUS if str(t) in sg))
        for k, v in (("H_logrv10", h10), ("H_logrv30", h30), ("H_price", hp)):
            if v:
                print(f"  {k}: H={v['H']:.3f} n={v.get('n_rv', v.get('n'))}")
            else:
                print(f"  {k}: n/d")
    with open(os.path.join(RAIZ, "research",
                           "checa_fase3_signature_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/checa_fase3_signature_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
