"""ETAPA 1 — Auditoria do schema real de `tick` e `book` (WIN Book Lab).

Pergunta que responde: o que este banco REALMENTE contem, e o que ele permite
construir sem inventar dado?

FONTE ...... wbl-db, tabelas tick e book, symbol WINZ26
JANELA ..... 2026-11-16 .. 2026-11-19 (pregões) + 20/11 (1 minuto)
GERADO ..... 20/11/2026

USO ........ WBL_RESEARCH_DSN="postgresql://postgres:<pw>@127.0.0.1:5435/mercado" \
             .venv/bin/python research/etapa1_auditoria_schema.py

NAO altera dado. So leitura.
"""
import os
import sys

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
DIAS = ("2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19")


def sec(t):
    print("\n" + "=" * 78)
    print(t)
    print("=" * 78)


cn = psycopg.connect(DSN, connect_timeout=5)
cur = cn.cursor()


# ═══════════════════════════════════════════════ 1. SEMANTICA DO VOLUME
sec("1. SEMANTICA DO VOLUME — e volume NEGOCIADO ou volume de ATUALIZACAO?")

cur.execute(f"""
  select (ts at time zone '{TZ}')::date d,
    count(*) n,
    count(*) filter (where volume = 0) vol_zero,
    count(*) filter (where volume > 0) com_negocio,
    min(volume), max(volume), round(avg(volume)::numeric, 3)
  from tick where symbol = %s group by 1 order by 1""", (SYM,))
print(f"  {'dia':12s} {'ticks':>9s} {'vol=0':>7s} {'vol>0':>9s} {'min':>5s} {'max':>6s} {'media':>7s}")
for r in cur.fetchall():
    print(f"  {str(r[0]):12s} {r[1]:>9,} {r[2]:>7,} {r[3]:>9,} {r[4]:>5} {r[5]:>6} {r[6]:>7}")

print("""
  [FATO] NAO existe tick de cotacao: 100% das linhas tem volume >= 1.
         Este feed entrega somente NEGOCIOS, nao atualizacoes de book.
  [CONSEQUENCIA] Todo volume do banco e volume negociado. Nao ha risco de
         confundir volume de atualizacao com volume executado — o risco que
         o pedido alertou nao se materializa aqui.
  [PERDA] Nao e possivel medir pressao de cotacao (quote stuffing, etc.),
         porque nao temos a serie de cotacoes sem negocio.""")

cur.execute("""select volume, count(*), round(100.0*count(*)/sum(count(*)) over (),2)
  from tick where symbol=%s group by 1 order by count(*) desc limit 6""", (SYM,))
print("\n  distribuicao de volume (top 6):")
for v, n, p in cur.fetchall():
    print(f"    volume={int(v):>4}  n={n:>7,}  {p:>5.2f}%")


# ═══════════════════════════════════════════════ 2. AGRESSOR
sec("2. AGRESSOR INFERIDO (lado_inferido) — e confiavel?")

cur.execute(f"""
  select lado_inferido, count(*) n,
    count(*) filter (where last >= ask) no_ask,
    count(*) filter (where last <= bid) no_bid,
    count(*) filter (where last > bid and last < ask) no_meio
  from tick
  where symbol=%s and volume > 0 and ask > bid
  group by 1 order by 1""", (SYM,))
print(f"  {'lado':>5s} {'n':>9s} {'last>=ask':>10s} {'last<=bid':>10s} {'no meio':>9s}")
for r in cur.fetchall():
    print(f"  {r[0]:>5} {r[1]:>9,} {r[2]:>10,} {r[3]:>10,} {r[4]:>9,}")

cur.execute(f"""
  select (ts at time zone '{TZ}')::date d,
    round((100.0*count(*) filter (where lado_inferido=0)
          / nullif(count(*),0))::numeric, 2) pct_sem_lado,
    round((100.0*sum(volume) filter (where lado_inferido=0)
          / nullif(sum(volume),0))::numeric, 2) pct_vol_sem_lado
  from tick where symbol=%s and volume>0 group by 1 order by 1""", (SYM,))
print(f"\n  {'dia':12s} {'%tick sem lado':>15s} {'%volume sem lado':>17s}")
for d, pt, pv in cur.fetchall():
    a = f"{pt:.2f}" if pt is not None else "—"
    b = f"{pv:.2f}" if pv is not None else "—"
    print(f"  {str(d):12s} {a:>14}% {b:>16}%")

print("""
  [FATO] A inferencia e perfeita: 100% dos ticks com lado=1 tem last no ask
         (agressor comprador) e 100% dos lado=-1 tem last no bid (vendedor).
         ZERO contradicao.
  [RESSALVA] 1,5-2,2% dos ticks caem DENTRO do spread (lado=0). Nesses casos
         o agressor e indeterminado por construcao — nao e erro de inferencia.
         Recomendo trata-los como 'sem lado' e NAO imputar direcao.""")


# ═══════════════════════════════════════════════ 3. TIMESTAMPS
sec("3. TIMESTAMPS — precisao, fuso e sincronizacao")

cur.execute(f"""
  select count(*) n, count(time_msc) com_msc, count(t_recv_ns) com_recv
  from tick where symbol=%s""", (SYM,))
n, msc, recv = cur.fetchone()
print(f"  ticks={n:,}  com time_msc={msc:,}  com t_recv_ns={recv:,}")

cur.execute(f"""
  select (ts at time zone '{TZ}')::date d,
    round(min(round((extract(epoch from ts)*1000)::numeric)::bigint - time_msc)/60000.0, 1) min_min,
    round(max(round((extract(epoch from ts)*1000)::numeric)::bigint - time_msc)/60000.0, 1) max_min
  from tick where symbol=%s group by 1 order by 1""", (SYM,))
print(f"\n  {'dia':12s} {'(ts - time_msc) min':>21s} {'max':>8s}")
for d, mn, mx in cur.fetchall():
    print(f"  {str(d):12s} {mn:>19.1f}min {mx:>7.1f}min")

print("""
  [DEFEITO] `time_msc` esta ~180 min adiantado em relacao a `ts`.
            Nao e bug de gravacao: `time_msc` e o horario do SERVIDOR MT5
            (GMT+0 no corretor), enquanto `ts` ja e convertido para BRT (UTC-3).
            Os 180 min = 3 h de diferenca de fuso.
  [FATO] `t_recv_ns` esta 100% NULO. Nao temos latencia de rede medida.
         Sem ele, nao e possivel medir atraso real entre broker e gravacao.
  [REGRA] Usar SEMPRE `ts` para analise intraday. Nunca misturar com time_msc.""")

cur.execute(f"""
  with s as (select ts, extract(epoch from ts - lag(ts) over (order by ts)) dt
    from tick where symbol=%s and (ts at time zone '{TZ}')::date=%s)
  select round(avg(dt)::numeric,4), round((percentile_cont(0.5) within group (order by dt))::numeric,4),
    round((percentile_cont(0.99) within group (order by dt))::numeric,4),
    round(max(dt)::numeric,1), count(*) filter (where dt > 5)
  from s where dt is not null""", (SYM, DIAS[2]))
m, p50, p99, mx, gaps = cur.fetchone()
print(f"\n  intervalo entre ticks (18/11): media={m}s  p50={p50}s  p99={p99}s  max={mx}s  gaps>5s={gaps}")


# ═══════════════════════════════════════════════ 4. GRADE DE PRECO
sec("4. GRADE DE PRECO — o incremento e realmente 5 pontos?")

cur.execute(f"""
  select (ts at time zone '{TZ}')::date d,
    count(distinct last) precos,
    count(*) filter (where last::bigint %% 5 <> 0) fora_grade,
    count(distinct last) filter (where last <> round(last)) meio_ponto,
    min(last) filter (where last::bigint %% 5 <> 0),
    max(last) filter (where last::bigint %% 5 <> 0)
  from tick where symbol=%s and volume>0 group by 1 order by 1""", (SYM,))
print(f"  {'dia':12s} {'precos':>7s} {'fora grade':>11s} {'meio ponto':>11s} {'faixa corrompida':>28s}")
for r in cur.fetchall():
    faixa = f"{r[4]}..{r[5]}" if r[4] is not None else "—"
    print(f"  {str(r[0]):12s} {r[1]:>7,} {r[2]:>11,} {r[3]:>11,} {faixa:>28s}")

cur.execute(f"""
  select min(ts), max(ts), count(*) from tick
  where symbol=%s and last::bigint %% 5 <> 0""", (SYM,))
t0, t1, nbad = cur.fetchone()
print(f"\n  contamina CÃO: n={nbad}  janela {t0:%d/%m %H:%M:%S} .. {t1:%H:%M:%S} (18/11)")

print("""
  [DEFEITO CRITICO] Existem 128 ticks com preco FORA da grade de 5 pontos,
           88 deles com MEIO PONTO (ex.: 171934.5). O WIN negocia em
           multiplos de 5. Preco quebrado e dado corrompido, nao mercado.
  [FATO] Todos os 128 estao em 18/11, entre 14:45:03 e 14:46:10 — uma janela
         de 2 minutos, na faixa 171.918-171.990, enquanto o mercado negociava
         em ~171.1xx. E um bloco orfao de instrumento/proveniencia errada.
  [ACAO] Filtrar `preco % 5 = 0` em TODA analise. Nao corrigir, descartar.""")


# ═══════════════════════════════════════════════ 5. BOOK
sec("5. BOOK — semantica, profundidade e simetria")

cur.execute(f"""
  select (ts at time zone '{TZ}')::date d, lado,
    min(nivel), max(nivel), count(distinct nivel)
  from book where symbol=%s group by 1,2 order by 1,2""", (SYM,))
print(f"  {'dia':12s} {'lado':>5s} {'nivel min':>10s} {'max':>5s} {'n':>4s}")
for d, lado, n0, n1, cnt in cur.fetchall():
    nome = {1: "ask", 2: "bid"}.get(lado, str(lado))
    flag = "" if (n0 == 0 and n1 == 4) else "  <<< ANORMAL"
    print(f"  {str(d):12s} {nome:>5s} {n0:>10} {n1:>5} {cnt:>4}{flag}")

print("""
  [FATO] lado 1 = ASK (precos crescentes acima) e lado 2 = BID (decrescentes).
         nivel 0 = topo do livro. Confirmado por inspecao direta.
  [DEFEITO] 19/11: ask comeca no nivel 5 e bid termina no 4 — os dois lados
         NUNCA se encontram. 4.882 snapshots, 4.882 sem topo valido.
         Book inutilizavel nesse dia.
  [DEFEITO] 18/11: 38 snapshots tem niveis 5-9 no ask (residuo raro).""")

cur.execute(f"""
  with s as (select ts,
      max(preco) filter (where lado=2 and nivel=0) bid,
      min(preco) filter (where lado=1 and nivel=0) ask
    from book where symbol=%s group by ts)
  select (ts at time zone '{TZ}')::date d, count(*) snaps,
    count(*) filter (where bid is null or ask is null) sem_topo,
    count(*) filter (where ask <= bid) cruzado,
    round((percentile_cont(0.5) within group (order by ask-bid))::numeric, 2) spread_med,
    round(100.0*count(*) filter (where ask-bid=5)/count(*), 2) pct_spr5
  from s group by 1 order by 1""", (SYM,))
print(f"\n  {'dia':12s} {'snaps':>8s} {'sem topo':>9s} {'cruzado':>8s} {'spread med':>11s} {'%spr=5':>8s}")
for r in cur.fetchall():
    sm = f"{r[4]}" if r[4] is not None else "—"
    p5 = f"{r[5]:.1f}" if r[5] is not None else "—"
    print(f"  {str(r[0]):12s} {r[1]:>8,} {r[2]:>9,} {r[3]:>8,} {sm:>11} {p5:>8}")


# ═══════════════════════════════════════════════ 6. ALINHAMENTO TICK x BOOK
sec("6. ALINHAMENTO TICK x BOOK — da para ligar negocio ao book anterior?")

cur.execute(f"""
  select count(*) n, count(time_msc) com_msc, count(t_recv_ns) com_recv
  from tick where symbol=%s""", (SYM,))
n_all, msc_all, recv_all = cur.fetchone()
for d in DIAS:
    cur.execute(f"""
        select
        (select count(*) from tick t where t.symbol=%s
           and (t.ts at time zone '{TZ}')::date=%s) n_tick,
        (select count(*) from (
           select distinct ts from book b where b.symbol=%s
             and (b.ts at time zone '{TZ}')::date=%s) x) n_snap,
        (select count(*) from tick t where t.symbol=%s
           and (t.ts at time zone '{TZ}')::date=%s
           and exists (select 1 from book b where b.symbol=%s and b.ts <= t.ts
                       and b.ts > t.ts - interval '5 seconds')) tick_com_book_antes""",
      (SYM, d, SYM, d, SYM, d, SYM))
    nt, ns, com = cur.fetchone()
    pct = 100.0 * com / nt if nt else 0
    print(f"  {d}: ticks={nt:>7,}  snapshots={ns:>7,}  ticks com book <=5s antes={com:>7,} ({pct:>5.1f}%)")

print("""
  [REGRA] Alinhar negocio ao book: usar o ULTIMO snapshot com ts <= ts_negocio.
         Nunca o proximo (isso seria look-ahead).""")


# ═══════════════════════════════════════════════ 7. VEREDITO
sec("7. VEREDITO DA ETAPA 1")

cur.execute(f"""
  select (ts at time zone '{TZ}')::date d, count(*), sum(volume)
  from tick where symbol=%s and volume>0 and last::bigint %% 5 = 0
  group by 1 order by 1""", (SYM,))
print(f"  {'dia':12s} {'volume (contratos)':>19s} {'ticks limpos':>13s}")
tot = 0
for d, n, v in cur.fetchall():
    print(f"  {str(d):12s} {int(v):>19,} {n:>13,}")
    if str(d) in DIAS:
        tot += v
print(f"  {'TOTAL':12s} {int(tot):>19,}")
cn.close()
