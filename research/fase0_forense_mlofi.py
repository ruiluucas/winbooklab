from __future__ import annotations

"""FASE 0 — auditoria forense do |MLOFI5| anomalo (10/12 vs 0,11 nos demais).

Objecoes a checar:
  1. dt entre snapshots (p50,p95,p99,max), gaps > 3 s, max(tick.ts)-max(book.ts)
  2. MLOFI5 bruto x denominador (soma prof L1-L5) nivel a nivel k=0..4:
     mediana, IQR, assimetria, excesso de curtose (zeros, NaN, queda abrupta)
  3. integridade L2: bid<=0, ask<=0, bid>=ask (cruzado), precos duplicados,
     Q==0, monotonicidade
  4. quantis finos de MLOFI5 com sinal (clipping/bimodalidade)
  5. calendario B3 (Super Quarta 09/12, -1,5% 10/12, venc 16/12) x simbolo

Uso: .venv/bin/python research/fase0_forense_mlofi.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import sanitizacao as S  # noqa: E402

DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")


def quantis(a, qs):
    a = np.asarray(a, dtype=float)
    a = a[np.isfinite(a)]
    if a.size == 0:
        return None
    return {f"p{int(q*100):02d}": float(np.percentile(a, q * 100)) for q in qs}


def excess_curt(a):
    a = np.asarray(a, dtype=float)
    a = a[np.isfinite(a)]
    if a.size < 4:
        return float("nan")
    m = a.mean(); s = a.std()
    if s == 0:
        return float("nan")
    return float(np.mean(((a - m) / s) ** 4) - 3.0)


def skew(a):
    a = np.asarray(a, dtype=float)
    a = a[np.isfinite(a)]
    if a.size < 3:
        return float("nan")
    m = a.mean(); s = a.std()
    if s == 0:
        return float("nan")
    return float(np.mean(((a - m) / s) ** 3))


def analisa(dia):
    d = D.le_dia(dia)
    bts = d["bts"]
    ts = d["ts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    n = len(bts)

    # 1. dt entre snapshots e gaps
    dt = np.diff(bts)
    gaps3 = int((dt > S.GAP_ALERTA_S).sum())
    max_dt = float(dt.max()) if len(dt) else float("nan")

    # 2. MLOFI5 bruto e denominador
    # MLOFI5 = sum_{k=0..4} (dq_bid[k] - dq_ask[k]) / (k+1)
    dqb = np.diff(qb[:, :5], axis=0)
    dqa = np.diff(qa[:, :5], axis=0)
    w = np.array([1.0 / (k + 1) for k in range(5)])
    numer = (dqb - dqa) @ w
    # denominador: soma prof L1-L5 (lado bid+ask) no instante
    denom = (qb[:, :5].sum(axis=1) + qa[:, :5].sum(axis=1))
    denom_ok = denom > 0
    ml = np.where(denom_ok[1:], numer / np.maximum(denom[1:], 1e-9), np.nan)

    res = {
        "n_snaps": n,
        "dt_p50": float(np.percentile(dt, 50)),
        "dt_p95": float(np.percentile(dt, 95)),
        "dt_p99": float(np.percentile(dt, 99)),
        "dt_max": max_dt,
        "gaps_gt_3s": gaps3,
        "tick_max_minus_book_max_s": float(ts.max() - bts.max()),
        "book_max_minus_tick_max_s": float(bts.max() - ts.max()),
    }

    # quantis finos do MLOFI5 com sinal
    ml_f = ml[np.isfinite(ml)]
    qs = (0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99)
    res["mlofi5"] = {
        "n": int(ml_f.size),
        "zeros_frac": float(np.mean(ml_f == 0)) if ml_f.size else None,
        "nan_frac": float(np.mean(~np.isfinite(ml))),
        "p50": quantis(ml_f, (0.5,))["p50"],
        "abs_p50": float(np.median(np.abs(ml_f))) if ml_f.size else None,
        "quantis": quantis(ml_f, qs),
        "skew": skew(ml_f),
        "excess_kurt": excess_curt(ml_f),
    }
    # denominador
    res["denom"] = {
        "p50": float(np.median(denom)),
        "iqr": float(np.percentile(denom, 75) - np.percentile(denom, 25)),
        "zero_frac": float(np.mean(denom == 0)),
    }
    # nivel a nivel: dq mediano por nivel
    lv = {}
    for k in range(5):
        v = (dqb[:, k] - dqa[:, k])
        lv[str(k)] = {
            "med": float(np.median(v)),
            "iqr": float(np.percentile(v, 75) - np.percentile(v, 25)),
            "excess_kurt": excess_curt(v),
        }
    res["por_nivel"] = lv

    # 3. integridade L2
    bid_ok = (pb[:, 0] > 0) & (pa[:, 0] > 0)
    res["l2"] = {
        "bid_le_0": float(np.mean(pb[:, 0] <= 0)),
        "ask_le_0": float(np.mean(pa[:, 0] <= 0)),
        "cruzado_bid_ge_ask": float(np.mean(pb[:, 0] >= pa[:, 0])),
        "mono_bid_ok": float(np.mean(np.all(np.diff(pb, axis=1) < 0, axis=1))),
        "mono_ask_ok": float(np.mean(np.all(np.diff(pa, axis=1) > 0, axis=1))),
        "q_zero_frac": float(np.mean((qb <= 0) | (qa <= 0))),
        "precos_dup_frac": float(np.mean(
            (np.diff(pb, axis=1) == 0).any(axis=1) |
            (np.diff(pa, axis=1) == 0).any(axis=1))),
    }
    return res


def main(argv=None):
    out = {}
    for dia in DIAS:
        r = analisa(dia)
        out[dia] = r
        print(f"\n=== {dia} ===")
        print(f"  snaps {r['n_snaps']} | dt p50 {r['dt_p50']:.3f} p95 "
              f"{r['dt_p95']:.3f} p99 {r['dt_p99']:.3f} max {r['dt_max']:.2f}s"
              f" | gaps>3s {r['gaps_gt_3s']}")
        print(f"  tick.max-book.max = {r['tick_max_minus_book_max_s']:+.2f}s "
              f"| book.max-tick.max = {r['book_max_minus_tick_max_s']:+.2f}s")
        m = r["mlofi5"]
        print(f"  MLOFI5 n={m['n']} nan_frac={m['nan_frac']:.4f} "
              f"zeros={m['zeros_frac']:.3f} |med|={m['abs_p50']:.3f} "
              f"p50={m['p50']:+.3f} skew={m['skew']:+.2f} "
              f"kurt_ex={m['excess_kurt']:+.2f}")
        print(f"  denom p50 {r['denom']['p50']:.0f} iqr "
              f"{r['denom']['iqr']:.0f} zero {r['denom']['zero_frac']:.4f}")
        print(f"  L2: bid<=0 {r['l2']['bid_le_0']:.4f} ask<=0 "
              f"{r['l2']['ask_le_0']:.4f} cruzado {r['l2']['cruzado_bid_ge_ask']:.4f}"
              f" mono_b {r['l2']['mono_bid_ok']:.3f} mono_a "
              f"{r['l2']['mono_ask_ok']:.3f} q0 {r['l2']['q_zero_frac']:.4f}")
        print(f"  quantis MLOFI5: " + " ".join(
            f"{k}={v:+.3f}" for k, v in m["quantis"].items()))
    with open(os.path.join(RAIZ, "research",
                           "fase0_forense_mlofi_2026-12-21.json"), "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("\n-> research/fase0_forense_mlofi_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
