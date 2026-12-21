from __future__ import annotations

"""Decomposicao do P3: IS de quem executou passivo vs catch-up, cauda e
limite inferior de fill (so por cruzamento de preco, sem L3).

Por que 11/12 deu IS_B=1.92 com fill=86% enquanto os outros dias deram
0.66-0.88? Aqui separamos:
  - IS dos fills passivos (preco_exec = p_ent, desconto de meio spread),
  - IS dos catch-ups (execucao a mercado em t+5s),
  - distribuicao p50/p90/p99/max do custo dos catch-ups,
e testamos o piso ultra-conservador: fill SOMENTE por cruzamento de preco
(ignora a consumo de fila via last==p_ent).

Uso: .venv/bin/python research/decomp_timing_catchup.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import exp_timing_execucao as T  # noqa: E402

DIAS = T.DIAS


def simula(dia):
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    bid = pb[:, 0]
    ask = pa[:, 0]
    ts_tick = d["ts"]
    vol = d["vol"]
    lado_tick = d["lado"]
    ult = d["last"]

    grade = T._grade(bts)
    res = {"dia": dia, "fill": [], "catch": [], "fill_cross": [], "catch_cross": []}
    for i, ts, lado in grade:
        if i >= len(bts) - 2:
            continue
        m0 = mid[i]
        p_ent = bid[i] if lado > 0 else ask[i]
        # ---- modelo normal (fila via last==p_ent) ----
        fill, preco, idx = T._simula_fill(
            ts_tick, ult, vol, lado_tick, bts, bid, ask, qb, qa, i, lado)
        is_val = (preco - m0) * lado
        if fill:
            res["fill"].append(is_val)
        else:
            res["catch"].append(is_val)
        # ---- limite inferior: so cruzamento de preco ----
        t0 = ts
        j_end = min(max(int(np.searchsorted(bts, t0 + T.EXPIRA_S)), i + 1),
                    len(bts) - 1)
        a_t = int(np.searchsorted(ts_tick, t0))
        e_t = min(int(np.searchsorted(ts_tick, t0 + T.EXPIRA_S)),
                  len(ts_tick))
        fill2 = False
        for k in range(a_t, e_t):
            j = min(int(np.searchsorted(bts, ts_tick[k])), len(bts) - 1)
            if lado > 0 and bid[j] < p_ent:
                fill2 = True
                break
            if lado < 0 and ask[j] > p_ent:
                fill2 = True
                break
        if not fill2:
            preco2 = ask[j_end] if lado > 0 else bid[j_end]
            res["catch_cross"].append((preco2 - m0) * lado)
        else:
            res["fill_cross"].append((p_ent - m0) * lado)
    return res


def desc(a):
    a = np.asarray(a, dtype=float)
    if len(a) == 0:
        return {}
    return {"n": len(a), "mean": float(a.mean()), "p50": float(np.median(a)),
            "p90": float(np.percentile(a, 90)),
            "p99": float(np.percentile(a, 99)), "max": float(a.max())}


def main(argv=None):
    out = {}
    for dia in DIAS:
        r = simula(dia)
        out[dia] = {k: desc(v) for k, v in r.items() if k != "dia"}
        nf = len(r["fill"])
        nc = len(r["catch"])
        tot = nf + nc
        print(f"\n=== {dia}: n={tot} fill={nf} ({100*nf/tot:.0f}%) "
              f"catch={nc} ===")
        print(f"  IS fill (passivo): mean {out[dia]['fill'].get('mean', 0):+.2f} "
              f"p50 {out[dia]['fill'].get('p50', 0):+.2f}")
        print(f"  IS catch-up      : mean {out[dia]['catch'].get('mean', 0):+.2f} "
              f"p50 {out[dia]['catch'].get('p50', 0):+.2f} "
              f"p90 {out[dia]['catch'].get('p90', 0):+.2f} "
              f"p99 {out[dia]['catch'].get('p99', 0):+.2f}")
        # piso: so cruzamento
        nf2 = len(r["fill_cross"])
        nc2 = len(r["catch_cross"])
        tot2 = nf2 + nc2
        print(f"  PISO (so cruzamento): fill={nf2} ({100*nf2/tot2:.0f}%) "
              f"catch={nc2}")
        if nc2:
            c2 = np.asarray(r["catch_cross"])
            print(f"    IS catch-up piso: mean {c2.mean():+.2f} "
                  f"p50 {np.median(c2):+.2f} p99 {np.percentile(c2, 99):+.2f}")
    with open(os.path.join(RAIZ, "research",
                           "decomp_timing_catchup_2026-12-20.json"), "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("\n-> research/decomp_timing_catchup_2026-12-20.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
