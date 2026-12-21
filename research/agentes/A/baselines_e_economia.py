"""Baselines B0/B1/B2 e leitura economica (pts/evento) dos trials do Agente A.

NAO grava ledger. Reconstroi os sinais na grade 1 s para rodar
`HB.baselines(...)` e o extremo economico (sign(sinal)*alvo no quantil
|sinal|>=p80) por dia. Saida: research/agentes/A/baselines_a.json
"""
import json
import os
import sys
import numpy as np

sys.path.insert(0, 'research')
sys.path.insert(0, 'research/agentes/A')
import cache_loader as C  # noqa: E402
import sinais_a as SA  # noqa: E402
from harness import baselines as HB  # noqa: E402

ARQ = os.path.join('research', 'agentes', 'A', 'baselines_a.json')
CHAVES = ["alvo", "t0", "dia", "ofi1", "ofi5", "I", "micro", "beta"]


def pool(h):
    parts = []
    for dia in C.DIAS:
        d = C.carrega(dia)
        fig = {
            "ofi1": lambda dd, ii, h=h: SA.ofi_h(dd, 1, h)[ii],
            "ofi5": lambda dd, ii, h=h: SA.ofi_h(dd, 5, h)[ii],
            "I": lambda dd, ii: SA.deseq_top(dd)[ii],
            "micro": lambda dd, ii: SA.microprice_mid(dd)[ii],
            "beta": lambda dd, ii: SA.beta_cks_60(dd)[ii],
        }
        parts.append(SA.eventos(d, fig, h))
    return SA.concat_dias(parts, CHAVES)


def extremo_pts(s, a, d):
    """Lado previsto no quantil |s|>=p80: bruto em pts/evento e por dia."""
    cort = np.quantile(np.abs(s), 0.80)
    m = np.abs(s) >= cort
    r = np.sign(s[m]) * a[m]
    dd = d[m]
    por = {str(k): round(float(np.mean(r[dd == k])), 3)
           for k in sorted(set(dd.tolist()))}
    return {"corte_p80": round(float(cort), 4), "n_ext": int(m.sum()),
            "bruto_pts": round(float(np.mean(r)), 3),
            "liq25_pts": round(float(np.mean(r)) - 2.5, 3),
            "liq75_pts": round(float(np.mean(r)) - 7.5, 3),
            "por_dia": por}


def main():
    out = {}
    for h in (5, 15, 30):
        P = pool(h)
        a, d, t0 = P["alvo"], P["dia"], P["t0"]
        for nome in ("ofi1", "ofi5", "I", "micro"):
            s = P[nome]
            bl = HB.baselines(s, a, d, t0, seed=0, n_b0=300, n_b2=60)
            ex = extremo_pts(s, a, d)
            out[f"h{h}_{nome}"] = {
                "p_vs_b0": bl["p_vs_b0"],
                "b1_ic": bl["b1"]["ic_medio"],
                "bate_b1": bl["bate_b1"],
                "b2_p": bl["b2"]["p_valor"],
                "bate_b2": bl["bate_b2"],
                "b0_p95": bl["b0"]["p95"],
                "extremo_pts": ex,
            }
            print(h, nome, 'b1', round(bl['b1']['ic_medio'], 4),
                  'b2p', bl['b2']['p_valor'], 'ext pts', ex['bruto_pts'],
                  'liq25', ex['liq25_pts'])
    with open(ARQ, 'w') as fh:
        json.dump(out, fh, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
