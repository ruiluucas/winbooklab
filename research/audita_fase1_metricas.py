from __future__ import annotations

"""Auditoria da Fase 1: parametros (kalman/hawkes) fitados no dia inteiro?
coef do beta em -800..-1000? R2/QLIKE/unidade do alvo?

Uso: .venv/bin/python research/audita_fase1_metricas.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import fase1_fragilidade_rv as F1  # noqa: E402

DIAS = F1.DIAS


def qlike(y, yhat):
    y = np.maximum(y, 1e-12)
    yhat = np.maximum(yhat, 1e-12)
    return float(np.mean(y / yhat - np.log(y / yhat) - 1.0))


def lodo_full(por_dia, feat, h):
    hb = max(1, int(round(h / F1.JANELA_BARRA)))
    out = {}
    for td in DIAS:
        tr = []; te = []
        for d in DIAS:
            bs = por_dia.get(d)
            if not bs:
                continue
            for i in range(3, len(bs) - hb):
                row = [1.0, bs[i - 1]["rv"], bs[i - 2]["rv"], bs[i - 3]["rv"],
                       bs[i][feat]]
                y = bs[i + hb]["rv"]
                (te if d == td else tr).append((row, y))
        if len(tr) < 30 or len(te) < 10:
            out[td] = None; continue
        Xtr = np.array([r[0] for r in tr]); ytr = np.array([r[1] for r in tr])
        Xte = np.array([r[0] for r in te]); yte = np.array([r[1] for r in te])
        Xb = Xtr[:, :4]; Xtb = Xte[:, :4]
        bb, *_ = np.linalg.lstsq(Xb, ytr, rcond=None)
        bf, *_ = np.linalg.lstsq(Xtr, ytr, rcond=None)
        pb = Xtb @ bb; pf = Xte @ bf
        ss = float(np.sum((yte - yte.mean()) ** 2))
        r2_b = 1 - float(np.sum((yte - pb) ** 2)) / ss if ss > 0 else None
        r2_f = 1 - float(np.sum((yte - pf) ** 2)) / ss if ss > 0 else None
        out[td] = {"n": len(yte), "r2_b": r2_b, "r2_f": r2_f,
                   "qlike_b": qlike(yte, pb), "qlike_f": qlike(yte, pf),
                   "coef": float(bf[-1])}
    return out


def main(argv=None):
    por_dia = {}
    for d in DIAS:
        bs = F1.barras_fixas(d)
        por_dia[d] = bs
        rvs = np.array([b["rv"] for b in bs])
        betas = np.array([b["beta"] for b in bs])
        hk = np.array([b["hawkes"] for b in bs])
        print(f"{d}: n_bar={len(bs)} rv p50={np.percentile(rvs,50):.1f} "
              f"beta p10/p50/p90 = {np.percentile(betas,10):.1f}/"
              f"{np.percentile(betas,50):.1f}/{np.percentile(betas,90):.1f} "
              f"hawkes {np.percentile(hk,10):.2f}/{np.percentile(hk,50):.2f}/"
              f"{np.percentile(hk,90):.2f}")
    for feat in ("beta", "hawkes", "slope_same"):
        print(f"\n=== {feat} (h=60s) ===")
        print(f"  {'dia':12s} {'n':>4s} {'R2_base':>8s} {'R2_feat':>8s} "
              f"{'QLIKE_b':>9s} {'QLIKE_f':>9s} {'coef':>10s}")
        out = lodo_full(por_dia, feat, 60)
        for d in DIAS:
            r = out.get(d)
            if not r:
                continue
            print(f"  {d:12s} {r['n']:4d} {r['r2_b']:8.3f} {r['r2_f']:8.3f} "
                  f"{r['qlike_b']:9.4f} {r['qlike_f']:9.4f} {r['coef']:10.3f}")
    with open(os.path.join(RAIZ, "research",
                           "audita_fase1_metricas_2026-12-21.json"), "w") as fh:
        json.dump({k: lodo_full(por_dia, k, 60)
                   for k in ("beta", "hawkes", "slope_same")},
                  fh, default=float, indent=1)
    print("\n-> research/audita_fase1_metricas_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
