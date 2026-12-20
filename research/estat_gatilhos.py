from __future__ import annotations

"""Estatistica por evento dos gatilhos de microestrutura (detector ATUAL).

Para cada disparo em `compara_gatilhos_<dia>.json` (versao.novo.disparos),
reconstroi o retorno EXECUTAVEL por evento contra os ticks sanitizados do
banco (ver `research/sanitizacao.py`):

  vies < 0 (ven?o) : bid(t0) - ask(t0+h)
  vies > 0 (compra): bid(t0+h) - ask(t0)

O spread ja esta embutido nesse retorno; o desconto e' o custo fixo congelado
em `sanitizacao.CUSTO_PASSIVO` (2.56 pts round-trip passivo / BTG+RLP).
Para retorno medido SOBRE O MID cru, use `CUSTO_ATIVO` (7.56).

Reporta por tipo:
  n, media, sd, se, t contra custo, mediana, IC bootstrap 95%,
  e o recorte por dia (separa alpha de drift de sessao).

Uso: .venv/bin/python research/estat_gatilhos.py [--h 30 60 180]
"""
import argparse
import bisect
import glob
import json
import os
import random
import statistics as st

import sanitizacao as S

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C_EXEC = S.CUSTO_PASSIVO
VIES = {"absorcao_compra": -1, "absorcao_venda": +1,
        "exaustao_alta": -1, "exaustao_baixa": +1}
TIPOS = ("absorcao_compra", "absorcao_venda", "exaustao_alta", "exaustao_baixa")


def _dias():
    return sorted(os.path.basename(p)[len("compara_gatilhos_"):-len(".json")]
                  for p in glob.glob(os.path.join(
                      RAIZ, "research", "compara_gatilhos_*.json")))


def _ret(ticks, tlist, t0, vies, h):
    i = bisect.bisect_left(tlist, t0)
    if i >= len(ticks) - 1:
        return None
    j = min(bisect.bisect_left(tlist, t0 + h), len(ticks) - 1)
    b0, a0 = ticks[i][1], ticks[i][2]
    b1, a1 = ticks[j][1], ticks[j][2]
    return (b1 - a0) if vies > 0 else (b0 - a1)


def _boot_ic(a, n=2000, seed=7):
    rnd = random.Random(seed)
    n_ = len(a)
    med = []
    for _ in range(n):
        s = sum(rnd.choice(a) for _ in range(n_)) / n_
        med.append(s)
    med.sort()
    return med[int(0.025 * n)], med[int(0.975 * n)]


def _teste(a):
    n = len(a)
    if n < 2:
        return None
    m = sum(a) / n
    sd = st.stdev(a)
    se = sd / n ** 0.5
    o = sorted(a)
    lo, hi = _boot_ic(a)
    return {
        "n": n, "media": round(m, 2), "sd": round(sd, 2), "se": round(se, 2),
        "t": round((m - C_EXEC) / se, 2) if se else None,
        "ic_lo": round(lo, 2), "ic_hi": round(hi, 2),
        "mediana": round(o[n // 2], 2),
        "p05": round(o[int(0.05 * n)], 2), "p95": round(o[int(0.95 * n)], 2),
        "acima_custo": round(sum(1 for v in a if v > C_EXEC) / n, 3),
        "liq": round(m - C_EXEC, 2),
        "liq_ic_lo": round(lo - C_EXEC, 2), "liq_ic_hi": round(hi - C_EXEC, 2),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--h", nargs="*", type=int, default=[30, 60, 180])
    ap.add_argument("--dias", nargs="*", default=None)
    args = ap.parse_args(argv)
    dias = args.dias or _dias()

    por_tipo = {t: {h: [] for h in args.h} for t in TIPOS}
    por_dia = {t: {} for t in TIPOS}
    for dia in dias:
        cache = json.load(open(os.path.join(
            RAIZ, "research", f"compara_gatilhos_{dia}.json")))
        disp = cache["versao"]["novo"]["disparos"]
        ticks = S.le_ticks(dia)
        tlist = [x[0] for x in ticks]
        print(f"{dia}: {len(ticks)} ticks (sanitizados), "
              f"{len(disp)} disparos", flush=True)
        for t0, tipo in disp:
            vies = VIES[tipo]
            vals = {}
            for h in args.h:
                v = _ret(ticks, tlist, t0, vies, h)
                if v is not None:
                    vals[h] = v
            for h, v in vals.items():
                por_tipo[tipo][h].append(v)
                por_dia[tipo].setdefault(h, {}).setdefault(dia, []).append(v)

    for h in args.h:
        print(f"\n===== horizonte +{h}s  (retorno executavel; custo fixo {C_EXEC}) =====")
        print(f"  {'tipo':16s} {'n':>4s} {'media':>8s} {'sd':>7s} {'se':>6s} "
              f"{'t':>6s} {'IC95 media':>17s} {'liq':>8s} {'P>custo':>8s}")
        for t in TIPOS:
            a = por_tipo[t][h]
            r = _teste(a)
            if not r:
                print(f"  {t:16s} n={len(a)}")
                continue
            print(f"  {t:16s} {r['n']:4d} {r['media']:8.2f} {r['sd']:7.2f} "
                  f"{r['se']:6.2f} {r['t']:6.2f} "
                  f"[{r['ic_lo']:7.2f},{r['ic_hi']:7.2f}] "
                  f"{r['liq']:8.2f} {r['acima_custo']:8.3f}")
        print("  -- por dia: n / media liq (exec - custo) --")
        for t in TIPOS:
            dd = por_dia[t].get(h, {})
            if not dd:
                continue
            partes = []
            for dia in dias:
                a = dd.get(dia, [])
                if a:
                    m = sum(a) / len(a) - C_EXEC
                    partes.append(f"{dia[5:]}:{len(a)}/{m:+.1f}")
            print(f"  {t:16s} " + "  ".join(partes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
