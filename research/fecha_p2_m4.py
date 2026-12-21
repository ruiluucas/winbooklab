from __future__ import annotations

"""Fechamento do P2: M4 (logRV + logbeta + slope_opp) e padronizacao.

No mesmo esquema disjunto denso de reteste_p2_logrv.py (10 s, H=60 e 180 s,
HAC, LODO 4->1):
  - M0 logRV
  - M2 logRV + logbeta
  - M3 logRV + slope_opp
  - M4 logRV + logbeta + slope_opp
em duas versoes:
  (a) BRUTO (como em reteste_p2_logrv)
  (b) PADRONIZADO dentro do dia (z-score causal: media/desvio das
      observacoes anteriores do mesmo dia, ou global do dia de treino
      — aqui: padronizacao por dia de TREINO, aplicada ao dia de teste).

Tambem: quartis de slope_opp e de beta modulam o impacto R(500) do
propagador (liga P2 a fisica de execucao).

Uso: .venv/bin/python research/fecha_p2_m4.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import reteste_p2_logrv as R  # noqa: E402

DIAS = R.DIAS
HORIZ = (60, 180)


def ols_hac_multi(X, y, lag=10):
    """OLS + HAC (Newey-West) e R2 dentro da amostra."""
    XtX = X.T @ X
    beta = np.linalg.solve(XtX, X.T @ y)
    e = y - X @ beta
    n, k = X.shape
    Xe = X * e[:, None]
    S_ = Xe.T @ Xe
    for l in range(1, lag + 1):
        w = 1.0 - l / (lag + 1.0)
        G = Xe[l:].T @ Xe[:-l]
        S_ += w * (G + G.T)
    cov = np.linalg.inv(XtX) @ S_ @ np.linalg.inv(XtX)
    se = np.sqrt(np.diag(cov))
    return beta, se


def prep_rows(d, h):
    """Observacoes disjuntas com z-score (por dia) das features log."""
    rows = R.amostra(R.prepara_dia(d), h)
    if not rows:
        return []
    lb = np.array([r["logbeta"] for r in rows])
    sl = np.array([r["slope"] for r in rows])
    lr = np.array([r["logrv"] for r in rows])
    def z(a):
        m, s = a.mean(), a.std() or 1.0
        return (a - m) / s
    for i, r in enumerate(rows):
        r["z_logrv"] = float(z(lr)[i])
        r["z_logbeta"] = float(z(lb)[i])
        r["z_slope"] = float(z(sl)[i])
    return rows


def lodo(rows_by_dia, cols, td):
    tr = [r for d in DIAS if d != td for r in rows_by_dia[d]]
    te = rows_by_dia[td]
    if len(tr) < 10 or len(te) < 5:
        return None
    Xtr = np.column_stack([np.ones(len(tr))] + [np.array([r[c] for r in tr]) for c in cols])
    Xte = np.column_stack([np.ones(len(te))] + [np.array([r[c] for r in te]) for c in cols])
    ytr = np.array([r["log_fut"] for r in tr])
    yte = np.array([r["log_fut"] for r in te])
    beta, se = ols_hac_multi(Xtr, ytr, 10)
    yhat = Xte @ beta
    mse = float(np.mean((yte - yhat) ** 2))
    ss = float(np.sum((yte - yte.mean()) ** 2)) / len(yte)
    return {"n": len(yte), "r2_oos": float(1 - mse / ss),
            "coef": [float(x) for x in beta[1:]],
            "se": [float(x) for x in se[1:]]}


def main(argv=None):
    res = {}
    for h in HORIZ:
        base = {d: prep_rows(d, h) for d in DIAS}
        print(f"\n=== H={h}s n/dia: " +
              " ".join(f"{d[5:]}={len(base[d])}" for d in DIAS))
        res[h] = {}
        for nome, cols in (("M0_bruto", ["logrv"]),
                           ("M2_bruto", ["logrv", "logbeta"]),
                           ("M3_bruto", ["logrv", "slope"]),
                           ("M4_bruto", ["logrv", "logbeta", "slope"]),
                           ("M0_z", ["z_logrv"]),
                           ("M2_z", ["z_logrv", "z_logbeta"]),
                           ("M3_z", ["z_logrv", "z_slope"]),
                           ("M4_z", ["z_logrv", "z_logbeta", "z_slope"])):
            out = {}
            for td in DIAS:
                r = lodo(base, cols, td)
                if r:
                    out[td] = r
            res[h][nome] = out
            print(f"\n  -- {nome} --")
            print(f"  {'dia':12s} {'n':>4s} {'R2oos':>7s} "
                  + " ".join(f"{'c'+str(i+1):>8s}" for i in range(len(cols)))
                  + " ".join(f"{'t'+str(i+1):>6s}" for i in range(len(cols))))
            for d in DIAS:
                r = out.get(d)
                if not r:
                    continue
                ts_ = [c / s if s > 0 else float("nan")
                       for c, s in zip(r["coef"], r["se"])]
                print(f"  {d:12s} {r['n']:4d} {r['r2_oos']:7.3f} "
                      + " ".join(f"{x:+8.3f}" for x in r["coef"])
                      + " ".join(f"{x:+6.2f}" for x in ts_))

    # quartis de beta/slope -> impacto R(500) do propagador
    print("\n=== beta/slope quartis -> |R(500)| (pts) por dia ===")
    qres = {}
    for d in DIAS:
        rows = R.amostra(R.prepara_dia(d), 60)
        if not rows:
            continue
        b = np.array([r["beta"] for r in rows])
        sl = np.array([r["slope_opp"] for r in rows])
        mid = R.prepara_dia(d)["mid"]
        bts = R.prepara_dia(d)["bts"]
        # R(500 ticks) a partir do instante da observacao
        r500 = []
        for r in rows:
            i = r["i"]
            j = min(i + 500, len(mid) - 1)
            r500.append(float(mid[j] - mid[i]))
        r500 = np.array(r500)
        qb = np.percentile(b, [25, 75])
        qs = np.percentile(sl, [25, 75])
        def q_mean(mask):
            return float(np.mean(np.abs(r500[mask]))) if mask.sum() else float("nan")
        qres[d] = {
            "beta_lo": q_mean(b <= qb[0]), "beta_hi": q_mean(b >= qb[1]),
            "slope_lo": q_mean(sl <= qs[0]), "slope_hi": q_mean(sl >= qs[1]),
        }
        print(f"  {d} beta_lo {qres[d]['beta_lo']:.2f} beta_hi "
              f"{qres[d]['beta_hi']:.2f} | slope_lo {qres[d]['slope_lo']:.2f} "
              f"slope_hi {qres[d]['slope_hi']:.2f}")
    res["quartis_R500"] = qres

    with open(os.path.join(RAIZ, "research",
                           "fecha_p2_m4_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/fecha_p2_m4_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
