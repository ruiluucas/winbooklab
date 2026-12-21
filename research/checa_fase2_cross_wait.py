from __future__ import annotations

"""Checagem 2b — filtro de execucao crossing vs waiting (microprice).

Ordens sinteticas neutras (grade 30 s, alternando compra/venda, sem vies).
Tres politicas, simulacao L2 conservadora SEM L3:
  A = cruzar sempre (taker: compra no ask, vende no bid)
  B = apregoar sempre no topo (limite em bid/ask), fila conservadora
      Q_frente = Q_nivel0 em t0+100 ms; fill quando o volume negociado no
      nivel consumir Q_frente ou o preco cruzar o nivel; timeout 5 s com
      catch-up a mercado
  C = adaptativa: cruzar quando o microprice-mid (bruto, t0+100 ms) empurra
      CONTRA a execucao passiva; apregoar quando neutro/favoravel.

Metricas: Implementation Shortfall (pts vs mid de chegada, incluindo
catch-up) e markouts 1/5/30/60 s; IS comparado ao melhor baseline fixo.

Uso: .venv/bin/python research/checa_fase2_cross_wait.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import exp_timing_execucao as T  # noqa: E402
import sanitizacao as S  # noqa: E402

DIAS = T.DIAS
SOD_LO = T.SOD_LO
SOD_HI = T.SOD_HI
HORIZ = (1.0, 5.0, 30.0, 60.0)
EXPIRA_S = 5.0
LAT = 0.1
CUSTO_PASSIVO = S.CUSTO_PASSIVO


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def grade(bts, sod):
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    seen = set()
    out = []
    for i in np.where(sel)[0]:
        b = int((sod[i] - SOD_LO) // 30.0)
        if b in seen:
            continue
        seen.add(b)
        out.append(int(i))
    return out


def simula(dia):  # noqa: PLR0912, PLR0915
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    bid = pb[:, 0]; ask = pa[:, 0]
    ts_t = d["ts"]; vol = d["vol"]; lad_t = d["lado"]; ult = d["last"]
    sod = np.array([_sod(t) for t in bts])
    g = grade(bts, sod)
    n = len(bts)
    rows = []
    for k, i in enumerate(g):
        lado = +1 if k % 2 == 0 else -1
        t0 = float(bts[i])
        ie = min(int(np.searchsorted(bts, t0 + LAT)), n - 1)
        m0 = mid[i]
        # microprice em t0+100ms (causal)
        micro = (ask[ie] * qb[ie, 0] + bid[ie] * qa[ie, 0]) / max(
            qb[ie, 0] + qa[ie, 0], 1e-9)
        mp = micro - mid[ie]
        # A: cruzar sempre
        pe_a = ask[ie] if lado > 0 else bid[ie]
        is_a = (pe_a - m0) * lado
        mk_a = {}
        for h in HORIZ:
            j = min(int(np.searchsorted(bts, t0 + h)), n - 1)
            mk_a[h] = (mid[j] - pe_a) * lado
        # B: apregoar sempre no topo em t0+100ms, fila Q_nivel0
        p_ent = bid[ie] if lado > 0 else ask[ie]
        q_f = qb[ie, 0] if lado > 0 else qa[ie, 0]
        a_t = int(np.searchsorted(ts_t, t0 + LAT))
        e_t = int(np.searchsorted(ts_t, t0 + LAT + EXPIRA_S))
        q = q_f
        filled = False
        for m in range(a_t, e_t):
            j = min(int(np.searchsorted(bts, ts_t[m])), n - 1)
            if lado > 0 and bid[j] < p_ent:
                filled = True; break
            if lado < 0 and ask[j] > p_ent:
                filled = True; break
            if ult[m] == p_ent:
                if lado > 0 and lad_t[m] < 0:
                    q -= vol[m]
                elif lado < 0 and lad_t[m] > 0:
                    q -= vol[m]
            if q <= 0:
                filled = True; break
        if filled:
            pe_b = p_ent
        else:
            jc = min(int(np.searchsorted(bts, t0 + LAT + EXPIRA_S)), n - 1)
            pe_b = ask[jc] if lado > 0 else bid[jc]
        is_b = (pe_b - m0) * lado
        mk_b = {}
        for h in HORIZ:
            j = min(int(np.searchsorted(bts, t0 + h)), n - 1)
            mk_b[h] = (mid[j] - pe_b) * lado
        # C: adaptativa — cruzar se microprice empurra contra o passivo
        adverso = (mp * lado < 0) and (abs(mp) > 1.0)
        if adverso:
            is_c = is_a; mk_c = mk_a
        else:
            is_c = is_b; mk_c = mk_b
        rows.append({"lado": lado, "A": is_a, "B": is_b, "C": is_c,
                     "mkA": mk_a, "mkB": mk_b, "mkC": mk_c,
                     "fillB": 1 if filled else 0})
    return rows


def main(argv=None):
    res = {}
    for dia in DIAS:
        rows = simula(dia)
        if not rows:
            continue
        def m(key):
            return float(np.mean([r[key] for r in rows]))
        def mk(key):
            return {str(int(h)): float(np.mean([r[key][h] for r in rows]))
                    for h in HORIZ}
        res[dia] = {"n": len(rows), "IS_A": m("A"), "IS_B": m("B"),
                    "IS_C": m("C"), "mk_A": mk("mkA"), "mk_B": mk("mkB"),
                    "mk_C": mk("mkC"),
                    "fillB": float(np.mean([r["fillB"] for r in rows]))}
        print(f"\n=== {dia} n={len(rows)} ===")
        print(f"  IS  A {res[dia]['IS_A']:+6.2f} | B {res[dia]['IS_B']:+6.2f} | "
              f"C {res[dia]['IS_C']:+6.2f} | fillB {100*res[dia]['fillB']:.0f}%")
        for k in ("mk_A", "mk_B", "mk_C"):
            print(f"  {k}: " + " ".join(
                f"{h}s {res[dia][k][str(int(h))]:+6.2f}" for h in HORIZ))
    # resumo C vs melhor baseline
    print("\n=== C vs melhor baseline fixo ===")
    for dia in DIAS:
        v = res.get(dia)
        if not v:
            continue
        best = min(v["IS_A"], v["IS_B"])
        print(f"  {dia}: C {v['IS_C']:+6.2f} vs best(A,B) {best:+6.2f} "
              f"delta {v['IS_C']-best:+6.2f} | liq vs 2.56 {v['IS_C']-CUSTO_PASSIVO:+6.2f}")
    with open(os.path.join(RAIZ, "research",
                           "checa_fase2_cross_wait_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/checa_fase2_cross_wait_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
