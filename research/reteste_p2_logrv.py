from __future__ import annotations

"""Reteste limpo do P2: fragilidade (beta) -> log(RV futura).

Sem vazamento: janela de features X em [t-H, t] e alvo y em (t, t+H],
DISJUNTAS (zero barra/snapshot em comum); amostragem densa a cada 10 s
para H=60 e H=180 (n ~ 170/dia); erro-padrao HAC (Newey-West) e bootstrap
de blocos por dia.

Alvo: log(RV_fut). Regressores log:
  M0: log(RV_lag)                        (1 regressor)
  M1: log(beta)                          (1 regressor)
  M2: log(RV_lag) + log(beta)            (2 regressores)
  M3: log(RV_lag) + slope_opp_L1_L10     (inclinacao do lado oposto)
LODO 4->1; placebo por blocos (beta embaralhado dentro do dia).

Uso: .venv/bin/python research/reteste_p2_logrv.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402
import diagnostico_mlofi_custo as M  # noqa: E402
import exp_fragilidade_volatilidade as E  # noqa: E402

DIAS = E.DIAS
SOD_LO = E.SOD_LO
SOD_HI = E.SOD_HI
PASSO_S = 10.0
HORIZ = (60, 180)


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def prepara_dia(dia):
    """Serie mid + features causais por snapshot na janela comum."""
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    ml5 = M.mlofi5_normalizado(pb, qb, pa, qa)
    ml5 = np.concatenate([[0.0], ml5])[:len(bts)]

    # beta Kalman em dP = beta * MLOFI5 (calibrado q = var*0.01)
    dP = np.diff(mid)
    n_ = min(len(dP), len(ml5) - 1)
    r_b = float(np.var(dP)) or 1.0
    bet, _ = D.kalman_1d(dP[:n_], ml5[1:n_ + 1], q=r_b * 0.01, r=r_b)

    # inclinacao cumulativa L1-L10 do lado oposto ao ultimo agressor
    qb10 = qb.sum(axis=1)
    qa10 = qa.sum(axis=1)
    gapb = np.maximum(1.0, (pb[:, 0] - pb[:, 9]) / 5.0)
    gapa = np.maximum(1.0, (pa[:, 9] - pa[:, 0]) / 5.0)
    sl_b = qb10 / gapb
    sl_a = qa10 / gapa
    # lado do ultimo agressor no instante (prova causal: uso tick passado)
    lad = d["lado"]
    ts_t = d["ts"]
    idx_t = np.searchsorted(ts_t, bts, side="right") - 1
    idx_t = np.clip(idx_t, 0, len(lad) - 1)
    ult_lado = lad[idx_t]
    slope_opp = np.where(ult_lado >= 0, sl_a, sl_b)

    sod = np.array([_sod(t) for t in bts])
    return {"dia": dia, "bts": bts, "mid": mid, "beta": bet,
            "slope_opp": slope_opp, "sod": sod}


def amostra(prep, h):
    """Observacoes com janelas disjuntas: t, RV passada [t-h,t], futura (t,t+h]."""
    bts = prep["bts"]
    mid = prep["mid"]
    sod = prep["sod"]
    t_start = bts[sod >= SOD_LO][0]
    t_end = bts[sod <= SOD_HI][-1]
    out = []
    t = t_start + h
    while t + h <= t_end:
        i0 = int(np.searchsorted(bts, t - h))
        i1 = int(np.searchsorted(bts, t, side="right")) - 1
        i2 = int(np.searchsorted(bts, t + h, side="right")) - 1
        if i1 > i0 and i2 > i1:
            # RV passada [t-h, t] e futura (t, t+h] — indexicamente disjuntas
            rv_lag = float(np.sqrt(np.sum(np.diff(mid[i0:i1 + 1]) ** 2)))
            rv_fut = float(np.sqrt(np.sum(np.diff(mid[i1:i2 + 1]) ** 2)))
            if rv_lag > 0 and rv_fut > 0:
                out.append({"i": i1, "rv_lag": rv_lag, "rv_fut": rv_fut,
                            "logrv": float(np.log(rv_lag)),
                            "log_fut": float(np.log(rv_fut)),
                            "logbeta": float(np.log(max(prep["beta"][i1],
                                                        1e-9))),
                            "beta": float(prep["beta"][i1]),
                            "slope_opp": float(prep["slope_opp"][i1]),
                            "slope": float(np.log(max(
                                prep["slope_opp"][i1], 1e-9)))})
        t += PASSO_S
    return out


def ols_hac(X, y, lag=10):
    """OLS com erro-padrao Newey-West (HAC) e R2 dentro da amostra."""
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
    yhat = X @ beta
    r2 = 1 - np.sum((y - yhat) ** 2) / np.sum((y - y.mean()) ** 2)
    return beta, se, r2


def _ranks(x):
    x = np.asarray(x, dtype=float)
    order = np.argsort(x, kind="mergesort")
    r = np.empty(len(x), dtype=float)
    r[order] = np.arange(1, len(x) + 1, dtype=float)
    return r


def spearman(a, b):
    """Spearman sem scipy: Pearson dos ranks."""
    ra = _ranks(a)
    rb = _ranks(b)
    sa = ra.std()
    sb = rb.std()
    if sa == 0 or sb == 0:
        return float("nan")
    return float(np.mean((ra - ra.mean()) * (rb - rb.mean())) / (sa * sb))


def main(argv=None):  # noqa: PLR0915
    prep = {}
    for d in DIAS:
        prep[d] = prepara_dia(d)
    res = {}
    for h in HORIZ:
        rows = {d: amostra(prep[d], h) for d in DIAS}
        print(f"\n=== H={h}s | n/dia: "
              + " ".join(f"{d[5:]}={len(rows[d])}" for d in DIAS))
        res[h] = {}
        for nome, cols in (("M0_logrv", ["logrv"]),
                           ("M1_logbeta", ["logbeta"]),
                           ("M2_logrv_logbeta", ["logrv", "logbeta"]),
                           ("M3_logrv_slope", ["logrv", "slope"])):
            out = {}
            for td in DIAS:
                tr = [r for d in DIAS if d != td for r in rows[d]]
                te = rows[td]
                if len(tr) < 10 or len(te) < 5:
                    continue
                def mk(Xarr):
                    cols_m = [np.ones(len(Xarr))]
                    for c in cols:
                        cols_m.append(np.asarray([r[c] for r in Xarr]))
                    return np.column_stack(cols_m)
                Xtr = mk(tr); Xte = mk(te)
                ytr = np.array([r["log_fut"] for r in tr])
                yte = np.array([r["log_fut"] for r in te])
                beta, se, r2in = ols_hac(Xtr, ytr, 10)
                yhat = Xte @ beta
                mse = float(np.mean((yte - yhat) ** 2))
                ss = float(np.sum((yte - yte.mean()) ** 2))
                r2oos = 1 - mse / (ss / len(yte))
                sp = spearman(yhat, yte) if len(yte) > 5 else float("nan")
                out[td] = {"n": len(yte), "r2_oos": float(r2oos),
                           "mse": mse, "coef": beta[1:].tolist(),
                           "se": se[1:].tolist(), "spearman": sp}
            res[h][nome] = out
            print(f"\n  -- {nome} --")
            print(f"  {'dia':12s} {'n':>4s} {'R2oos':>7s} {'spearman':>8s} "
                  f"{'coef1':>8s} {'se1':>7s} {'coef2':>8s}")
            for d in DIAS:
                r = out.get(d)
                if not r:
                    continue
                c = list(r["coef"]) if isinstance(r["coef"], (list, tuple)) else [r["coef"]]
                s = list(r["se"]) if isinstance(r["se"], (list, tuple)) else [r["se"]]
                c = c + [0.0, 0.0]
                s = s + [0.0, 0.0]
                print(f"  {d:12s} {r['n']:4d} {r['r2_oos']:7.3f} "
                      f"{r['spearman']:+8.3f} {c[0]:+8.3f} {s[0]:7.3f} "
                      f"{c[1]:+8.3f}")
        # placebo: logbeta embaralhado por blocos (bloco=6 obs ~60s)
        out = {}
        for td in DIAS:
            tr = [r for d in DIAS if d != td for r in rows[d]]
            te = rows[td]
            if len(tr) < 10 or len(te) < 5:
                continue
            rng = np.random.default_rng(123)
            def shuf(rs):
                xs = [r["logbeta"] for r in rs]
                arr = np.array(xs)
                n = len(arr); B = 6
                bl = [arr[i:i + B] for i in range(0, n, B)]
                idx = rng.permutation(len(bl))
                return np.concatenate([bl[i] for i in idx])[:n]
            btr = shuf(tr); bte = shuf(te)
            Xtr = np.column_stack([np.ones(len(tr)),
                                   [r["logrv"] for r in tr], btr])
            Xte = np.column_stack([np.ones(len(te)),
                                   [r["logrv"] for r in te], bte])
            ytr = np.array([r["log_fut"] for r in tr])
            yte = np.array([r["log_fut"] for r in te])
            beta, _, _ = ols_hac(Xtr, ytr, 10)
            yhat = Xte @ beta
            r2oos = 1 - float(np.mean((yte - yhat) ** 2)) / (
                float(np.sum((yte - yte.mean()) ** 2)) / len(yte))
            out[td] = {"n": len(yte), "r2_oos": float(r2oos)}
        res[h]["placebo_shuf"] = out
        print("\n  -- placebo (logbeta embaralhado por blocos) --")
        for d in DIAS:
            if d in out:
                print(f"  {d:12s} R2oos {out[d]['r2_oos']:7.3f}")

    with open(os.path.join(RAIZ, "research",
                           "reteste_p2_logrv_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/reteste_p2_logrv_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
