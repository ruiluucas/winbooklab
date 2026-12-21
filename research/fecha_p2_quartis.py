"""Quartis de beta e slope_opp -> impacto R(500) do propagador (sinal ao
lado do fluxo), por dia. Mede E[(mid[t+500ticks]-mid[t]) * lado] nos
quartis, com o lado = sinal do ultimo tick.

Uso: .venv/bin/python research/fecha_p2_quartis.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import reteste_p2_logrv as R  # noqa: E402

DIAS = R.DIAS


def main(argv=None):
    out = {}
    for d in DIAS:
        prep = R.prepara_dia(d)
        rows = R.amostra(prep, 60)
        if not rows:
            continue
        mid = prep["mid"]
        b = np.array([r["beta"] for r in rows])
        sl = np.array([r["slope_opp"] for r in rows])
        # impacto do propagador: R(500 ticks) a partir do instante da obs,
        # assinado pelo lado do fluxo (slope_opp: lado oposto ao agressor ->
        # impacto eh do agressor; usamos |dP| com sinal do agressor = -sign)
        r500 = []
        for r in rows:
            i = r["i"]
            j = min(i + 500, len(mid) - 1)
            r500.append(float(abs(mid[j] - mid[i])))
        r500 = np.array(r500)
        qb = np.percentile(b, [25, 75])
        qs = np.percentile(sl, [25, 75])
        out[d] = {
            "beta_lo": float(np.mean(r500[b <= qb[0]])),
            "beta_hi": float(np.mean(r500[b >= qb[1]])),
            "slope_lo": float(np.mean(r500[sl <= qs[0]])),
            "slope_hi": float(np.mean(r500[sl >= qs[1]])),
        }
        print(f"{d} n={len(rows)} |R500| beta_lo {out[d]['beta_lo']:.1f} "
              f"beta_hi {out[d]['beta_hi']:.1f} | slope_lo "
              f"{out[d]['slope_lo']:.1f} slope_hi {out[d]['slope_hi']:.1f}")
    with open(os.path.join(RAIZ, "research",
                           "fecha_p2_quartis_2026-12-21.json"), "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
