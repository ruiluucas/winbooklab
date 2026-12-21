"""Tabelas secundarias do relatorio C (fill por quartil, C_SA por quartil,
queda bruto->passivo conservador, regimes de dia, B0/B1/B2).

Reporta FORA da regua (nao gasta trial).
"""
from __future__ import annotations

import os
import sys
import json

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if os.path.join(_RAIZ, "research") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research"))
if os.path.join(_RAIZ, "research", "agentes", "C") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research", "agentes", "C"))

import cache_loader as C  # noqa: E402
import eventos as E  # noqa: E402
from harness import avaliar as H  # noqa: E402
from harness import baselines as HB  # noqa: E402
from harness import deflacao as HD  # noqa: E402
from sim_fila import Pregao, simula_fila  # noqa: E402

DIAS = C.DIAS
REGIME = {"2026-12-08": "alta", "2026-12-09": "alta",
          "2026-12-10": "baixa", "2026-12-11": "baixa", "2026-12-14": "lateral"}


def q4(vals, cortes):
    v = np.asarray(vals, dtype=float)
    q = np.zeros(len(v), dtype=np.int8)
    q[v > cortes[0]] = 1
    q[v > cortes[1]] = 2
    q[v > cortes[2]] = 3
    return q


def main():  # noqa: PLR0912, PLR0915
    dias = {dd: Pregao(dd) for dd in DIAS}
    res = {}

    # ---- grade 30 s neutra: fill rate e C_SA por quartil de agressao (RAJADA 1s) ----
    grade_rows = {}
    for dd in DIAS:
        d = dias[dd]
        rows = []
        for (i, lado) in d.grade:
            fill, te, pe, q0 = simula_fila(d, i, lado, 5.0)
            if fill < 0:
                continue
            rows.append((i, int(lado), int(fill), float(te), float(pe), float(q0),
                         float(d.mid[i])))
        grade_rows[dd] = rows

    # C1 fill por quartil - quartis da rajada 1s no treino LODO
    print("== C1 fill por quartil de agressao (rajada 1s), LODO ==")
    c1 = {}
    for k in range(4):
        c1[k] = {"fill": [], "sa": {"1": [], "5": [], "30": []}, "n": []}
    for dd in DIAS:
        d = dias[dd]
        tr = np.concatenate([[E.rajada(dias[o], ii, 1.0) for (ii, _l) in dias[o].grade]
                             for o in DIAS if o != dd])
        cc = np.percentile(tr, [25, 50, 75])
        for r in grade_rows[dd]:
            i, lado, fill, te, pe, q0, m0 = r
            if fill != 1:
                continue
            ag = E.rajada(d, i, 1.0)
            q = int(0 if ag <= cc[0] else 1 if ag <= cc[1] else 2 if ag <= cc[2] else 3)
            c1[q]["n"].append(1)
            for h in (1, 5, 30):
                mf = E.mid_fut(d, te, h)
                if np.isfinite(mf):
                    c1[q]["sa"][str(h)].append(-(mf - m0) * lado)
        # fill (inclui nao-fills)
        fills = np.array([r[2] for r in grade_rows[dd]], dtype=float)
        agr = np.array([E.rajada(d, r[0], 1.0) for r in grade_rows[dd]], dtype=float)
        qf = q4(agr, cc)
        print(f"{dd} fill=" + " ".join(f"q{k}:{fills[qf==k].mean():.3f}" for k in range(4)))
    for k in range(4):
        c1[k]["fill"] = None
    # pooled fill por quartil (LODO por dia, pooled)
    print("\nfill pooled por quartil (LODO):")
    per = {k: [] for k in range(4)}
    for dd in DIAS:
        d = dias[dd]
        tr = np.concatenate([[E.rajada(dias[o], ii, 1.0) for (ii, _l) in dias[o].grade]
                             for o in DIAS if o != dd])
        cc = np.percentile(tr, [25, 50, 75])
        fills = np.array([r[2] for r in grade_rows[dd]], dtype=float)
        agr = np.array([E.rajada(d, r[0], 1.0) for r in grade_rows[dd]], dtype=float)
        qf = q4(agr, cc)
        for k in range(4):
            per[k].append(float(fills[qf == k].mean()))
    for k in range(4):
        print(f"q{k} fill media 5d={np.mean(per[k]):.3f}  por dia=" +
              "/".join(f"{x:.2f}" for x in per[k]))
    res["c1_fill_por_quartil"] = {str(k): {"media_5d": float(np.mean(per[k])),
                                           "por_dia": per[k]} for k in range(4)}

    # C_SA por quartil/h
    print("\nC_SA por quartil de rajada 1s (positivo = contra a ordem):")
    csa = {}
    for w in (0.1, 1.0):
        for h in (1.0, 5.0, 30.0):
            vals = {k: [] for k in range(4)}
            for dd in DIAS:
                d = dias[dd]
                tr = np.concatenate([[E.rajada(dias[o], ii, w) for (ii, _l) in dias[o].grade]
                                     for o in DIAS if o != dd])
                cc = np.percentile(tr, [25, 50, 75])
                for r in grade_rows[dd]:
                    i, lado, fill, te, pe, q0, m0 = r
                    if fill != 1:
                        continue
                    mf = E.mid_fut(d, te, h)
                    if not np.isfinite(mf):
                        continue
                    ag = E.rajada(d, i, w)
                    q = int(0 if ag <= cc[0] else 1 if ag <= cc[1] else 2 if ag <= cc[2] else 3)
                    vals[q].append(-(mf - m0) * lado)
            med = [float(np.mean(vals[k])) if vals[k] else float("nan") for k in range(4)]
            csa[f"w{w}_h{h}"] = med
            print(f"w={w} h={h:.0f}: " + " ".join(f"q{k}={med[k]:+.2f}" for k in range(4)))
    res["csa_quartil"] = csa

    # ---- regimes de dia: C3 bruto por dia / regime ----
    print("\n== C3 por dia e regime (h=30, exp=5) ==")
    c3reg = {}
    for dd in DIAS:
        tr = np.concatenate([[E.deseq(dias[o], ii) for ii in E.amostra(dias[o], 1.0)]
                             for o in DIAS if o != dd])
        tr = tr[np.isfinite(tr)]
        p90 = float(np.percentile(np.abs(tr), 90))
        d = dias[dd]
        idx, lado, forca = E.eventos_c3(d, p90, 1.0)
        br, liq, fills = [], [], []
        for j, i in enumerate(idx):
            fill, te, pe, q0 = simula_fila(d, i, int(lado[j]), 5.0)
            if fill < 0:
                continue
            fills.append(fill)
            if fill != 1:
                continue
            mf = E.mid_fut(d, te, 30.0)
            if not np.isfinite(mf):
                continue
            br.append((mf - pe) * int(lado[j]))
            liq.append((mf - pe) * int(lado[j]) - 2.5)
        c3reg[dd] = {"n": int(len(idx)), "fill": float(np.mean(fills)),
                     "bruto": float(np.mean(br)), "liq25": float(np.mean(liq)),
                     "regime": REGIME[dd]}
        print(f"{dd} {REGIME[dd]:8s} n={len(idx)} fill={np.mean(fills):.3f} "
              f"bruto30={np.mean(br):+.2f} liq25={np.mean(liq):+.2f}")
    res["c3_por_dia"] = c3reg

    # ---- B0/B1/B2 no C3 h=30 exp=5 (fora da regua: so comparacao) ----
    print("\n== B0/B1/B2 C3 h=30 ==")
    s, a, rot, tt = [], [], [], []
    for dd in DIAS:
        tr = np.concatenate([[E.deseq(dias[o], ii) for ii in E.amostra(dias[o], 1.0)]
                             for o in DIAS if o != dd])
        tr = tr[np.isfinite(tr)]
        p90 = float(np.percentile(np.abs(tr), 90))
        d = dias[dd]
        idx, lado, forca = E.eventos_c3(d, p90, 1.0)
        for j, i in enumerate(idx):
            fill, te, pe, q0 = simula_fila(d, i, int(lado[j]), 5.0)
            if fill != 1:
                continue
            mf = E.mid_fut(d, te, 30.0)
            if not np.isfinite(mf):
                continue
            s.append(float(lado[j])); a.append((mf - pe) * int(lado[j]))
            rot.append(dd); tt.append(float(d.bts[i]))
    bl = HB.baselines(np.asarray(s), np.asarray(a), np.asarray(rot), np.asarray(tt),
                      seed=0, n_b0=200, n_b2=20)
    print("ic_obs", round(bl["ic_obs"], 4), "B0", round(bl["p_vs_b0"], 3),
          "B1", round(bl["b1"]["ic_medio"], 4), "B2 p", round(bl["b2"]["p_valor"], 3))
    res["baselines_c3_h30"] = {"ic_obs": bl["ic_obs"], "p_vs_b0": bl["p_vs_b0"],
                               "b1": bl["b1"]["ic_medio"], "b2_p": bl["b2"]["p_valor"],
                               "bate_b1": bl["bate_b1"], "bate_b2": bl["bate_b2"]}

    with open(os.path.join(_RAIZ, "research", "agentes", "C", "secundario.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> secundario.json")


if __name__ == "__main__":
    raise SystemExit(main())
