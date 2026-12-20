from __future__ import annotations

"""Inversão de exaustão — custo via preço executável, sem dupla contagem.

Conta correta para entrada a mercado:
  compra no ASK(t0), venda no BID(t0+h)  => retorno = bid1 - ask0
  venda  no BID(t0), compra no ASK(t0+h) => retorno = bid0 - ask1
Custo congelado em sanitizacao.py: CUSTO_PASSIVO=2.56 (emol, corretagem 0).

Dados: exclui dias cujo spread medio fique fora de [4,6] (dia corrompido,
ex. 12/10 com ask-bid = -33715). Reporta o motivo.

Uso: .venv/bin/python research/inverte_exaustao.py [--h 30 60 180]
"""
import argparse
import bisect
import glob
import json
import os
import random
import statistics as st

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sanitizacao as S  # noqa: E402
C_FIXO = S.CUSTO_PASSIVO
VIES_INV = {"absorcao_compra": +1, "absorcao_venda": -1,
            "exaustao_alta": +1, "exaustao_baixa": -1}
VIES_ORIG = {"absorcao_compra": -1, "absorcao_venda": +1,
             "exaustao_alta": -1, "exaustao_baixa": +1}
TIPOS = ("exaustao_alta", "exaustao_baixa", "absorcao_compra", "absorcao_venda")


def _dias():
    return sorted(os.path.basename(p)[len("compara_gatilhos_"):-len(".json")]
                  for p in glob.glob(os.path.join(
                      RAIZ, "research", "compara_gatilhos_*.json")))


def _ticks(dia):
    """Ticks sanitizados via modulo congelado (ask<bid e last<=0 removidos)."""
    return [(t, b, a) for t, b, a, _l, _v, _lado in S.le_ticks(dia)]


def _ret(ticks, tlist, t0, vies, h):
    i = bisect.bisect_left(tlist, t0)
    if i >= len(ticks) - 1:
        return None
    j = min(bisect.bisect_left(tlist, t0 + h), len(ticks) - 1)
    b0, a0 = ticks[i][1], ticks[i][2]
    b1, a1 = ticks[j][1], ticks[j][2]
    return (b1 - a0) if vies > 0 else (b0 - a1)


def _boot(a, n=2000, seed=7):
    rnd = random.Random(seed)
    out = sorted(sum(rnd.choice(a) for _ in range(len(a))) / len(a)
                 for _ in range(n))
    return out[int(0.025 * n)], out[int(0.975 * n)]


def _teste(a, custo=C_FIXO):
    n = len(a)
    if n < 2:
        return None
    m = sum(a) / n
    sd = st.stdev(a)
    se = sd / n ** 0.5
    lo, hi = _boot(a)
    return {"n": n, "media": round(m, 2), "sd": round(sd, 2),
            "se": round(se, 2), "t0": round(m / se, 2),
            "t_c": round((m - custo) / se, 2),
            "lo": round(lo, 2), "hi": round(hi, 2),
            "liq": round(m - custo, 2)}


def _varre(dias, viesmap, h_list, rotulo):  # noqa: PLR0912
    acc = {t: {h: [] for h in h_list} for t in TIPOS}
    por_dia = {t: {h: {} for h in h_list} for t in TIPOS}
    validos = []
    for dia in dias:
        tks = _ticks(dia)
        if len(tks) < 10:
            print(f"{dia}: descartado ({len(tks)} ticks validos)", flush=True)
            continue
        sp = [a - b for _, b, a in tks]
        med = sorted(sp)[len(sp) // 2]
        if not (4.0 <= med <= 6.0):
            print(f"{dia}: DESCARTADO spread mediano {med:.2f} "
                  f"(suspeito de dado corrompido)", flush=True)
            continue
        validos.append(dia)
        cache = json.load(open(os.path.join(
            RAIZ, "research", f"compara_gatilhos_{dia}.json")))
        disp = cache["versao"]["novo"]["disparos"]
        tlist = [x[0] for x in tks]
        print(f"{dia}: {len(tks)} ticks, {len(disp)} disparos, "
              f"spread med {med:.2f}", flush=True)
        for t0, tipo in disp:
            v = viesmap[tipo]
            for h in h_list:
                r = _ret(tks, tlist, t0, v, h)
                if r is not None:
                    acc[tipo][h].append(r)
                    por_dia[tipo][h].setdefault(dia, []).append(r)

    print(f"\n#### {rotulo}  (dias validos: {', '.join(validos)}) "
          f"custo fixo={C_FIXO:.2f} (spread embutido no executavel)")
    for h in h_list:
        print(f"\n--- +{h}s ---")
        print(f"  {'tipo':16s} {'n':>4s} {'media':>8s} {'sd':>7s} "
              f"{'se':>6s} {'t0':>6s} {'t_c':>6s} "
              f"{'IC95':>18s} {'liq':>8s}")
        for t in TIPOS:
            a = acc[t][h]
            r = _teste(a)
            if not r:
                print(f"  {t:16s} n={len(a)}")
                continue
            print(f"  {t:16s} {r['n']:4d} {r['media']:8.2f} {r['sd']:7.2f} "
                  f"{r['se']:6.2f} {r['t0']:6.2f} {r['t_c']:6.2f} "
                  f"[{r['lo']:7.2f},{r['hi']:7.2f}] {r['liq']:8.2f}")
        print("  por dia (n / liq):")
        for t in TIPOS:
            if not por_dia[t][h]:
                continue
            partes = []
            for dia in validos:
                a = por_dia[t][h].get(dia, [])
                if a:
                    partes.append(f"{dia[5:]}:{len(a)}/{sum(a)/len(a)-C_FIXO:+.1f}")
            print(f"    {t:16s} " + "  ".join(partes))
    return acc


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--h", nargs="*", type=int, default=[30, 60, 180])
    args = ap.parse_args(argv)
    dias = _dias()
    _varre(dias, VIES_ORIG, args.h, "GATILHO ORIGINAL (sinal do detector)")
    _varre(dias, VIES_INV, args.h, "GATILHO INVERTIDO (tese: 'ir contra')")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
