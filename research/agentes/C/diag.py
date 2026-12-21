"""Diagnostico pre-ledger do Agente C (fill, C_SA, reversao, expiracao)."""
from __future__ import annotations

import os
import sys
import time

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if os.path.join(_RAIZ, "research") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research"))
if os.path.join(_RAIZ, "research", "agentes", "C") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research", "agentes", "C"))

import cache_loader as C  # noqa: E402
import eventos as E  # noqa: E402
from sim_fila import Pregao, simula_fila  # noqa: E402


def amostra_por_dia(dias):
    return {dd: E.amostra(dias[dd], 1.0) for dd in C.DIAS}


def main():  # noqa: PLR0912, PLR0915
    t0 = time.time()
    dias = {dd: Pregao(dd) for dd in C.DIAS}
    print("load", round(time.time() - t0, 1), flush=True)

    # ---------- C1/C2: grade 30 s neutra, expiracao 5 s ----------
    print("\n== C1/C2: grade 30 s neutra, exp 5 s ==")
    # precalcula por dia: (i, lado, fill, t_exec, p_ent, q0, mid0)
    ev = {}
    for dd in C.DIAS:
        d = dias[dd]
        rows = []
        for (i, lado) in d.grade:
            fill, t_exec, p_ent, q0 = simula_fila(d, i, lado, 5.0)
            if fill < 0:
                continue
            rows.append((i, lado, fill, t_exec, p_ent, q0, float(d.mid[i])))
        ev[dd] = rows
        fr = np.mean([r[2] for r in rows])
        print(f"{dd} n={len(rows)} fill={fr:.3f}", flush=True)

    print("\nfill por quartil de agressao (rajada 1 s), LODO:")
    for k in range(4):
        pass
    agg = {}
    for dd in C.DIAS:
        d = dias[dd]
        tr = np.concatenate([[E.rajada(dias[o], ii, 1.0) for (ii, _l) in dias[o].grade]
                             for o in C.DIAS if o != dd])
        cc = np.percentile(tr, [25, 50, 75])
        agr = np.array([E.rajada(d, r[0], 1.0) for r in ev[dd]], dtype=float)
        q = np.zeros(len(agr), dtype=np.int8)
        q[agr > cc[0]] = 1; q[agr > cc[1]] = 2; q[agr > cc[2]] = 3
        fills = np.array([r[2] for r in ev[dd]], dtype=float)
        for k in range(4):
            m = q == k
            agg.setdefault(k, []).append(float(fills[m].mean()) if m.any() else np.nan)
        print(dd, [round(float(fills[q == k].mean()), 3) if (q == k).any() else None for k in range(4)])
    print("media 5d", {k: round(float(np.nanmean(v)), 3) for k, v in agg.items()})

    # ---------- C2: C_SA por quartil de rajada ----------
    print("\n== C2 C_SA (positivo = contra a ordem) por quartil de rajada ==")
    for w in E.RAJADAS:
        for h in E.HORIZ_SA:
            vals = {}
            for dd in C.DIAS:
                d = dias[dd]
                tr = np.concatenate([[E.rajada(dias[o], ii, w) for (ii, _l) in dias[o].grade]
                                     for o in C.DIAS if o != dd])
                cc = np.percentile(tr, [25, 50, 75])
                rr = []
                for r in ev[dd]:
                    if r[2] != 1:
                        continue
                    mf = E.mid_fut(d, r[3], h)
                    if not np.isfinite(mf):
                        continue
                    rr.append((E.rajada(d, r[0], w), (mf - r[4]) * (-r[1])))
                q = np.zeros(len(rr), dtype=np.int8)
                arr = np.array([x[0] for x in rr], dtype=float)
                q[arr > cc[0]] = 1; q[arr > cc[1]] = 2; q[arr > cc[2]] = 3
                sa = np.array([x[1] for x in rr])
                for k in range(4):
                    m = q == k
                    vals.setdefault(k, []).append(float(sa[m].mean()) if m.any() else np.nan)
            print(f"w={w} h={h}: " + " ".join(
                f"q{k}={np.nanmean(vals.get(k, [np.nan])):+.2f}" for k in range(4)))

    # ---------- C3: extremo |I-0.5| p90 treino, sinal contrario ----------
    print("\n== C3 reversao |I-0.5| p90 (LODO), exp 5 s ==")
    for h in E.HORIZONTES:
        out = {}
        for dd in C.DIAS:
            tr = np.concatenate([[E.deseq(dias[o], ii) for ii in E.amostra(dias[o], 1.0)]
                                 for o in C.DIAS if o != dd])
            tr = tr[np.isfinite(tr)]
            p90 = float(np.percentile(np.abs(tr), 90)) if len(tr) else 0.1
            d = dias[dd]
            idx, lado, forca = E.eventos_c3(d, p90, 1.0)
            fills, rets = [], []
            for j, i in enumerate(idx):
                fill, t_exec, p_ent, q0 = simula_fila(d, i, int(lado[j]), 5.0)
                if fill < 0:
                    continue
                fills.append(fill)
                if fill == 1:
                    mf = E.mid_fut(d, t_exec, h)
                    if np.isfinite(mf):
                        rets.append((mf - p_ent) * int(lado[j]))
            out[dd] = (len(idx), float(np.mean(fills)) if fills else np.nan,
                       float(np.mean(rets)) if rets else np.nan)
            print(f"h={h} {dd} n={len(idx)} p90={p90:.3f} fill={out[dd][1]:.3f} bruto={out[dd][2]:+.2f}")
        print(f"h={h} media bruto={np.nanmean([out[dd][2] for dd in C.DIAS]):+.2f}")

    # ---------- C4: expiracao 2/5/10/15 ----------
    print("\n== C4 expiracao (mesmo sinal C3, h=30, 5 dias) ==")
    for exp in E.EXPIRACOES:
        row = []
        for dd in C.DIAS:
            tr = np.concatenate([[E.deseq(dias[o], ii) for ii in E.amostra(dias[o], 1.0)]
                                 for o in C.DIAS if o != dd])
            p90 = float(np.percentile(np.abs(tr[np.isfinite(tr)]), 90))
            d = dias[dd]
            idx, lado, forca = E.eventos_c3(d, p90, 1.0)
            fills, rets = [], []
            for j, i in enumerate(idx):
                fill, t_exec, p_ent, q0 = simula_fila(d, i, int(lado[j]), exp)
                if fill < 0:
                    continue
                fills.append(fill)
                if fill == 1:
                    mf = E.mid_fut(d, t_exec, 30.0)
                    if np.isfinite(mf):
                        rets.append((mf - p_ent) * int(lado[j]))
            row.append((float(np.mean(fills)), float(np.mean(rets)) if rets else np.nan))
        print(f"exp={exp:4.0f} fill=" + "/".join(f"{x[0]:.3f}" for x in row) +
              " bruto30=" + "/".join(f"{x[1]:+.2f}" for x in row))
    print("\nmin", round((time.time() - t0) / 60, 1))


if __name__ == "__main__":
    raise SystemExit(main())
