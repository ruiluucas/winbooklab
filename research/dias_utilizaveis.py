"""Dias utilizaveis: tick E book com bloco continuo >= 10 min, sobrepostos.

POR QUE NAO BASTA CONTAR LINHAS
    Um dia pode ter 50 mil linhas de book mas concentradas em 20 minutos, e
    400 mil de tick espalhadas em 8 horas. Para um event study que usa os dois
    (volume executado para zonas, profundidade para contexto), o dia precisa
    ter os DOIS lados simultaneamente por tempo suficiente.

    O criterio e o mesmo ja acordado com o Rui: bloco continuo >= 10 min,
    buraco > 60 s quebra o bloco. Aqui aplico aos dois fluxos e pego a
    INTERSECAO.
"""
import os
import sys

import psycopg  # psycopg3 (02/12/2026), era psycopg2

MIN_BLOCO_S = 600      # 10 min
TOL = 60               # buraco > 60 s quebra bloco

cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()


def blocos(tabela, dia):
    """Lista de (inicio, fim) de blocos continuos de uma tabela num dia."""
    cur.execute(
        f"""select ts from {tabela}
            where symbol='WINZ26' and ts >= %s and ts < %s::date + 1
            order by ts""",
        (dia, dia),
    )
    ts = [r[0] for r in cur.fetchall()]
    if not ts:
        return []
    out, ini, ant = [], ts[0], ts[0]
    for t in ts[1:]:
        if (t - ant).total_seconds() > TOL:
            out.append((ini, ant))
            ini = t
        ant = t
    out.append((ini, ant))
    return [(a, b) for a, b in out if (b - a).total_seconds() >= MIN_BLOCO_S]


def interseca(ba, bb):
    """Blocos que existem nos dois fluxos ao mesmo tempo."""
    out = []
    for a1, b1 in ba:
        for a2, b2 in bb:
            ini = max(a1, a2)
            fim = min(b1, b2)
            if (fim - ini).total_seconds() >= MIN_BLOCO_S:
                out.append((ini, fim))
    return out


# ---- dias que tem dados em qualquer tabela ----
cur.execute("""
select distinct date_trunc('day', ts)::date d from book where symbol='WINZ26'
union
select distinct date_trunc('day', ts)::date from tick where symbol='WINZ26'
order by 1
""")
dias = [r[0] for r in cur.fetchall()]

print(f"criterio: bloco >= {MIN_BLOCO_S//60} min nos DOIS fluxos · buraco > {TOL}s\n")
print(f"{'dia':12s} {'book':>16s} {'tick':>16s} {'AMBOS':>16s} {'horas':>7s}")
print("-" * 76)

total_util = 0.0
uteis = []
for d in dias:
    bb = blocos("book", d)
    bt = blocos("tick", d)
    bi = interseca(bb, bt)
    hb = sum((b - a).total_seconds() for a, b in bb) / 3600
    ht = sum((b - a).total_seconds() for a, b in bt) / 3600
    hi = sum((b - a).total_seconds() for a, b in bi) / 3600
    total_util += hi
    if hi >= 0.5:      # pelo menos meia hora dos dois
        uteis.append((d, hi, len(bi)))
    print(f"{str(d):12s} {len(bb):>3d} bl {hb:>8.1f}h {len(bt):>3d} bl {ht:>8.1f}h "
          f"{len(bi):>3d} bl {hi:>8.1f}h")

print("-" * 76)
print(f"\ndias com >= 0,5 h de tick+book simultaneos: {len(uteis)}")
for d, h, n in uteis:
    print(f"  {d}: {h:.1f} h em {n} bloco(s)")
print(f"\ntotal de horas utilizaveis: {total_util:.1f} h")

# ---- por que os dias ruins falharam ----
print("\ndiagnostico dos dias perdidos:")
for d in dias:
    bb = blocos("book", d)
    bt = blocos("tick", d)
    bi = interseca(bb, bt)
    hi = sum((b - a).total_seconds() for a, b in bi) / 3600
    if hi < 0.5:
        hb = sum((b - a).total_seconds() for a, b in bb) / 3600
        ht = sum((b - a).total_seconds() for a, b in bt) / 3600
        print(f"  {d}: book {hb:.1f}h · tick {ht:.1f}h · simultaneo {hi:.1f}h")
        if hb < 0.5:
            print(f"      FALTA BOOK")
        elif ht < 0.5:
            print(f"      FALTA TICK")
        else:
            print(f"      FLUXOS NAO COINCIDEM")

cn.close()
