from __future__ import annotations

"""Quoting passivo a distancias d=0..3 ticks atras do topo (5,10,15 pts).

Ordem passiva armada em t0 (grade neutra 30 s), preco = bid0 - d*5 (compra)
ou ask0 + d*5 (venda). Fila conservadora no nivel correspondente: o nivel
L(d+1) tem fila Q; fill quando:
  (a) o preco cruza o nivel (bid < p_ent p/ compra, ask > p_ent p/ venda), ou
  (b) volume negociado no preco do nivel (ult == p_ent) do lado oposto
      consumir a fila Q.
Sem catch-up. Timeout 30 s. Markout medido a partir do fill em 1/5/30/60 s.
Compara com CUSTO_PASSIVO = 2,56 pts (round-trip passivo) em mid.

Uso: .venv/bin/python research/estudo_fila_profundidade.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import sanitizacao as S  # noqa: E402
import exp_timing_execucao as T  # noqa: E402

DIAS = T.DIAS
SOD_LO = T.SOD_LO
SOD_HI = T.SOD_HI
TICK = 5.0
DIST = (0, 1, 2, 3)          # ticks atras do topo
TIMEOUT_S = 30.0
HORIZ = (1.0, 5.0, 30.0, 60.0)
CUSTO_PASSIVO = S.CUSTO_PASSIVO


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def grade_idx(bts, sod):
    """Primeiro snapshot de cada bucket de 30 s na janela comum."""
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


def simula_dia(dia):  # noqa: PLR0912
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    bid0 = pb[:, 0]
    ask0 = pa[:, 0]
    ts_tick = d["ts"]
    vol = d["vol"]
    lado_t = d["lado"]
    ult = d["last"]
    sod = np.array([_sod(t) for t in bts])
    g = grade_idx(bts, sod)
    out = []
    for k, i in enumerate(g):
        lado = +1 if k % 2 == 0 else -1
        t0 = float(bts[i])
        for dd in DIST:
            lvl = dd           # nivel no array do book (0..9)
            if lado > 0:
                p_ent = float(pb[i, lvl])
                q_frente = float(qb[i, lvl])
            else:
                p_ent = float(pa[i, lvl])
                q_frente = float(qa[i, lvl])
            if p_ent <= 0:
                continue
            a_t = int(np.searchsorted(ts_tick, t0))
            e_t = int(np.searchsorted(ts_tick, t0 + TIMEOUT_S))
            q = q_frente
            t_fill = None
            for m in range(a_t, e_t):
                j = int(np.searchsorted(bts, ts_tick[m]))
                j = min(j, len(bts) - 1)
                if lado > 0 and bid0[j] < p_ent:
                    t_fill = float(ts_tick[m]); break
                if lado < 0 and ask0[j] > p_ent:
                    t_fill = float(ts_tick[m]); break
                if ult[m] == p_ent:
                    if lado > 0 and lado_t[m] < 0 and bid0[j] <= p_ent:
                        q -= float(vol[m])
                    elif lado < 0 and lado_t[m] > 0 and ask0[j] >= p_ent:
                        q -= float(vol[m])
                if q <= 0:
                    t_fill = float(ts_tick[m]); break
            if t_fill is None:
                continue
            mk = {}
            for h in HORIZ:
                j = int(np.searchsorted(bts, t_fill + h))
                j = min(j, len(bts) - 1)
                mk[h] = float((mid[j] - p_ent) * lado)
            out.append({"d": dd, "lado": lado, "lat": t_fill - t0,
                        "mk": mk})
    return out, len(g)


def main(argv=None):
    res = {}
    for dia in DIAS:
        rows, n_grade = simula_dia(dia)
        res[dia] = {"n_grade": n_grade, "d": {}}
        print(f"\n=== {dia}: grade={n_grade} ===")
        print(f"  {'d':>2s} {'n':>4s} {'fill%':>6s} "
              + " ".join(f"{'mk'+str(int(h)):>7s}" for h in HORIZ)
              + f" {'liq_2.56':>9s}")
        for dd in DIST:
            v = [x for x in rows if x["d"] == dd]
            if not v:
                continue
            fill_pct = 100 * len(v) / max(n_grade, 1)
            mks = [float(np.mean([x["mk"][h] for x in v])) for h in HORIZ]
            liq = mks[2] - CUSTO_PASSIVO          # mk30 menos custo passivo
            print(f"  {dd:2d} {len(v):4d} {fill_pct:6.1f} "
                  + " ".join(f"{m:+7.2f}" for m in mks)
                  + f" {liq:+9.2f}")
            res[dia]["d"][str(dd)] = {
                "n": len(v), "fill_pct": fill_pct,
                "mk": {str(int(h)): mks[idx] for idx, h in enumerate(HORIZ)},
                "liq30": liq,
            }
    with open(os.path.join(RAIZ, "research",
                           "estudo_fila_profundidade_2026-12-21.json"),
              "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/estudo_fila_profundidade_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
