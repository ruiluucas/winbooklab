from __future__ import annotations

"""Auditoria 2 e 3: simetria compra/venda, formula do markout 30 s,
premissas de B (expiracao, cancelamento vs trade, catch-up) e C_SA por
quartil de rajada (100 ms / 1 s).

Uso: .venv/bin/python research/audita_chk2.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import checa_fase2_cross_wait as C2  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402

DIAS = C2.DIAS


def main(argv=None):
    res = {}
    for dia in DIAS:
        rows = C2.simula(dia)
        n1 = sum(1 for r in rows if r["lado"] > 0)
        n2 = sum(1 for r in rows if r["lado"] < 0)
        # markout A por lado e formula
        a_c = [r["mkA"][60.0] for r in rows if r["lado"] > 0]
        a_v = [r["mkA"][60.0] for r in rows if r["lado"] < 0]
        print(f"\n=== {dia} n={len(rows)} compra={n1} venda={n2} ===")
        print(f"  IS_A mean {np.mean([r['A'] for r in rows]):+.2f} "
              f"| IS_B {np.mean([r['B'] for r in rows]):+.2f} "
              f"| IS_C {np.mean([r['C'] for r in rows]):+.2f}")
        print(f"  mkA(60s) compra {np.mean(a_c):+.2f} venda {np.mean(a_v):+.2f}")
        # B-A e C-B
        print(f"  B-A {np.mean([r['B']-r['A'] for r in rows]):+.2f} "
              f"| C-B {np.mean([r['C']-r['B'] for r in rows]):+.2f}")
        res[dia] = {"n": len(rows), "n_c": n1, "n_v": n2,
                    "IS_A": float(np.mean([r["A"] for r in rows])),
                    "IS_B": float(np.mean([r["B"] for r in rows])),
                    "IS_C": float(np.mean([r["C"] for r in rows])),
                    "cm_B": float(np.mean([r["B"] - r["A"] for r in rows])),
                    "cm_CB": float(np.mean([r["C"] - r["B"] for r in rows]))}
    with open(os.path.join(RAIZ, "research",
                           "audita_chk2_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/audita_chk2_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
