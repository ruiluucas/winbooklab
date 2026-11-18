"""Diagnostico da divergencia core x referencia do A9.

Compara, no MESMO dia de dados, as tres definicoes que entraram na conta:

  R (referencia)  grade_frequencia.py + analise_a7.zonas_expansivas
  J (JS legado)   win-book-lab/app/lib/estrategia.js  (zonasDe em janela de 6000)
  C (core novo)   winbookcore/estrategia.py (zonas_de em deque JAN_MEMORIA=6000)

Uso: /home/rui/Projetos/quant-lab/.venv/bin/python scripts/auditoria/diag_divergencia.py 2026-11-18
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(AQUI, "..", "..", "core", "python")))
sys.path.insert(0, AQUI)

import audita_a9_core as A  # noqa: E402
from winbookcore import estrategia as est  # noqa: E402

sys.path.insert(0, "/home/rui/Projetos/win-estrategia/scripts")
import psycopg2  # noqa: E402


def zonas_expansivas(snaps, densidade=1.5, minimo=3, passo_seg=60):
    """Copia fiel de analise_a7.zonas_expansivas + db.zonas_de (tempo por preco)."""
    import numpy as np
    import pandas as pd

    def zonas_de_db(s, tick_size=5, densidade=1.5, minimo=3):
        preco = np.round(s.mid.values / tick_size).astype(int) * tick_size
        dt = s.t.diff().dt.total_seconds().fillna(0).clip(upper=1.0).values
        tempo = pd.Series(dt).groupby(preco).sum()
        if not len(tempo):
            return []
        esperado = len(s) * 0.1 / len(tempo)
        forte = tempo[tempo > esperado * densidade].sort_index()
        zonas, atual = [], []
        for p in forte.index:
            if atual and p - atual[-1] > tick_size * 2:
                zonas.append(atual)
                atual = []
            atual.append(p)
        if atual:
            zonas.append(atual)
        return [z for z in zonas if len(z) >= minimo]

    import pandas as pd
    df = pd.DataFrame(snaps, columns=["t", "mid"]).sort_values("t").reset_index(drop=True)
    out = []
    prox = df.t.iloc[0]
    for i in range(len(df)):
        t = df.t.iloc[i]
        if t < prox:
            continue
        prox = t + pd.Timedelta(seconds=passo_seg)
        passado = df.iloc[: i + 1]
        if len(passado) < 100:
            continue
        for z in zonas_de_db(passado):
            out.append(dict(t_ref=t, lo=min(z), hi=max(z)))
    return out


def main(dia):
    snaps = A.carrega_mids(dia)
    t = [s[0] for s in snaps]
    mids = [s[1] for s in snaps]
    print(f"=== {dia}: {len(mids)} snaps, mid {min(mids):.0f}..{max(mids):.0f} ===")

    # --- pernadas / percentis
    amps = est.zigzag(mids, est.FILTRO_ZIG)
    print(f"\npernadas (core, dia inteiro)={len(amps)} "
          f"p30={est.pct(amps, 30):.1f} p50={est.pct(amps, 50):.1f} p60={est.pct(amps, 60):.1f}")

    # --- zonas CORE na janela curta, no FIM do dia
    z_curto = est.zonas_de(mids[-est.JAN_MEMORIA:])
    print(f"\nzonas CORE (janela 6000, fim do dia): {z_curto}")
    # --- zonas CORE no dia inteiro
    z_dia = est.zonas_de(mids)
    print(f"zonas CORE (dia inteiro): {len(z_dia)} -> {z_dia[:4]}...")
    # --- zonas referencia (expansivas, tempo por preco)
    zr = zonas_expansivas(snaps)
    print(f"zonas EXPANSIVAS (referencia): {len(zr)} registros")
    if zr:
        import pandas as pd
        d = pd.DataFrame(zr)
        print(f"  faixa lo {d.lo.min():.0f}..{d.lo.max():.0f} | n instantes {d.t_ref.nunique()}")

    # --- cobertura temporal das zonas
    def cobertura(zonas, label):
        import pandas as pd
        if not zonas:
            print(f"  {label}: SEM ZONAS")
            return
        d = pd.DataFrame(zonas, columns=["lo", "hi"])
        print(f"  {label}: n={len(d)} lo {d.lo.min():.0f}..{d.hi.max():.0f} "
              f"| cobre {100 * (d.hi - d.lo).sum() / (max(mids) - min(mids) + 1):.0f}% da amplitude do dia")

    cobertura(z_curto, "CORE 6000")
    cobertura(z_dia, "CORE dia")
    cobertura([(r["lo"], r["hi"]) for r in zr], "REF expansiva")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026-11-18")
