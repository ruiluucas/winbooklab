from __future__ import annotations

"""F5 re-exec com beta_CKS (OFI CKS normalizado, POSITIVO).

beta_CKS = cov(dmid, OFI_CKS)/var(OFI_CKS) na janela de 60 snaps, com
OFI CKS = ofi_l1 somado nos 5 niveis (diagnostico_sensores_literatura.ofi_nivel).
beta_CKS > p70 = livro fino/fragil. Filtro: rv60 < p30 (calmaria) &
beta_CKS > p70. Entrada causal em j = i+100 (10 s depois da condicao).

Uso: .venv/bin/python research/experimento_f5_betacks.py
Saida: research/exp_fora_caixa_f5_betacks_2026-12-21.json
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import experimento_fora_da_caixa as X  # noqa: E402

DIAS = X.DIAS
HORIZ = X.HORIZ


def beta_cks_serie(dia):
    """beta_CKS por snapshot: cov(dmid, ofi_cks)/var(ofi_cks) em 60 snaps."""
    # OFI CKS alinhado ao snapshot
    ofi = D.ofi_nivel(dia.pb, dia.qb, dia.pa, dia.qa, 5)  # n-1
    ofi = np.concatenate([[0.0], ofi])[:dia.n]
    n = dia.n
    beta = np.zeros(n)
    for i in range(60, n):
        dm = np.diff(dia.mid[i - 60:i])
        o = ofi[i - 60:i]
        m = min(len(dm), len(o))
        if m > 2 and np.var(o[:m]) > 0:
            beta[i] = float(np.cov(dm[:m], o[:m])[0, 1] / np.var(o[:m]))
    return beta


def main(argv=None):
    dias = {dd: X.Dia(dd) for dd in DIAS}
    feats = {}
    for dd in DIAS:
        d = dias[dd]
        n = d.n
        rv = np.zeros(n)
        for i in range(n - 10):
            rv[i] = np.sqrt(np.sum(np.diff(d.mid[i:i + 11]) ** 2))
        feats[dd] = {"rv": rv, "beta": beta_cks_serie(d)}
        print(f"beta_CKS {dd}: p10/50/90 = {np.percentile(feats[dd]['beta'],10):.2f}/"
              f"{np.percentile(feats[dd]['beta'],50):.2f}/"
              f"{np.percentile(feats[dd]['beta'],90):.2f}", flush=True)
    out = {}
    for td in DIAS:
        d = dias[td]
        tr = [feats[x] for x in DIAS if x != td]
        rv_p30 = float(np.percentile(np.concatenate([t["rv"] for t in tr]), 30))
        b_p70 = float(np.percentile(np.concatenate([t["beta"] for t in tr]), 70))
        rv, beta = feats[td]["rv"], feats[td]["beta"]
        cand = np.where((rv < rv_p30) & (beta > b_p70))[0]
        sel = X.sel_cd(d, cand, 30.0)
        row = {"rv_p30": rv_p30, "beta_p70": b_p70, "n": len(sel)}
        for h in HORIZ:
            br, la, lb, ids = [], [], [], []
            for i in sel:
                j = min(i + 100, d.n - 1)
                mv = d.mid[j] - d.mid[i]
                if abs(mv) < 10 or j >= d.n - 1:
                    continue
                lado = 1 if mv > 0 else -1
                t = X.trade_pnl(d, j, lado, h)
                if t:
                    br.append(t[0]); la.append(t[1]); lb.append(t[2]); ids.append(j)
            row[f"h{int(h)}"] = {"bruto": X.resumo(br), "liq_A": X.resumo(la),
                                 "liq_B": X.resumo(lb),
                                 "ctrl_bruto": X.controle(d, ids, h)}
        out[td] = row
        print(f"F5bc {td} n={len(sel)}", flush=True)
    with open(os.path.join(RAIZ, "research",
                           "exp_fora_caixa_f5_betacks_2026-12-21.json"), "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("\n-> research/exp_fora_caixa_f5_betacks_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
