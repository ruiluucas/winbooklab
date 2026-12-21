from __future__ import annotations

"""Consolida research/compara_gatilhos_<dia>.json por dia e pooled.

Compatível com JSONs antigos (sem f5..f15, exec*, exec_shop): campos ausentes
ficam 0. Para a tabela completa use `research/bench.py`.
"""

import glob
import json
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPOS = ("absorcao_compra", "absorcao_venda", "exaustao_alta", "exaustao_baixa")
CAMPOS = ("mfe", "mae", "f30", "f60", "f180", "p_pos_180")

def _lidos(dias):
    for d in dias:
        p = os.path.join(RAIZ, "research", f"compara_gatilhos_{d}.json")
        yield d, json.load(open(p))

def _pool(dados, v):
    tot = {"total": 0, "por_tipo": {}, "retorno": {}}
    acc = {t: {k: 0.0 for k in CAMPOS + ("n",)} for t in TIPOS}
    for _, d in dados:
        x = d["versao"][v]
        tot["total"] += x["total"]
        for k, n in x["por_tipo"].items():
            tot["por_tipo"][k] = tot["por_tipo"].get(k, 0) + n
        for t in TIPOS:
            r = x["retorno"][t]
            if r["n"] == 0:
                continue
            acc[t]["n"] += r["n"]
            for k in CAMPOS:
                acc[t][k] += r.get(k, 0.0) * r["n"]
    for t in TIPOS:
        n = acc[t]["n"]
        if n == 0:
            tot["retorno"][t] = {"n": 0}
            continue
        base = {"n": int(n)}
        for k in CAMPOS:
            base[k] = round(acc[t][k] / n, 3)
        tot["retorno"][t] = base
    return tot

def main(dias):
    if not dias:
        dias = sorted(os.path.basename(p)[len("compara_gatilhos_"):-len(".json")]
                      for p in glob.glob(os.path.join(
                          RAIZ, "research", "compara_gatilhos_*.json")))
    dados = list(_lidos(dias))
    for v in ("antigo", "novo"):
        print(f"==== {v}")
        for d, x in dados:
            p = _pool([(d, x)], v)
            print(f"  {d}: total={p['total']} {p['por_tipo']}")
        pooled = _pool(dados, v)
        print(f"  POOLED: total={pooled['total']} {pooled['por_tipo']}")
        for t in TIPOS:
            r = pooled["retorno"][t]
            if r["n"] == 0:
                print(f"    {t}: n=0")
                continue
            print(f"    {t}: n={r['n']} mfe={r['mfe']:.2f} mae={r['mae']:.2f} "
                  f"f30={r['f30']:.2f} f60={r['f60']:.2f} f180={r['f180']:.2f} "
                  f"p+={r['p_pos_180']:.3f}")
        for c in (2.56, 7.5):
            print(f"    -- liq ({c} pts) --")
            for t in TIPOS:
                r = pooled["retorno"][t]
                if r["n"] == 0:
                    continue
                print(f"    {t}: f30={r['f30'] - c:.2f} f60={r['f60'] - c:.2f} "
                      f"f180={r['f180'] - c:.2f}")

if __name__ == "__main__":
    main(sys.argv[1:])
