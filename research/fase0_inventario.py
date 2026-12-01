"""FASE 0 — inventario, qualidade de dados e ANALISE DE PODER.

POR QUE ESTE SCRIPT VEM ANTES DE QUALQUER TESTE
    A pergunta que ele responde e: "os dados que tenho permitem detectar o
    efeito que procuro?". Se nao permitem, testar e desperdicar tempo e o
    resultado de qualquer teste sera ruido disfarcado.

    O calculo de poder e explicito: para detectar efeito de E pontos com
    desvio-padrao S, ao nivel 95% e poder 80%, precisa n = 2*(1.96+0.84)^2 *
    (S/E)^2 eventos INDEPENDENTES. Eventos intraday sao correlacionados, entao
    reporto tambem o n por DIA e quantos dias faltam.
"""
import json
import os
import sys

import psycopg  # psycopg3 (02/12/2026), era psycopg2

cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()

print("=" * 72)
print("FASE 0 — INVENTARIO E QUALIDADE")
print("=" * 72)

# ---- 1. volume e periodo ----
cur.execute("""
select count(*), min(ts), max(ts) from book where symbol='WINZ26'
""")
nb, ini, fim = cur.fetchone()
cur.execute("""
select count(*), count(*) filter (where lado_inferido <> 0),
       min(ts), max(ts) from tick where symbol='WINZ26'
""")
nt, nt_lado, ti, tf = cur.fetchone()

print(f"\nbook : {nb:,} linhas  {ini:%d/%m %H:%M} -> {fim:%d/%m %H:%M}")
print(f"tick : {nt:,} linhas  {ti:%d/%m %H:%M} -> {tf:%d/%m %H:%M}")
print(f"tick com agressor classificado: {nt_lado:,} ({100*nt_lado/nt:.1f}%)")

# ---- 2. snapshots por dia e cobertura ----
cur.execute("""
with s as (select date_trunc('day', ts)::date d, ts from book group by 1,2)
select d, count(*) snaps from s group by 1 order by 1
""")
print("\nsnapshots por dia:")
for d, n in cur.fetchall():
    print(f"  {d}: {n:>7,}")

# ---- 3. latencia tick -> book (alinhamento temporal) ----
# para cada tick, o snapshot de book mais proximo ANTES dele
cur.execute("""
with t as (select ts, last from tick where symbol='WINZ26' and last>0
           order by ts limit 50000)
select avg(extract(epoch from (t.ts - b.ts)))::numeric(8,4),
       percentile_cont(0.5) within group (order by extract(epoch from (t.ts - b.ts))),
       percentile_cont(0.95) within group (order by extract(epoch from (t.ts - b.ts)))
from t cross join lateral (
  select ts from book where symbol='WINZ26' and ts <= t.ts
  order by ts desc limit 1) b
""")
lag_med, lag_p50, lag_p95 = cur.fetchone()
print(f"\nlatencia tick -> snapshot de book anterior: "
      f"media {lag_med}s · p50 {lag_p50:.3f}s · p95 {lag_p95:.3f}s")

# ---- 4. ANALISE DE PODER ----
print("\n" + "=" * 72)
print("ANALISE DE PODER")
print("=" * 72)

# retorno futuro em varios horizontes, medido no proprio tick
for H in (30, 60, 120):
    cur.execute("""
    with t as (
      select ts, last, row_number() over (order by ts) rn
      from tick where symbol='WINZ26' and last>0
    )
    select stddev(r), count(r) from (
      select a.last - b.last r
      from t a join t b on b.rn = a.rn + %s
      where a.last > 0 and b.last > 0
    ) x
    """, (H,))
    sd, n = cur.fetchone()
    if sd is None:
        continue
    n_req = 2 * (1.96 + 0.84) ** 2 * (sd / 5.0) ** 2   # efeito de 5 pts
    print(f"\nhorizonte {H} ticks: desvio-padrao do retorno = {float(sd):.1f} pts "
          f"({n} obs)")
    print(f"  n necessario para detectar 5 pts: {n_req:,.0f} eventos independentes")
    print(f"  n necessario para detectar 10 pts: {n_req/4:,.0f}")

# ---- 5. eventos independentes por dia ----
# proxy: quantas vezes o preco muda de nivel no dia (cada mudanca e um evento)
cur.execute("""
with m as (
  select date_trunc('day', ts)::date d, preco,
         lag(preco) over (partition by date_trunc('day', ts)::date order by ts) ant
  from book where symbol='WINZ26' and lado=2
)
select d, count(*) filter (where preco <> ant and ant is not null) mudancas
from m group by 1 order by 1
""")
print("\nmudancas de preco por dia (proxy de eventos independentes):")
tot = 0
dias = 0
for d, n in cur.fetchall():
    print(f"  {d}: {n:>6,}")
    tot += n
    dias += 1
print(f"  media: {tot//max(1,dias):,} por dia")

# ---- 6. conclusao ----
print("\n" + "=" * 72)
print("VEREDITO DA FASE 0")
print("=" * 72)
print(f"""
dias de book: {dias}
eventos por dia (proxy): ~{tot//max(1,dias):,}
dias necessarios p/ 5 pts: {n_req/max(1,tot//max(1,dias)):.1f}
""")
cn.close()
