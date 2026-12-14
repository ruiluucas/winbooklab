from __future__ import annotations

"""Runner único do benchmark de gatilhos de microestrutura.

  make bench-gatilhos                       # le os JSONs cacheados em research/
  make bench-gatilhos DIAS="2026-12-08 09"  # filtra dias
  make bench-gatilhos RE = 1                # recomputa do banco (lento)
  make bench-gatilhos FUNIL = 1             # funil das condicoes de absorcao

Comandos (CLI):
  bench.py [--dias ...] [--re 1] [--funil 1] [--h0 09:30] [--h1 10:00]

Sem --re, le `research/compara_gatilhos_<dia>.json` (ignorados no git) e,
na falta deles, roda o comparador dos dias presentes no TimescaleDB.
"""

import argparse
import glob
import json
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

CACHE_GLOB = os.path.join(RAIZ, "research", "compara_gatilhos_*.json")
TIPOS = ("absorcao_compra", "absorcao_venda", "exaustao_alta", "exaustao_baixa")
CAMPOS = ("mfe", "mae", "f5", "f10", "f15", "f30", "f60", "f180", "quebra_l1",
          "p_pos_180", "quebrou_l1")

def _dias_no_cache():
    return sorted(os.path.basename(p)[len("compara_gatilhos_"):-len(".json")]
                  for p in glob.glob(CACHE_GLOB))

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

def _imprime_tabela(dados, dias):
    for v in ("antigo", "novo"):
        print(f"==== {v} ====")
        tot = _pool(dados, v)
        print(f"  TOTAL {len(dias)} dias: {tot['total']} "
              f"{ {k: tot['por_tipo'].get(k, 0) for k in TIPOS} }")
        for t in TIPOS:
            r = tot["retorno"][t]
            if r["n"] == 0:
                continue
            print(f"  {t:16s} n={r['n']:4d} mfe={r['mfe']:7.2f} "
                  f"mae={r['mae']:8.2f} f5={r['f5']:6.2f} f10={r['f10']:6.2f} "
                  f"f15={r['f15']:6.2f} f30={r['f30']:6.2f} f60={r['f60']:6.2f} "
                  f"f180={r['f180']:7.2f} qL1={r['quebra_l1']:7.2f} "
                  f"p+180={r['p_pos_180']:.3f}")
        print("  -- líquido 7,5 pts --")
        for t in TIPOS:
            r = tot["retorno"][t]
            if r["n"] == 0:
                continue
            print(f"  {t:16s} f5={r['f5'] - 7.5:6.2f} f10={r['f10'] - 7.5:6.2f} "
                  f"f15={r['f15'] - 7.5:6.2f} f30={r['f30'] - 7.5:6.2f} "
                  f"f60={r['f60'] - 7.5:6.2f} f180={r['f180'] - 7.5:7.2f} "
                  f"qL1={r['quebra_l1'] - 7.5:7.2f}")
        print("  -- líquido 2,56 pts --")
        for t in TIPOS:
            r = tot["retorno"][t]
            if r["n"] == 0:
                continue
            print(f"  {t:16s} f5={r['f5'] - 2.56:6.2f} f30={r['f30'] - 2.56:6.2f} "
                  f"f180={r['f180'] - 2.56:7.2f} qL1={r['quebra_l1'] - 2.56:7.2f}")

def main(argv=None):
    ap = argparse.ArgumentParser(description="benchmark de gatilhos")
    ap.add_argument("--dias", nargs="*", default=None,
                    help="dias YYYY-MM-DD (default: todos os cacheados)")
    ap.add_argument("--re", action="store_true",
                    help="recomputa do banco em vez de ler o cache JSON")
    ap.add_argument("--funil", action="store_true",
                    help="roda o funil da absorção (1 janela horária)")
    ap.add_argument("--h0", default="09:30")
    ap.add_argument("--h1", default="10:00")
    args = ap.parse_args(argv)

    dias = args.dias or _dias_no_cache()
    if not dias:
        print("sem cache em research/; rode: make bench-gatilhos RE=1",
              file=sys.stderr)
        return 1
    if args.re:
        import compara_gatilhos as cg
        cg.main(dias)
    if args.funil:
        import funil_absorcao as fa
        fa.main(dias[0], args.h0, args.h1)
    dados = list(_lidos(dias))
    _imprime_tabela(dados, dias)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
