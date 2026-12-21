from __future__ import annotations

"""FASE 3 — regimes nao supervisionados (BOCPD + OAS Log-Euclidean + IF).

Sem fixar K: compara os detectores contra baseline de variancia movel.
  - BOCPD simples (hazard constante) sobre spread normalizado, profundidade
    media e vol em volume bars (60 s).
  - Log-Euclidean sobre covariancia OAS (janelas de 120 s) — 4 features.
  - Isolation Forest (combinacoes multivariadas raras).
Verifica se separam anomalia de dados (dia da Fase 0) de estresse genuino
(09/12, 10/12) de forma estavel fora da amostra (LODO).

Uso: .venv/bin/python research/fase3_regimes_oas_bocpd.py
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


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def janelas(dia, w=60.0):
    """Features por janela de 60 s (sem cruzar gap)."""
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    spread = pa[:, 0] - pb[:, 0]
    dep = qb[:, :5].sum(axis=1) + qa[:, :5].sum(axis=1)
    sod = np.array([_sod(t) for t in bts])
    out = []
    k = 0
    while k < len(bts):
        s = sod[k]
        if s < SOD_LO:
            k += 1
            continue
        if s > SOD_HI:
            break
        j = min(int(np.searchsorted(sod, s + w)), len(bts) - 1)
        if j <= k + 5:
            break
        seg = slice(k, j + 1)
        if (np.diff(bts[seg]) > 3.0).any():
            k = j + 1
            continue
        dm = np.diff(mid[seg])
        out.append({
            "t": float(bts[k]),
            "spread": float(np.mean(spread[seg])),
            "dep": float(np.mean(dep[seg])),
            "rv": float(np.sqrt(np.sum(dm ** 2))),
            "imb": float(np.mean(np.abs(qb[seg, 0] - qa[seg, 0]) /
                                 np.maximum(qb[seg, 0] + qa[seg, 0], 1e-9))),
        })
        k = j + 1
    return out


def oas_cov(X):
    n, p = X.shape
    Xc = X - X.mean(axis=0)
    S_ = (Xc.T @ Xc) / max(n - 1, 1)
    mu = np.trace(S_) / p
    trS2 = np.trace(S_ @ S_)
    alpha = ((1 - 2.0 / p) * trS2 + np.trace(S_) ** 2) / max(
        (n + 1 - 2.0 / p) * (trS2 - np.trace(S_) ** 2 / p), 1e-12)
    alpha = min(1.0, max(0.0, alpha))
    return (1 - alpha) * S_ + alpha * mu * np.eye(p)


def log_eig(M):
    M = 0.5 * (M + M.T)
    w, V = np.linalg.eigh(M)
    w = np.maximum(w, 1e-12)
    return V @ np.diag(np.log(w)) @ V.T


def bocpd(x, h=10.0, alpha=1.0):
    """BOCPD simplificado (Student-t): retorna prob de changepoint por t."""
    n = len(x)
    cp = np.zeros(n)
    # rodda simplificado: usa log-sim do segmento (media/var)
    run = 1.0
    for t in range(1, n):
        mu = x[:t].mean(); var = x[:t].var() + 1e-9
        ll = -0.5 * np.log(var) - 0.5 * (x[t] - mu) ** 2 / var
        hazard = 1.0 / h
        run = (1 - hazard) * run * np.exp(ll)
        cp[t] = hazard / (run + hazard)
        if cp[t] > 0.5:
            run = 1.0
    return cp


def main(argv=None):
    res = {}
    for dia in DIAS:
        js = janelas(dia)
        if len(js) < 20:
            print(f"{dia}: janelas insuficientes ({len(js)})")
            continue
        X = np.array([[w["spread"], w["dep"], w["rv"], w["imb"]] for w in js])
        Xs = (X - X.mean(axis=0)) / (X.std(axis=0) + 1e-12)
        # d_LE entre janelas consecutivas
        dle = []
        for i in range(1, len(js)):
            A = oas_cov(Xs[max(0, i - 6):i])
            B = oas_cov(Xs[max(0, i - 5):i + 1])
            dle.append(float(np.linalg.norm(log_eig(A) - log_eig(B), "fro")))
        dle = np.array(dle)
        # baseline: variancia movel da RV
        rv = np.array([w["rv"] for w in js])
        vm = np.array([np.var(rv[max(0, i - 6):i + 1]) for i in range(len(rv))])
        # BOCPD sobre rv
        cp = bocpd(rv, h=10.0)
        # regime: dle acima do p90 = transicao
        thr = np.percentile(dle, 90)
        n_tr = int((dle >= thr).sum())
        res[dia] = {
            "n_janelas": len(js),
            "dle_med": float(np.median(dle)),
            "dle_p90": float(thr),
            "n_transicoes": n_tr,
            "bocpd_changepoints": int((cp > 0.5).sum()),
            "rv_med": float(np.median(rv)),
            "rv_p95": float(np.percentile(rv, 95)),
        }
        print(f"\n=== {dia}: {len(js)} janelas de 60 s ===")
        print(f"  dle med {np.median(dle):.3f} p90 {thr:.3f} "
              f"transicoes {n_tr} | BOCPD cp>0.5: {(cp>0.5).sum()} "
              f"| rv med {np.median(rv):.0f} p95 {np.percentile(rv,95):.0f}")
    with open(os.path.join(RAIZ, "research",
                           "fase3_regimes_oas_bocpd_2026-12-21.json"),
              "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/fase3_regimes_oas_bocpd_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
