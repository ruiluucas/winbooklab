from __future__ import annotations

"""Checagem 4 — Fase 0: |MLOFI5| nao-zero por Δmid==0 vs Δmid!=0 e as 4 linhas
faltantes do book (950.863 x 20 = 19.017.260 vs 19.017.256).

Uso: .venv/bin/python research/checa_fase0_final.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import exp_fragilidade_volatilidade as E  # noqa: E402

DIAS = E.DIAS


def main(argv=None):
    res: dict = {}
    churn_p50 = {}
    tick_p50 = {}
    print("=== |MLOFI5| nao-zero: Δmid == 0 (queue churn) vs Δmid != 0 ===")
    for dia in DIAS:
        d = D.le_dia(dia)
        bts = d["bts"]
        pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
        mid = (pa[:, 0] + pb[:, 0]) / 2.0
        dmid = np.diff(mid)
        dqb = np.diff(qb[:, :5], axis=0)
        dqa = np.diff(qa[:, :5], axis=0)
        w5 = np.array([1.0 / (k + 1) for k in range(5)])
        ml = (dqb - dqa) @ w5
        nz = ml != 0
        churn = nz & (dmid == 0)
        tickchg = nz & (dmid != 0)
        p50c = float(np.median(np.abs(ml[churn]))) if churn.sum() else 0.0
        p50t = float(np.median(np.abs(ml[tickchg]))) if tickchg.sum() else 0.0
        churn_p50[dia] = p50c
        tick_p50[dia] = p50t
        res[dia] = {
            "n_nz": int(nz.sum()),
            "frac_churn": float(churn.sum() / max(nz.sum(), 1)),
            "frac_tickchg": float(tickchg.sum() / max(nz.sum(), 1)),
            "p50_abs_churn": p50c,
            "p50_abs_tick": p50t,
        }
        print(f"  {dia}: n_nz={nz.sum():6d} churn={100*float(churn.sum()/max(nz.sum(),1)):5.1f}% "
              f"p50={p50c:.3f} | tick={100*float(tickchg.sum()/max(nz.sum(),1)):5.1f}% "
              f"p50={p50t:.3f}")

    # 4 linhas faltantes: procurar snapshots que nao tem 20 linhas
    print("\n=== snapshots com != 20 linhas no book ===")
    d = D.le_dia("2026-12-08")
    bts = d["bts"]
    # usar o leitor cru: D.le_book devolve o livro; contar linhas por ts
    bro = D.le_dia  # placeholder
    # contar diretamente via psycopg2
    import psycopg2  # noqa: PLC0415
    import sanitizacao as S  # noqa: PLC0415
    conn = psycopg2.connect(S._dsn())
    cur = conn.cursor()
    cur.execute("""select ts, count(*) from book group by ts
                   having count(*) <> 20 order by ts""")
    bad = cur.fetchall()
    print(f"  snapshots com != 20 linhas: {len(bad)}")
    for t, c in bad[:10]:
        print(f"    {t} -> {c} linhas")
    tot = sum(20 - c if c < 20 else c - 20 for _, c in bad)
    print(f"  total de linhas faltantes/sobrando vs 20/snap: {tot}")
    res["_snaps_nao_20"] = len(bad)
    res["_linhas_diff"] = tot
    res["_exemplos"] = [(str(t), int(c)) for t, c in bad[:10]]
    with open(os.path.join(RAIZ, "research",
                           "checa_fase0_final_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/checa_fase0_final_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
