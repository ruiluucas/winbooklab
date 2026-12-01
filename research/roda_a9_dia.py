"""Roda o A9 completo (book + fita) por dia e salva os trades em JSON.

POR QUE FORA DO execute_code
    `SessaoA9._recalcula()` refaz `zigzag` + `zonas_de` sobre `mids_dia` a cada
    mid novo — é O(n²). Medido: ~2min30 por sessão. Rodar os 3 dias no mesmo
    kernel estoura qualquer timeout, então cada dia é um processo.
"""
import sys, os, json
sys.path.insert(0, '/app/python')
import psycopg  # psycopg3 (02/12/2026), era psycopg2
from winbookcore.aplicacao.sessao import SessaoA9
from winbookcore.dominio.a9 import zonas_de

dia = sys.argv[1]
saida = sys.argv[2]

cn = psycopg.connect(os.environ["DSN"], connect_timeout=5)
cur = cn.cursor()

cur.execute("""
    with m as (
      select date_trunc('second', ts) s,
             max(case when lado=2 then preco end) bid,
             min(case when lado=1 then preco end) ask
      from book where symbol='WINZ26' and ts>=%s and ts<%s::date+1
      group by 1)
    select s,(bid+ask)/2.0 from m where bid is not null and ask is not null order by s
""", (dia, dia))
bk = cur.fetchall()

cur.execute("""select ts,last,volume,lado_inferido from tick
               where symbol='WINZ26' and ts>=%s and ts<%s::date+1
               and last is not null and last>0 order by ts""", (dia, dia))
tk = cur.fetchall()

mids = [r[1] for r in bk]
horas = [r[0].strftime('%H:%M:%S') for r in bk]

ev = [(r[0], 'b', r[1]) for r in bk]
ev += [(r[0], 't', (r[1], r[2], r[3] or 0)) for r in tk]
ev.sort(key=lambda x: x[0])

s = SessaoA9('WINZ26', modo='paper')
s.ligar('paper')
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
    if tipo == 'b':
        s.empurra(val, ts=1.0e9 + dt)
    else:
        last, vol, lado = val
        s.empurra_tick(1.0e9 + dt, +1 if lado == 2 else (-1 if lado == 1 else 0), vol)
    s.passo()

e = s.estado()
res = {
    "dia": dia,
    "mids": mids,
    "horas": horas,
    "trades": e["trades"],
    "zonas": zonas_de(mids),
    "alvo": e["alvo"],
    "stop": e["stop"],
    "pernadas": e["pernadas"],
}
json.dump(res, open(saida, 'w'))
tot = sum(t['pnl'] for t in e['trades'])
print(f"{dia}: {len(e['trades']):3d} trades | {tot:8.0f} pts | alvo {e['alvo']} stop {e['stop']}", flush=True)
cn.close()
