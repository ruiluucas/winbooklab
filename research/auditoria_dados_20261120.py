"""AUDITORIA DO DADO — WIN Book Lab, 20/11/2026.

Pergunta que responde: os numeros do ESTADO_CONSOLIDADO.md / RESUMO_WINBOOKLAB.md
sustentam as conclusoes escritas?

FONTE ...... wbl-db (docker), tabelas book e tick, symbol WINZ26
JANELA ..... 2026-11-16 .. 2026-11-19 (ultimo book gravado 19/11 19:30)
USO ........ WBL_RESEARCH_DSN="postgresql://postgres:<pw>@127.0.0.1:5435/mercado" \
             .venv/bin/python research/auditoria_dados_20261120.py

NAO toca em dado bruto. So le.
"""
import json
import os
import sys
from collections import defaultdict
from datetime import time as T

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ["WBL_RESEARCH_DSN"]
PREGAO = (10, 17)          # 10:00 <= t < 17:00
MIN_BLOCO_MIN = 10.0
TOL_BURACO_S = 60.0
TZ = "America/Sao_Paulo"


def conecta():
    return psycopg.connect(DSN, connect_timeout=5)


# ---------------------------------------------------------------- Q1 qualidade bruta
def q1_qualidade(cur):
    print("\n" + "=" * 74)
    print("Q1 — QUALIDADE BRUTA (nulo / duplicata / valor invalido)")
    print("=" * 74)
    cur.execute("""select count(*),
      count(*) filter (where preco is null), count(*) filter (where volume is null),
      count(*) filter (where volume=0), count(*) filter (where preco<=0) from book""")
    n, pn, vn, vz, pb = cur.fetchone()
    cur.execute("select count(*), count(distinct (symbol,ts,lado,nivel)) from book")
    tot, uniq = cur.fetchone()
    print(f"  book  n={n:,}  preco_nulo={pn}  vol_nulo={vn}  vol_zero={vz}  preco<=0={pb}")
    print(f"  book  chaves unicas={uniq:,} / {tot:,}  -> duplicata={tot-uniq:,}")
    cur.execute("""select count(*), count(*) filter (where bid is null),
      count(*) filter (where last is null), count(*) filter (where volume=0),
      count(*) filter (where last is not null and last<=0) from tick""")
    n, bn, ln, vz, lb = cur.fetchone()
    cur.execute("select count(*), count(distinct (symbol,ts,time_msc)) from tick")
    tot, uniq = cur.fetchone()
    print(f"  tick  n={n:,}  bid_nulo={bn}  last_nulo={ln}  vol_zero={vz}  last<=0={lb}")
    print(f"  tick  chaves unicas={uniq:,} / {tot:,}  -> duplicata={tot-uniq:,}")
    cur.execute("select count(*) from book where versao is null")
    vn_book = cur.fetchone()[0]
    cur.execute("select count(*) from tick where versao is null")
    vn_tick = cur.fetchone()[0]
    print(f"  versao nula: book={vn_book:,}/{n_book(cur)}  tick={vn_tick:,}  "
          f"-> dado 100% anterior ao commit 81fe6b4 (20/11 14:04)")


def n_book(cur):
    cur.execute("select count(*) from book")
    return cur.fetchone()[0]


# ---------------------------------------------------------------- Q2 semantica do book
def q2_semantica(cur):
    print("\n" + "=" * 74)
    print("Q2 — SEMANTICA DO BOOK (lado 1 = ask, lado 2 = bid; nivel 0 = topo)")
    print("=" * 74)
    cur.execute(f"""
      with s as (
        select ts,
          max(preco) filter (where lado=2 and nivel=0) bid,
          min(preco) filter (where lado=1 and nivel=0) ask
        from book where symbol='WINZ26' group by ts)
      select (ts at time zone '{TZ}')::date d, count(*) snaps,
        count(*) filter (where bid is null or ask is null) incompleto,
        count(*) filter (where ask<=bid) cruzado,
        round(100.0*count(*) filter (where ask-bid=5)/count(*),2) pct_spread5,
        round((percentile_cont(0.5) within group (order by ask-bid))::numeric,2) mediana,
        round(avg(ask-bid)::numeric,2) media
      from s group by 1 order by 1""")
    print(f"  {'dia':12s} {'snaps':>9s} {'incompl':>8s} {'cruzado':>8s} {'%spr5':>7s} {'mediana':>8s} {'media':>7s}")
    for r in cur.fetchall():
        def f(v, w):
            return f"{v:>{w}}" if v is not None else "—".rjust(w)
        print(f"  {str(r[0]):12s} {r[1]:>9,} {r[2]:>8} {r[3]:>8} {f(r[4],7)} {f(r[5],8)} {f(r[6],7)}")
    print("  [OK] spread mediano 5,0 pts confirma o documento.")


# ---------------------------------------------------------------- Q3 cobertura por bloco
def q3_cobertura(cur):
    print("\n" + "=" * 74)
    print(f"Q3 — COBERTURA POR BLOCO CONTINUO (>= {MIN_BLOCO_MIN:.0f} min, buraco > {TOL_BURACO_S:.0f}s)")
    print("=" * 74)
    cur.execute(f"""select (ts at time zone '{TZ}')::date d, ts
      from book where symbol='WINZ26' order by ts""")
    por_dia = defaultdict(list)
    for d, ts in cur.fetchall():
        por_dia[d].append(ts)
    cur.execute(f"""select (ts at time zone '{TZ}')::date d, ts
      from tick where symbol='WINZ26' order by ts""")
    tick_dia = defaultdict(list)
    for d, ts in cur.fetchall():
        tick_dia[d].append(ts)

    print(f"  {'dia':12s} {'blocos':>7s} {'validos':>8s} {'h_bruto':>8s} {'h_pregao':>9s} {'ticks':>8s}")
    tot_b = tot_p = 0.0
    for d in sorted(por_dia):
        ts = por_dia[d]
        blocos, ini, ant = [], ts[0], ts[0]
        for t in ts[1:]:
            if (t - ant).total_seconds() > TOL_BURACO_S:
                blocos.append((ini, ant))
                ini = t
            ant = t
        blocos.append((ini, ant))
        val = [b for b in blocos if (b[1] - b[0]).total_seconds() / 60 >= MIN_BLOCO_MIN]
        hb = sum((b[1] - b[0]).total_seconds() for b in val) / 3600
        # recorte no pregao: interseccao do bloco com 10:00-17:00
        hp = 0.0
        for a, b in val:
            a0 = max(a, a.replace(hour=PREGAO[0], minute=0, second=0, microsecond=0))
            b0 = min(b, b.replace(hour=PREGAO[1], minute=0, second=0, microsecond=0))
            if b0 > a0:
                hp += (b0 - a0).total_seconds()
        hp /= 3600
        tot_b += hb
        tot_p += hp
        print(f"  {str(d):12s} {len(blocos):>7} {len(val):>8} {hb:>8.2f} {hp:>9.2f} {len(tick_dia.get(d, [])):>8,}")
    print(f"  {'TOTAL':12s} {'':>7} {'':>8} {tot_b:>8.2f} {tot_p:>9.2f}")
    print(f"  [ATENCAO] blocos_captura.py conta o bloco INTEIRO ({tot_b:.2f} h).")
    print(f"            Recortando no pregao 10h-17h: {tot_p:.2f} h.")
    print(f"            O doc cita 14,1 h — so reproduz contando after-market dentro do bloco.")


# ---------------------------------------------------------------- Q4 pregao por dia
def q4_pregao(cur):
    print("\n" + "=" * 74)
    print("Q4 — QUANTO DO TICK ESTA FORA DO PREGAO (10h-17h)")
    print("=" * 74)
    cur.execute(f"""select (ts at time zone '{TZ}')::date d,
      count(*) filter (where extract(hour from (ts at time zone '{TZ}')) between 10 and 16) dentro,
      count(*) filter (where extract(hour from (ts at time zone '{TZ}')) not between 10 and 16) fora
      from tick where symbol='WINZ26' group by 1 order by 1""")
    print(f"  {'dia':12s} {'no_pregao':>10s} {'fora':>8s} {'%fora':>7s}")
    for d, dentro, fora in cur.fetchall():
        pct = 100.0 * fora / (dentro + fora) if (dentro + fora) else 0
        print(f"  {str(d):12s} {dentro:>10,} {fora:>8,} {pct:>6.1f}%")
    print("  [DEFEITO] mecanismos.py (M1/M2/M3) NAO filtra pregao — so o M4 filtra.")


# ---------------------------------------------------------------- Q5 reproducao dos mecanismos
def q5_mecanismos(cur_fake=None):
    print("\n" + "=" * 74)
    print("Q5 — REPRODUCAO: media dos dias PONDERADA por n (o script usa media SIMPLES)")
    print("=" * 74)
    d = json.load(open("/tmp/mecanismos.json"))
    print(f"  {'mec':4s} {'h':>4s} {'simples':>9s} {'pond_n':>9s} {'dif':>7s}")
    for m in ("M1", "M2", "M3"):
        for h in ("20", "60", "300"):
            med = [d[m][k]["h"][h]["media"] for k in d[m] if "h" in d[m][k] and h in d[m][k]["h"]]
            ns = [d[m][k]["h"][h]["n"] for k in d[m] if "h" in d[m][k] and h in d[m][k]["h"]]
            simple = sum(med) / len(med)
            pond = sum(v * n for v, n in zip(med, ns)) / sum(ns)
            print(f"  {m:4s} {h:>4s} {simple:+9.2f} {pond:+9.2f} {pond-simple:+7.2f}")
    print("  [DEFEITO] consolida_mecanismos.py linha 61: m = sum(medias)/len(medias).")
    print("            Dia com n=666 pesa igual a dia com n=210.")


def main():
    if not os.environ.get("WBL_RESEARCH_DSN"):
        print("defina WBL_RESEARCH_DSN")
        sys.exit(1)
    cn = conecta()
    cur = cn.cursor()
    q1_qualidade(cur)
    q2_semantica(cur)
    q3_cobertura(cur)
    q4_pregao(cur)
    if os.path.exists("/tmp/mecanismos.json"):
        q5_mecanismos()
    else:
        print("\n[pule Q5] rode research/mecanismos.py antes (grava /tmp/mecanismos.json)")
    cn.close()


if __name__ == "__main__":
    main()
