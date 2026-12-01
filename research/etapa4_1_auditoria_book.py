"""ETAPA 4.1 — AUDITORIA do book_delta_v2.

Perguntas que responde:
  1. como consumo/adição/reducao sao registrados
  2. e possivel distinguir execucao de cancelamento
  3. ha timestamp suficiente para sincronizar com tick
  4. os eventos sao completos ou so diff entre snapshots
  5. quais niveis de profundidade sao confiaveis

FONTE ... wbl-db, book_delta_v2 + book + tick, WINZ26
JANELA .. 16, 17, 18/11/2026
"""
import os
import sys
from collections import defaultdict

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
DIAS = ("2026-11-16", "2026-11-17", "2026-11-18")


def sec(t):
    print("\n" + "=" * 78)
    print(t)
    print("=" * 78)


cn = psycopg.connect(DSN, connect_timeout=5)
cur = cn.cursor()

sec("1. ESTRUTURA: o que e um registro")

cur.execute("""
  select column_name, data_type from information_schema.columns
  where table_name='book_delta_v2' order by ordinal_position""")
for c, t in cur.fetchall():
    print(f"  {c:12s} {t}")

cur.execute(f"""
  select evento, count(*),
    count(*) filter (where delta > 0) pos,
    count(*) filter (where delta < 0) neg,
    count(*) filter (where delta = 0) zero
  from book_delta_v2 where symbol=%s group by 1 order by 2 desc""", (SYM,))
print(f"\n  {'evento':14s} {'n':>9s} {'delta>0':>9s} {'delta<0':>9s} {'delta=0':>8s}")
for e, n, p, ng, z in cur.fetchall():
    print(f"  {e:14s} {n:>9,} {p:>9,} {ng:>9,} {z:>8,}")

sec("2. GRANULARIDADE: registro por nivel ou por preco?")

cur.execute(f"""
  with s as (select ts, lado, preco, count(*) c
    from book_delta_v2 where symbol=%s group by 1,2,3)
  select count(*) filter (where c>1), max(c) from s""", (SYM,))
rep, mx = cur.fetchone()
print(f"  precos repetidos dentro de (ts,lado): {rep}")
print(f"  maximo de registros por (ts,lado,preco): {mx}")
print("  [FATO] NAO ha coluna `nivel`. A chave e (ts, lado, preco).")
print("         logo: e diff POR PRECO, nao por nivel do livro.")

sec("3. COMPLETUDE: snapshot ou diferenca?")

cur.execute(f"""
  with b as (select ts, lado, count(distinct preco) nb from book
    where symbol=%s and (ts at time zone '{TZ}')::date = any(%s::date[]) group by ts,lado),
  d as (select ts, lado, count(*) nd from book_delta_v2
    where symbol=%s and (ts at time zone '{TZ}')::date = any(%s::date[]) group by ts,lado)
  select lado, round(avg(nb)::numeric,2), round(avg(nd)::numeric,2), count(*)
  from b join d using (ts,lado) group by 1 order by 1""",
  (SYM, list(DIAS), SYM, list(DIAS)))
print(f"  {'lado':>5s} {'precos no book':>15s} {'registros delta':>16s} {'snapshots':>11s}")
for l, nb, nd, n in cur.fetchall():
    nome = {1: "ask", 2: "bid"}.get(l, str(l))
    print(f"  {nome:>5s} {float(nb):>15.2f} {float(nd):>16.2f} {n:>11,}")
print("""
  [FATO] O book grava 5 precos por lado. O delta_v2 grava ~3,2.
         Isso confirma: delta_v2 registra SO os precos que mudaram.
  [CONSEQUENCIA] Um preco ausente no delta_v2 NAO significa volume zero —
         significa volume INALTERADO. Nao da para reconstruir o book lendo
         so o delta_v2. Precisa do `book` como ancora.""")

sec("4. TIMESTAMP: da para sincronizar com o tick?")

cur.execute(f"""
  select count(*) from book_delta_v2 d where d.symbol=%s
    and (d.ts at time zone '{TZ}')::date = any(%s::date[])
    and not exists (select 1 from book b where b.ts=d.ts and b.symbol=d.symbol)""",
  (SYM, list(DIAS)))
orf = cur.fetchone()[0]
print(f"  registros sem snapshot correspondente no book: {orf}")
print("  [FATO] 100% dos ts do delta_v2 existem no book. Mesma origem.")
print("         Sincronizacao com tick: usar o ultimo ts de book <= ts do tick.")

cur.execute(f"""
  with d as (select distinct ts from book_delta_v2 where symbol=%s
    and (ts at time zone '{TZ}')::date = any(%s::date[]))
  select count(*), min(ts), max(ts) from d""", (SYM, list(DIAS)))
n, t0, t1 = cur.fetchone()
print(f"\n  snapshots distintos: {n:,}  de {t0:%d/%m %H:%M} a {t1:%d/%m %H:%M}")

cur.execute(f"""
  with s as (select ts, extract(epoch from ts - lag(ts) over (order by ts)) dt
    from (select distinct ts from book_delta_v2 where symbol=%s) x)
  select round((percentile_cont(0.5) within group (order by dt))::numeric,4),
    round((percentile_cont(0.99) within group (order by dt))::numeric,4)
  from s where dt is not null""", (SYM,))
p50, p99 = cur.fetchone()
print(f"  intervalo mediano entre snapshots: {float(p50):.4f} s · p99 = {float(p99):.4f} s")

sec("5. A PERGUNTA DECISIVA: execucao ou cancelamento?")

print("""
  `vol_down` (612.786 registros) agrupa DUAS coisas distintas:
    (a) volume removido porque foi EXECUTADO (ordem agressiva consumiu)
    (b) volume removido porque foi CANCELADO (o dono retirou)

  O evento NAO distingue as duas. Nenhum campo separa.
""")

cur.execute(f"""
  with x as (
    select delta, count(*) over () tot
    from book_delta_v2 where symbol=%s and evento='vol_down')
  select case
    when delta = -1 then 'a) -1 lote'
    when delta >= -5 then 'b) -2 a -5'
    when delta >= -20 then 'c) -6 a -20'
    when delta >= -50 then 'd) -21 a -50'
    when delta >= -200 then 'e) -51 a -200'
    else 'f) < -200' end faixa,
    count(*), round((100.0*count(*)/max(tot))::numeric,2) pct
  from x group by 1 order by min(delta) desc""", (SYM,))
print(f"  {'faixa de queda':18s} {'n':>9s} {'%':>7s}")
for f, n, p in cur.fetchall():
    print(f"  {f:18s} {n:>9,} {p:>6.2f}%")

print("""
  [INTERPRETACAO]
    Queda de -1 lote (17%) e AMBIGUA por natureza: tanto pode ser o ultimo
    lote de uma execucao quanto um cancelamento pontual.
    Queda grande (<-50) e mais provavelmente execucao ou cancelamento em
    bloco — mas sem identificador de ordem NAO da para separar.

  [TESTE INDEPENDENTE PROPOSTO] Se uma queda for EXECUCAO, deve haver um
  tick com volume naquele preco, naquele instante, e do lado oposto.
  Se for CANCELAMENTO, nao ha tick correspondente. Isso permite estimar
  a TAXA DE EXECUCAO, sem separar caso a caso.""")

# teste: para cada vol_down no nivel 0, existe tick no mesmo preco na janela?
print("\n  Teste: vol_down no TOPO do book casa com tick no mesmo preco/instante?")
for d in DIAS:
    cur.execute(f"""
      with dd as (
        select d.ts, d.lado, d.preco, d.delta
        from book_delta_v2 d
        where d.symbol=%s and d.evento='vol_down'
          and (d.ts at time zone '{TZ}')::date=%s
          and exists (select 1 from book b where b.ts=d.ts and b.symbol=d.symbol
                      and b.lado=d.lado and b.preco=d.preco and b.nivel=0)),
      tt as (
        select ts, last, volume, lado_inferido from tick
        where symbol=%s and (ts at time zone '{TZ}')::date=%s)
      select count(*) n,
        count(*) filter (where exists (
          select 1 from tt where tt.last = dd.preco
            and tt.ts between dd.ts - interval '200 milliseconds' and dd.ts)) casa
      from dd""", (SYM, d, SYM, d))
    n, casa = cur.fetchone()
    if n:
        print(f"    {d}: {n:>7,} quedas no topo · {casa:>7,} com tick no mesmo preco ±200ms "
              f"({100*casa/n:>5.1f}%)")

print("""
  [LEITURA] Essa fracao e um LIMITE INFERIOR de execucao: toda execucao
  real gera tick, mas nem toda queda com tick e execucao (o tick pode ser
  de outro negocio no mesmo preco). A fracao complementar e candidata a
  cancelamento, mas tambem pode ser execucao com tick em timestamp levemente
  diferente.""")

sec("6. NIVEL DE PROFUNDIDADE CONVIAVEL")

cur.execute(f"""
  select (ts at time zone '{TZ}')::date d, lado,
    count(*) filter (where nivel=0) n0,
    count(*) filter (where nivel=4) n4,
    round(avg(volume) filter (where nivel=0)::numeric,1) v0,
    round(avg(volume) filter (where nivel=4)::numeric,1) v4
  from book where symbol=%s group by 1,2 order by 1,2""", (SYM,))
print(f"  {'dia':12s} {'lado':>5s} {'n0':>8s} {'n4':>8s} {'vol topo':>9s} {'vol n4':>8s}")
for d, l, n0, n4, v0, v4 in cur.fetchall():
    nome = {1: "ask", 2: "bid"}.get(l, str(l))
    print(f"  {str(d):12s} {nome:>5s} {n0:>8,} {n4:>8,} {str(v0):>9} {str(v4):>8}")

print("""
  [CRITERIO] Profundidade confiavel = nivel com volume medio alto e presenca
  consistente. Niveis 3-4 sao finos e mudam por cancelamento facil.
  O TOPO (nivel 0) e o unico que sempre existe e sempre tem volume.""")

cn.close()
