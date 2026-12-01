"""Teste de IDA E VOLTA dos campos de instrumentacao contra Postgres real.

Grava um tick e um snapshot sinteticos, le de volta e compara campo a campo.
Tambem confirma que dado antigo permanece intocado.

USO
    WBL_RESEARCH_DSN="postgresql://..." .venv/bin/python research/etapa6_ida_volta.py

NAO apaga nem altera dado existente: usa um symbol de teste proprio
(`TESTE_IDAVOLTA`) e remove so as linhas que criou.
"""
import os
import sys
from datetime import datetime

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

SYM = "TESTE_IDAVOLTA"
TZ = "America/Sao_Paulo"

# valores distintos e nao-redondos, para pegar troca de coluna
VAL = {
    "t_recv_ns": 1_763_651_234_567_890_001,
    "t_ponte_ns": 1_763_651_234_567_890_002,
    "t_commit_ns": 1_763_651_234_567_890_003,
    "rtt_ponte_ns": 1_763_651_234_567_890_004,
    "flags_tick": 6,
}

cn = psycopg.connect(DSN, connect_timeout=10)
cur = cn.cursor()

print("=" * 74)
print("TESTE DE IDA E VOLTA — campos de instrumentacao")
print("=" * 74)
print(f"symbol de teste: {SYM}")

# ──────────────────────────────── limpa so o que e nosso
cur.execute("DELETE FROM tick WHERE symbol=%s", (SYM,))
cur.execute("DELETE FROM book WHERE symbol=%s", (SYM,))
cn.commit()

ts = datetime(2026, 11, 20, 12, 0, 0)
ts_book = datetime(2026, 11, 20, 12, 0, 1)

# ──────────────────────────────── TICK
print("\n[1] TICK — gravando")
cur.execute(
    """INSERT INTO tick (ts,symbol,time_msc,bid,ask,last,volume,lado_inferido,
                        versao,t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns,
                        flags_tick)
       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
    (ts, SYM, 1_763_651_230_000, 171000.0, 171005.0, 171005.0, 3.0, 1,
     "teste-ida-volta", VAL["t_recv_ns"], VAL["t_ponte_ns"],
     VAL["t_commit_ns"], VAL["rtt_ponte_ns"], VAL["flags_tick"]))
cn.commit()
print("    ok")

cur.execute("""SELECT t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns,flags_tick
               FROM tick WHERE symbol=%s AND ts=%s""", (SYM, ts))
row = cur.fetchone()
print("\n[2] TICK — lendo de volta")
ok = True
for nome, lido in zip(VAL.keys(), row):
    bate = lido == VAL[nome]
    ok = ok and bate
    print(f"    {nome:14s} gravado={VAL[nome]:>22,}  lido={lido if lido is not None else 'NULL':>22}  "
          f"{'OK' if bate else 'DIVERGE'}")

# ──────────────────────────────── BOOK
print("\n[3] BOOK — gravando 2 niveis")
linhas = [
    (ts_book, SYM, 2, 0, 171000.0, 10.0, "teste-ida-volta",
     VAL["t_recv_ns"], VAL["t_ponte_ns"], VAL["t_commit_ns"], VAL["rtt_ponte_ns"]),
    (ts_book, SYM, 1, 0, 171005.0, 12.0, "teste-ida-volta",
     VAL["t_recv_ns"], VAL["t_ponte_ns"], VAL["t_commit_ns"], VAL["rtt_ponte_ns"]),
]
cur.executemany(
    """INSERT INTO book (ts,symbol,lado,nivel,preco,volume,versao,
                         t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns)
       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", linhas)
cn.commit()
print("    ok")

cur.execute("""SELECT count(*), count(t_recv_ns), count(t_ponte_ns),
                      count(t_commit_ns), count(rtt_ponte_ns),
                      min(t_recv_ns), min(t_ponte_ns)
               FROM book WHERE symbol=%s""", (SYM,))
n, a, b, c, d, mn1, mn2 = cur.fetchone()
print(f"\n[4] BOOK — lendo de volta")
print(f"    linhas={n}  t_recv={a}  t_ponte={b}  t_commit={c}  rtt={d}")
print(f"    t_recv min={mn1:,}  t_ponte min={mn2:,}")
ok_book = (n == 2 and a == 2 and b == 2 and c == 2 and d == 2
           and mn1 == VAL["t_recv_ns"] and mn2 == VAL["t_ponte_ns"])
print(f"    {'OK' if ok_book else 'DIVERGE'}")

# ──────────────────────────────── INSTRUMENTACAO
print("\n[5] TABELA instrumentacao — gravando e lendo")
cur.execute("DELETE FROM instrumentacao WHERE symbol=%s", (SYM,))
cur.execute("""INSERT INTO instrumentacao
    (ts,symbol,rtt_ponte_ns,rtt_p50_ns,rtt_p99_ns,offset_relogio_ns,
     ticks_no_minuto,snaps_no_minuto,gaps_acima_1s,versao)
    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
    (ts, SYM, 1_000_000, 900_000, 1_500_000, -250_000, 600, 590, 0, "teste"))
cn.commit()
cur.execute("""SELECT rtt_ponte_ns,rtt_p50_ns,rtt_p99_ns,offset_relogio_ns,
                      ticks_no_minuto,snaps_no_minuto,gaps_acima_1s
               FROM instrumentacao WHERE symbol=%s""", (SYM,))
r = cur.fetchone()
print(f"    gravado/lido: rtt={r[0]} p50={r[1]} p99={r[2]} offset={r[3]} "
      f"ticks={r[4]} snaps={r[5]} gaps={r[6]}")
ok_inst = r == (1_000_000, 900_000, 1_500_000, -250_000, 600, 590, 0)
print(f"    {'OK' if ok_inst else 'DIVERGE'}")

# ──────────────────────────────── DADO ANTIGO INTACTO
print("\n[6] DADO HISTORICO — confirma que nao foi tocado")
cur.execute("""SELECT count(*),
                 count(*) FILTER (WHERE t_recv_ns IS NULL),
                 count(*) FILTER (WHERE t_ponte_ns IS NULL)
               FROM tick WHERE symbol='WINZ26'""")
n_t, null_recv, null_ponte = cur.fetchone()
cur.execute("SELECT count(*) FROM book WHERE symbol='WINZ26'")
n_b = cur.fetchone()[0]
print(f"    tick WINZ26: {n_t:,} linhas · t_recv_ns NULL em {null_recv:,} · "
      f"t_ponte_ns NULL em {null_ponte:,}")
print(f"    book WINZ26: {n_b:,} linhas")
intacto = (null_recv == n_t and null_ponte == n_t)
print(f"    [{'OK' if intacto else 'DIVERGE'}] historico com instrumentacao NULL "
      f"(= nao medido, corretamente)")

# ──────────────────────────────── limpeza
cur.execute("DELETE FROM tick WHERE symbol=%s", (SYM,))
cur.execute("DELETE FROM book WHERE symbol=%s", (SYM,))
cur.execute("DELETE FROM instrumentacao WHERE symbol=%s", (SYM,))
cn.commit()
print(f"\n[7] limpeza: linhas de {SYM} removidas")

cur.execute("""SELECT count(*) FROM tick WHERE symbol='WINZ26'""")
print(f"    conferindo que o historico continua: {cur.fetchone()[0]:,} ticks WINZ26")
cn.close()

print("\n" + "=" * 74)
tudo = ok and ok_book and ok_inst and intacto
print(f"VEREDITO: {'TUDO OK' if tudo else 'HA DIVERGENCIA'}")
print("=" * 74)
sys.exit(0 if tudo else 1)
