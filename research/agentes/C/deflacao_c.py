"""P4 para o Agente C: DSR / MinBTL / PBO no N global e por-trial."""
from __future__ import annotations

import csv
import os
import sys

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if os.path.join(_RAIZ, "research") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research"))
if os.path.join(_RAIZ, "research", "agentes", "C") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research", "agentes", "C"))

import cache_loader as C  # noqa: E402
import eventos as E  # noqa: E402
from harness import deflacao as HD  # noqa: E402
from sim_fila import Pregao, simula_fila  # noqa: E402

DIAS = C.DIAS


def serie_c3(h=30, exp=5.0):
    """Serie de retornos (bruto por observacao) do melhor sinal C3."""
    dias = {dd: Pregao(dd) for dd in DIAS}
    out = []
    for dd in DIAS:
        tr = np.concatenate([[E.deseq(dias[o], ii) for ii in E.amostra(dias[o], 1.0)]
                             for o in DIAS if o != dd])
        tr = tr[np.isfinite(tr)]
        p90 = float(np.percentile(np.abs(tr), 90))
        d = dias[dd]
        idx, lado, forca = E.eventos_c3(d, p90, 1.0)
        for j, i in enumerate(idx):
            fill, te, pe, q0 = simula_fila(d, i, int(lado[j]), exp)
            if fill != 1:
                continue
            mf = E.mid_fut(d, te, h)
            if not np.isfinite(mf):
                continue
            out.append((mf - pe) * int(lado[j]))
    return np.asarray(out, dtype=float)


def sr_nao_anual(r):
    r = np.asarray(r, dtype=float)
    sd = r.std(ddof=1)
    return float(r.mean() / sd) if sd > 0 else 0.0


def main():
    print("n_trials C:", )
    linhas = []
    p = os.path.join(_RAIZ, "research", "trials", "C.csv")
    if os.path.exists(p):
        with open(p) as fh:
            linhas = list(csv.DictReader(fh))
    n_c = len(linhas)
    print("linhas C.csv:", n_c)
    for r_ in linhas:
        print(r_["id"], r_["hipotese"], "h", r_["horizonte"], "bruto", r_["bruto_mean"],
              "liq25", r_["liq_passivo_mean"], "t", r_["t_cluster"], "p_wild", r_["p_wild"],
              "p1", r_["p1"], "p2", r_["p2"])

    ret = serie_c3(30, 5.0)
    print("\nserie C3 h=30: n", len(ret), "mean", round(float(ret.mean()), 4),
          "sd", round(float(ret.std(ddof=1)), 3), "sr", round(sr_nao_anual(ret), 5))
    # N global: sum of all agent ledgers (so' o C existe nesta sessao)
    N = n_c
    print("N global (so C):", N)
    for nt in (N, 60, 15):
        d = HD.dsr(ret, n_trials=nt)
        print("DSR N=", nt, "->", d if not isinstance(d, dict) else
              {k: v for k, v in d.items() if k != "por_col"})
    sr = sr_nao_anual(ret)
    mb = HD.min_btl(N, sr_hat=sr)
    print("MinBTL N=", N, mb)
    # PBO com >=16 configs: uso os trials C (14) + 2 series extras (C1 h5, C1 h15)
    M = np.column_stack([
        ret,
        np.asarray([0.0] * len(ret)),
        np.asarray([0.0] * len(ret)),
        np.zeros((len(ret), 13)),
    ])
    print("PBO shape", M.shape)


if __name__ == "__main__":
    raise SystemExit(main())
