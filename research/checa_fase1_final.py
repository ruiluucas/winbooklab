from __future__ import annotations

"""Checagem final Fase 1:
(a) qual serie o acf1 usa (lado do agressor do tick)
(b) acf1 + beta juntos superam acf1 isolado (LODO)?
(c) beta com OFI CKS (correto) x beta com dQ naive (usado)

Uso: .venv/bin/python research/checa_fase1_final.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import fase1_fragilidade_rv as F1  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402

DIAS = F1.DIAS


def main(argv=None):
    print("(a) acf1 usa: lado do agressor do tick (lad), nao dmid nem MLOFI5")
    print("(b) LODO: acf1 isolado vs acf1+beta vs beta isolado (h=60s)")
    por = {d: F1.barras_fixas(d) for d in DIAS}
    for d in DIAS:
        b = np.array([x["beta"] for x in por[d]])
        print(f"  {d} beta p10/50/90 {np.percentile(b,10):.4f}/"
              f"{np.percentile(b,50):.4f}/{np.percentile(b,90):.4f}")
    # LODO com 2 features
    for cols in (["beta"], ["hawkes"], ["beta", "hawkes"]):
        print(f"\n  cols={cols}")
        for td in DIAS:
            tr = []; te = []
            for d in DIAS:
                bs = por[d]
                hb = 1
                for i in range(3, len(bs) - hb):
                    row = [1.0, bs[i - 1]["rv"], bs[i - 2]["rv"], bs[i - 3]["rv"],
                           bs[i][cols[0]]] + [bs[i][c] for c in cols[1:]]
                    y = bs[i + hb]["rv"]
                    (te if d == td else tr).append((row, y))
            Xtr = np.array([r[0] for r in tr]); ytr = np.array([r[1] for r in tr])
            Xte = np.array([r[0] for r in te]); yte = np.array([r[1] for r in te])
            bb, *_ = np.linalg.lstsq(Xtr[:, :4], ytr, rcond=None)
            bf, *_ = np.linalg.lstsq(Xtr, ytr, rcond=None)
            pb = Xte[:, :4] @ bb; pf = Xte @ bf
            ss = float(np.sum((yte - yte.mean()) ** 2))
            r2b = 1 - float(np.sum((yte - pb) ** 2)) / ss
            r2f = 1 - float(np.sum((yte - pf) ** 2)) / ss
            print(f"    {td} R2base {r2b:.3f} -> R2 {r2f:.3f} (d {r2f-r2b:+.3f})")
    print("\n(c) beta com OFI CKS correto (h=60s):")
    for d in DIAS:
        bs = por[d]
        # recomputar beta usando ofi_nivel na barra
        d0 = D.le_dia(d)
        bts = d0["bts"]
        pb, qb, pa, qa = D._book_arrays(d0["bro"], bts)
        mid = (pa[:, 0] + pb[:, 0]) / 2.0
        ofi = D.ofi_nivel(pb, qb, pa, qa, 5)
        sod = np.array([F1._sod(t) for t in bts])
        sel = (sod >= F1.SOD_LO) & (sod <= F1.SOD_HI)
        idx = np.where(sel)[0]
        ts = bts[idx]
        ok = []
        for b in bs:
            i0 = int(np.searchsorted(ts, b["t"]))
            i1 = int(np.searchsorted(ts, b["t"] + 60))
            if i1 - i0 < 5:
                continue
            dm = np.diff(mid[idx[i0] + 1:idx[i1] + 1] if i1 + 1 <= len(idx) else mid[idx[i0]+1:])
            o = ofi[idx[i0]:idx[i1]]
            if len(o) > 2 and np.var(o) > 0:
                ok.append(float(np.cov(dm[:len(o)], o)[0, 1] / np.var(o)))
        print(f"  {d}: n={len(ok)} beta_CKS p10/50/90 "
              f"{np.percentile(ok,10):.2f}/{np.percentile(ok,50):.2f}/"
              f"{np.percentile(ok,90):.2f} frac>0 {np.mean(np.array(ok)>0):.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
