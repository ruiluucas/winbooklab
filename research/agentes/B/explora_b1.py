from __future__ import annotations

"""Agente B — fluxo e propagador: estimacao de gamma (autocorrelacao do fluxo)
e beta (impacto) por dia em lags de 1..300 s, beta_c=(1-gamma)/2, desvio.

RODA SO PARA DIAGNOSTICO (nao grava ledger). Gera research/agentes/B/b1_diag.json.
"""

import json
import math
import os
import sys

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(_RAIZ, "research"))
sys.path.insert(0, os.path.join(_RAIZ, "research", "agentes", "B"))

import cache_loader as C  # noqa: E402
import common as B  # noqa: E402

LAGS_S = np.unique(np.round(np.geomspace(1, 300, 40)).astype(int))  # lags em segundos
DT = 0.1


def _snap_lags(lags_s):
    return np.unique(np.maximum(1, np.round(np.asarray(lags_s) * 10).astype(int)))


def estima(d):
    """gamma, beta, beta_c, desvio por dia em lags 1..300 s."""
    f, dmid, mid = B.fluxo_snapshot(d)
    n = d.n
    ls = _snap_lags(LAGS_S)
    ls = ls[ls < n // 4]
    x = f - f.mean()
    vf = float((x * x).sum())
    # C(l) em lags de tempo: corr(f_t, f_{t+l})
    C_l = np.array([float((x[l:] * x[:-l]).sum() / vf) if vf > 0 else np.nan for l in ls])
    tg = ls * DT  # tempo do lag em s (aprox, dt~0.1s)
    # G(l): resposta de preco a fluxo acumulado. Usa soma de f em janela de l s:
    #   corr( R_t(l), F_t(l) ) onde R_t(l)=mid[t+l]-mid[t], F_t(l)=sum f[t..t+l]
    # equivalente ao estimador de impacto (cov/var) em cada l.
    F_sum = np.concatenate([[0.0], np.cumsum(x)])
    midc = mid - mid[0]
    G_l = np.empty(len(ls))
    for i, l in enumerate(ls):
        if l >= n:
            G_l[i] = np.nan
            continue
        ts = np.arange(0, n - l)
        r = midc[ts + l] - midc[ts]
        fl = F_sum[ts + l] - F_sum[ts]
        varfl = float(np.mean(fl * fl))
        G_l[i] = float(np.mean(r * fl) / varfl) if varfl > 0 else np.nan
    return {"lags_s": tg.tolist(), "C": C_l.tolist(), "G": G_l.tolist(),
            "n": int(n), "vf": vf}


def ajusta(tg, y, ymin=0.0):
    """log-log fit de y ~ l^(-x) com y > ymin."""
    ok = np.isfinite(y) & (y > ymin)
    if ok.sum() < 5:
        return {"g": float("nan"), "r2": float("nan"), "n": int(ok.sum())}
    lx = np.log(tg[ok])
    ly = np.log(y[ok])
    A = np.column_stack([np.ones(len(lx)), lx])
    coef, *_ = np.linalg.lstsq(A, ly, rcond=None)
    pred = A @ coef
    ss_res = float(((ly - pred) ** 2).sum())
    ss_tot = float(((ly - ly.mean()) ** 2).sum())
    return {"g": float(-coef[1]), "r2": 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan"),
            "n": int(ok.sum())}


def main():
    out = {}
    for dia in C.DIAS:
        d = C.carrega(dia)
        e = estima(d)
        tg = np.array(e["lags_s"])
        C_l = np.array(e["C"])
        G_l = np.array(e["G"])
        # gamma: C>0, lags >=1
        gC = ajusta(tg, C_l)
        # beta: G>0 (pode ter ruido de sinal; exige G>0)
        gG = ajusta(tg, G_l)
        out[dia] = {"n": e["n"], "gamma": gC, "beta": gG,
                    "C1": float(C_l[0]), "G1": float(G_l[0]),
                    "C1s": float(C_l[9]), "G1s": float(G_l[9]),
                    "C_300": float(C_l[-1]), "G_300": float(G_l[-1])}
        print(f"{dia} n={e['n']:7d} gamma={gC['g']:.3f}(r2 {gC['r2']:.2f},n {gC['n']}) "
              f"beta={gG['g']:.3f}(r2 {gG['r2']:.2f},n {gG['n']}) "
              f"C1={C_l[0]:.3f} G1={G_l[0]:.4f} G1s={G_l[9]:.5f}", flush=True)
    with open(os.path.join(_RAIZ, "research", "agentes", "B", "b1_diag.json"), "w") as fh:
        json.dump(out, fh, indent=1, default=float)


if __name__ == "__main__":
    main()
