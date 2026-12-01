"""roda_a9_comparativo.py — A9 com o mid CERTO vs o mid ANTIGO (bolado).

POR QUE ESTE SCRIPT EXISTE
    A `roda_a9_dia.py` monta o mid assim:

        select date_trunc('second', ts) s,
               max(case when lado=2 then preco end) bid,
               min(case when lado=1 then preco end) ask
        from book ... group by 1

    Um segundo tem ~10 snapshots. `max`/`min` por lado pegam, cada um, o valor
    extremo do segundo inteiro — de SNAPSHOTS DIFERENTES. Quando o book anda
    entre snapshots, o mid sai de pedaços que nunca coexistiram.

    Medido no dia 16/11: 14.305 de 21.118 segundos (67,7%) com mid errado,
    erro médio 2,47 pontos, desvio 3,52, máximo 40.

    Este script roda a MESMA SessaoA9 com as duas séries e compara o resultado.

USO
    WBL_RESEARCH_DSN=... env -u PYTHONPATH python research/roda_a9_comparativo.py --dia 16
"""
import argparse
import json
import os
import sys

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core", "python"))
# SessaoA9 (aplicacao/sessao.py) é a classe que gerou os números documentados
# (−938,6 pts). MotorA9 (estrategia.py) é OUTRA implementação, com alvo/stop
# próprios — usar a errada produz resultado que não conversa com o registro.
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.a9 import zonas_de  # noqa: E402,F401

MID_ANTIGO = """
  with m as (
    select date_trunc('second', ts) s,
           max(case when lado=2 then preco end) bid,
           min(case when lado=1 then preco end) ask
    from book where symbol='WINZ26' and ts>=%s and ts<%s::date+1
    group by 1)
  select s,(bid+ask)/2.0 from m where bid is not null and ask is not null order by s
"""

MID_CERTO = """
  with s as (
    select distinct ts from book
    where symbol='WINZ26' and ts>=%s and ts<%s::date+1),
  r as (
    select ts, row_number() over (partition by date_trunc('second',ts) order by ts) k,
           count(*) over (partition by date_trunc('second',ts)) n from s)
  select date_trunc('second', bk.ts) seg,
         (max(case when lado=2 then preco end)+min(case when lado=1 then preco end))/2.0
  from book bk join r on r.ts=bk.ts
  where r.k=(r.n+1)/2
  group by 1 order by 1
"""


def roda(cur, dia, sql_mid, tk):
    cur.execute(sql_mid, (dia, dia))
    bk = cur.fetchall()
    mids = [float(r[1]) for r in bk]
    if not mids:
        return None
    ev = [(r[0], "b", r[1]) for r in bk]
    ev += [(r[0], "t", (r[1], r[2], r[3] or 0)) for r in tk]
    ev.sort(key=lambda x: x[0])

    s = SessaoA9("WINZ26", modo="paper")
    s.ligar("paper")
    corte = len(mids) // 2
    s.aquecer(mids[:corte])
    base = bk[corte][0] if corte < len(bk) else bk[-1][0]

    t0 = None
    for ts, tipo, val in ev:
        if ts < base:
            continue
        if t0 is None:
            t0 = ts
        dt = (ts - t0).total_seconds()
        if tipo == "b":
            s.empurra(val, ts=1.0e9 + dt)
        else:
            _last, _vol, lado = val
            s.empurra_tick(1.0e9 + dt, +1 if lado == 2 else (-1 if lado == 1 else 0), _vol)
        s.passo()
    return s.estado()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dia", default="16")
    ap.add_argument("--saida", default="/tmp/a9_comparativo.json")
    a = ap.parse_args()
    dia = f"2026-11-{a.dia.zfill(2)}"

    cn = psycopg.connect(DSN, connect_timeout=15)
    cur = cn.cursor()
    cur.execute(
        """select ts,last,volume,lado_inferido from tick
           where symbol='WINZ26' and ts>=%s and ts<%s::date+1
             and last is not null and last>0 order by ts""",
        (dia, dia),
    )
    tk = cur.fetchall()

    out = {"dia": dia}
    for nome, sql in (("antigo", MID_ANTIGO), ("certo", MID_CERTO)):
        e = roda(cur, dia, sql, tk)
        if e is None:
            out[nome] = None
            continue
        tr = e["trades"]
        tot = sum(t["pnl"] for t in tr)
        out[nome] = {
            "trades": len(tr),
            "pts": round(tot, 1),
            "pts_op": round(tot / len(tr), 2) if tr else None,
            "alvo": e["alvo"],
            "stop": e["stop"],
            "pernadas": e.get("pernadas"),
            "lista": [
                {"n": k, "entrada": round(t["entrada"], 1), "saida": round(t["saida"], 1),
                 "pnl": round(t["pnl"], 1), "dir": t.get("direcao")}
                for k, t in enumerate(tr)
            ],
        }
        print(f"  {nome:>6}: {len(tr):3d} trades | {tot:8.1f} pts | "
              f"alvo={e['alvo']} stop={e['stop']}", flush=True)

    json.dump(out, open(a.saida, "w"), indent=1)
    cn.close()
    print(f"\n{a.saida}")


if __name__ == "__main__":
    main()