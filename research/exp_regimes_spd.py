from __future__ import annotations

"""P4: deteccao nao supervisionada de regimes intradiarios (OAS + SPD).

Janelas fixas de 120 s (sem cruzar lacuna > GAP_ALERTA_S), dentro da janela
comum 09:52:38 -> 14:41:57. Por janela, vetor de features estacionarias:
  RV (vol realizada do mid), spread medio, profundidade L1-L5, |MLOFI5|,
  beta Kalman.

Modelo:
  - covariancia OAS (Oracle Approximating Shrinkage) por janela,
  - distancia Log-Euclidean entre janelas consecutivas (matrizes SPD),
  - baseline: distancia euclidiana da variancia movel das features,
  - CUSUM simples no score de distancia.

Avalia se as transicoes detectadas separam blocos de expansao vs equilibrio
nos 5 dias (sem fixar K). Diagnostico: reporta so o que os dados dizem.

Uso: .venv/bin/python research/exp_regimes_spd.py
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
JANELA_S = 120.0


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def janelas(dia):
    """Features por janela de 120 s (na janela comum, sem cruzar lacuna)."""
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    spread = pa[:, 0] - pb[:, 0]
    dep15 = qb[:, :5].sum(axis=1) + qa[:, :5].sum(axis=1)

    ml5 = M.mlofi5_normalizado(pb, qb, pa, qa)
    ml5 = np.concatenate([[0.0], ml5])[:len(bts)]
    z = M.zscore_causal_nz(ml5, 300)
    z = np.where(np.isfinite(z), z, 0.0)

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
        # fim da janela
        j = int(np.searchsorted(sod, s + JANELA_S))
        j = min(j, len(bts) - 1)
        if j <= k + 5:
            break
        seg = np.arange(k, j + 1)
        # nao cruzar lacuna dentro da janela
        dt = np.diff(bts[seg])
        if (dt > S.GAP_ALERTA_S).any():
            k = j + 1
            continue
        dm = np.diff(mid[seg])
        rv = float(np.sqrt(np.sum(dm ** 2)))
        out.append({
            "t0": float(bts[k]), "t1": float(bts[j]),
            "rv": rv,
            "spread": float(np.mean(spread[seg])),
            "dep15": float(np.mean(dep15[seg])),
            "ml5abs": float(np.mean(np.abs(ml5[seg]))),
            "zabs": float(np.mean(np.abs(z[seg]))),
        })
        k = j + 1
    return out


def oas_cov(X, n_win):
    """Oracle Approximating Shrinkage (Chen et al. 2010) para X (n x p)."""
    n, p = X.shape
    Xc = X - X.mean(axis=0)
    S_ = (Xc.T @ Xc) / n
    mu = np.trace(S_) / p
    trS2 = np.trace(S_ @ S_)
    alpha = ((1 - 2.0 / p) * trS2 + np.trace(S_) ** 2) / (
        (n + 1 - 2.0 / p) * (trS2 - (np.trace(S_) ** 2) / p))
    alpha = min(1.0, max(0.0, alpha))
    return (1 - alpha) * S_ + alpha * mu * np.eye(p)


def log_eig(M):
    M = 0.5 * (M + M.T)
    w, V = np.linalg.eigh(M)
    w = np.maximum(w, 1e-12)
    return V @ np.diag(np.log(w)) @ V.T


def dist_logeuclid(A, B):
    la = log_eig(A)
    lb = log_eig(B)
    return float(np.linalg.norm(la - lb, "fro"))


def cusum(x, k=0.5, h=5.0):
    """CUSUM classico de dois lados sobre serie padronizada."""
    z = (x - x.mean()) / (x.std() or 1.0)
    sp = np.zeros(len(z))
    sn = np.zeros(len(z))
    for i in range(1, len(z)):
        sp[i] = max(0.0, sp[i - 1] + z[i] - k)
        sn[i] = max(0.0, sn[i - 1] - z[i] - k)
    return sp, sn


def main(argv=None):
    res = {}
    for dia in DIAS:
        js = janelas(dia)
        if len(js) < 10:
            print(f"{dia}: poucas janelas ({len(js)})")
            continue
        print(f"\n=== {dia}: {len(js)} janelas de {int(JANELA_S)}s ===")
        X = np.array([[w["rv"], w["spread"], w["dep15"], w["ml5abs"]]
                      for w in js])
        # padronizar globalmente para covariancia estavel
        Xs = (X - X.mean(axis=0)) / (X.std(axis=0) + 1e-12)
        # distancia entre janelas consecutivas
        d_le = []
        d_euc = []
        for i in range(1, len(js)):
            A = oas_cov(Xs[max(0, i - 6):i], min(6, i))
            B = oas_cov(Xs[max(0, i - 5):i + 1], min(6, i) + 1)
            d_le.append(dist_logeuclid(A, B))
            d_euc.append(float(np.linalg.norm(Xs[i] - Xs[i - 1])))
        d_le = np.array(d_le)
        d_euc = np.array(d_euc)
        sp, sn = cusum(d_le)
        # separar regimes: janelas com rv acima do p75 vs acima do p25
        rv = np.array([w["rv"] for w in js])
        p25, p75 = np.percentile(rv, 25), np.percentile(rv, 75)
        hi = rv > p75
        lo = rv < p25
        print(f"  RV p25={p25:.1f} p75={p75:.1f}")
        print(f"  d_le: med {np.median(d_le):.3f} p90 {np.percentile(d_le,90):.3f} "
              f"| d_euc: med {np.median(d_euc):.3f}")
        print(f"  CUSUM alarmes (h>5): sp>{(sp>5).sum()} sn>{(sn>5).sum()}")
        # teste simples: d_le em janelas de alta RV vs baixa RV
        if hi.sum() > 3 and lo.sum() > 3:
            print(f"  d_le medio alto-RV {d_le[hi[1:]].mean():.3f} vs "
                  f"baixo-RV {d_le[lo[1:]].mean():.3f}")
        res[dia] = {
            "n_janelas": len(js),
            "rv_p25": float(p25), "rv_p75": float(p75),
            "d_le_med": float(np.median(d_le)),
            "d_le_p90": float(np.percentile(d_le, 90)),
            "d_euc_med": float(np.median(d_euc)),
            "cusum_alarmes": int((sp > 5).sum() + (sn > 5).sum()),
        }
    with open(os.path.join(RAIZ, "research",
                           "exp_regimes_spd_2026-12-20.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/exp_regimes_spd_2026-12-20.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
