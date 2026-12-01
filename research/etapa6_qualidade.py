"""ETAPA 6.3 — RELATORIO AUTOMATICO DE QUALIDADE POR SESSAO.

Roda contra qualquer periodo do banco. Nao altera nada: so le e reporta.

USO
    WBL_RESEARCH_DSN="postgresql://..." .venv/bin/python research/etapa6_qualidade.py [--dias N]

SAIDA
    - relatorio no stdout
    - JSON em /tmp/qualidade_<data>.json para comparacao entre sessoes
"""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = os.environ.get("WBL_SYMBOL", "WINZ26")
PREGAO = (10, 17)
# janela declarada contaminada (resolucao 0,5 pt)
BAD = ("2026-11-18 14:45:00-03", "2026-11-18 14:46:15-03")


def sec(t):
    print("\n" + "=" * 78)
    print(t)
    print("=" * 78)


def dias_disponiveis(cur):
    cur.execute(f"""
      select distinct (ts at time zone '{TZ}')::date d
      from tick where symbol=%s order by d""", (SYM,))
    return [str(r[0]) for r in cur.fetchall()]


def main():
    cn = psycopg.connect(DSN, connect_timeout=10)
    cur = cn.cursor()

    dias = dias_disponiveis(cur)
    if not dias:
        sys.exit("sem dado para " + SYM)

    n = int(sys.argv[sys.argv.index("--dias") + 1]) if "--dias" in sys.argv else len(dias)
    dias = dias[-n:]

    print("=" * 78)
    print(f"RELATORIO DE QUALIDADE — {SYM} — {len(dias)} sessao(oes)")
    print(f"gerado em {datetime.now().isoformat(timespec='seconds')}")
    print("=" * 78)

    saida = {"symbol": SYM, "gerado": datetime.now().isoformat(), "sessoes": {}}

    for d in dias:
        sec(f"SESSAO {d}")
        s = {}

        # ───────────────────────────── 1. VOLUME DE DADOS
        cur.execute(f"""
          select
            (select count(*) from tick where symbol=%s
              and (ts at time zone '{TZ}')::date=%s) n_tick,
            (select count(distinct ts) from book where symbol=%s
              and (ts at time zone '{TZ}')::date=%s) n_snap,
            (select count(*) from book where symbol=%s
              and (ts at time zone '{TZ}')::date=%s) n_book_linhas""",
          (SYM, d, SYM, d, SYM, d))
        n_tick, n_snap, n_book = cur.fetchone()
        s["n_tick"], s["n_snap"], s["n_book_linhas"] = n_tick, n_snap, n_book
        print(f"\n[1] VOLUME")
        print(f"  ticks............ {n_tick:>10,}")
        print(f"  snapshots de book {n_snap:>10,}")
        print(f"  linhas de book... {n_book:>10,}  ({n_book/max(1,n_snap):.1f} por snapshot)")

        if n_tick == 0 and n_snap == 0:
            print("  [VEREDITO] SESSAO VAZIA")
            saida["sessoes"][d] = {"veredito": "vazia"}
            continue

        # ───────────────────────────── 2. COBERTURA DO PREGAO
        cur.execute(f"""
          with m as (
            select generate_series(
              (%s::date + time '10:00') at time zone '{TZ}',
              (%s::date + time '16:59') at time zone '{TZ}',
              interval '1 minute') t)
          select
            count(distinct date_trunc('minute', tk.ts at time zone '{TZ}'))
          from m left join tick tk
            on tk.symbol=%s and date_trunc('minute', tk.ts at time zone '{TZ}') = m.t""",
          (d, d, SYM))
        min_com_tick = cur.fetchone()[0]
        pct_ts = 100.0 * min_com_tick / 420
        cur.execute(f"""
          select count(distinct date_trunc('minute', ts at time zone '{TZ}'))
          from book where symbol=%s and (ts at time zone '{TZ}')::date=%s""", (SYM, d))
        min_com_book = cur.fetchone()[0]
        pct_bk = 100.0 * min_com_book / 420
        s["pct_minutos_tick"] = round(pct_ts, 1)
        s["pct_minutos_book"] = round(pct_bk, 1)
        print(f"\n[2] COBERTURA DO PREGAO (420 min uteis, 10-17h)")
        print(f"  minutos com tick. {min_com_tick:>5} / 420  ({pct_ts:>5.1f}%)")
        print(f"  minutos com book. {min_com_book:>5} / 420  ({pct_bk:>5.1f}%)")

        # ───────────────────────────── 3. CONTINUIDADE / GAPS
        cur.execute(f"""
          with s as (
            select ts, extract(epoch from ts - lag(ts) over (order by ts)) dt
            from tick where symbol=%s and (ts at time zone '{TZ}')::date=%s)
          select count(*), round(max(dt)::numeric,2),
            round((percentile_cont(0.5) within group (order by dt))::numeric,4),
            round((percentile_cont(0.99) within group (order by dt))::numeric,3),
            count(*) filter (where dt > 5),
            count(*) filter (where dt > 60)
          from s where dt is not null""", (SYM, d))
        n_g, mx, p50, p99, g5, g60 = cur.fetchone()
        s["gap_max_s"] = float(mx) if mx else None
        s["gap_p50"] = float(p50) if p50 else None
        s["gaps_acima_60s"] = g60
        print(f"\n[3] CONTINUIDADE DO TICK")
        print(f"  intervalo mediano {p50}s · p99 {p99}s · maximo {mx}s")
        print(f"  gaps > 5s: {g5}  · gaps > 60s: {g60}")
        if g60 and g60 > 0:
            cur.execute(f"""
              select ts, extract(epoch from ts - lag(ts) over (order by ts)) dt
              from tick where symbol=%s and (ts at time zone '{TZ}')::date=%s
              order by ts""", (SYM, d))
            rows = cur.fetchall()
            print("    maiores gaps:")
            maiores = []
            prev = None
            for ts, dt in rows:
                if dt is not None and dt > 60:
                    maiores.append((dt, ts))
            for dt, ts in sorted(maiores, reverse=True)[:5]:
                print(f"      {dt:>8.0f}s  terminando em {ts:%H:%M:%S}")

        # ───────────────────────────── 4. BOOK: SIMETRIA DE LADOS
        cur.execute(f"""
          select lado, min(nivel), max(nivel), count(distinct nivel)
          from book where symbol=%s and (ts at time zone '{TZ}')::date=%s
          group by lado order by lado""", (SYM, d))
        sim = cur.fetchall()
        ok = all(r[1] == 0 and r[2] == 4 for r in sim) and len(sim) == 2
        print(f"\n[4] SIMETRIA DO BOOK")
        for lado, n0, n1, cnt in sim:
            nome = {1: "ask", 2: "bid"}.get(lado, str(lado))
            flag = "" if (n0 == 0 and n1 == 4) else "  <<< ANORMAL"
            print(f"  {nome}: niveis {n0}..{n1} ({cnt} niveis){flag}")
        s["book_simetrico"] = ok

        # ───────────────────────────── 5. SPREAD
        cur.execute(f"""
          with s as (
            select ts,
              max(preco) filter (where lado=2 and nivel=0) bid,
              min(preco) filter (where lado=1 and nivel=0) ask
            from book where symbol=%s and (ts at time zone '{TZ}')::date=%s
            group by ts)
          select count(*) filter (where bid is null or ask is null),
            count(*) filter (where ask <= bid),
            round((percentile_cont(0.5) within group (order by ask-bid))::numeric,2),
            round(100.0*count(*) filter (where ask-bid=5)/nullif(count(*),0),2),
            count(*)
          from s where bid is not null and ask is not null""", (SYM, d))
        sem, cruz, med, p5, tot = cur.fetchone()
        s["spread_mediano"] = float(med) if med else None
        print(f"\n[5] SPREAD")
        print(f"  mediano {med} pts · {p5}% do tempo em 5 pts")
        print(f"  cruzado (ask<=bid): {cruz}  · sem topo: {sem}")

        # ───────────────────────────── 6. ANOMALIAS DE PRECO
        cur.execute(f"""
          select count(*) filter (where last <= 0),
            count(*) filter (where (last::bigint %% 5) <> 0),
            count(*) filter (where last <> round(last))
          from tick where symbol=%s and (ts at time zone '{TZ}')::date=%s""",
          (SYM, d))
        neg, fora, meio = cur.fetchone()
        s["ticks_fora_grade"] = fora
        print(f"\n[6] ANOMALIAS DE PRECO")
        print(f"  last <= 0........ {neg}")
        print(f"  fora da grade 5.. {fora}" + ("  <<< ANOMALIA" if fora else ""))
        print(f"  com meio ponto... {meio}")

        # ───────────────────────────── 7. INTEGRIDADE DO VOLUME
        cur.execute(f"""
          select count(*) filter (where volume <= 0),
            count(*) filter (where bid is null or ask is null),
            sum(volume), count(*)
          from tick where symbol=%s and (ts at time zone '{TZ}')::date=%s""",
          (SYM, d))
        v0, nulos, soma, total = cur.fetchone()
        s["volume_total"] = float(soma) if soma else 0
        print(f"\n[7] INTEGRIDADE DO VOLUME")
        print(f"  volume <= 0...... {v0}" + ("  <<< NAO HA TICK DE COTACAO" if v0 else "  (ok: so negocios)"))
        print(f"  bid ou ask nulo.. {nulos}")
        print(f"  volume total..... {soma or 0:>12,.0f} contratos")

        # ───────────────────────────── 8. INSTRUMENTACAO
        cur.execute(f"""
          select count(*), count(t_recv_ns), count(time_msc), count(versao)
          from tick where symbol=%s and (ts at time zone '{TZ}')::date=%s""",
          (SYM, d))
        tot_t, recv, msc, ver = cur.fetchone()
        s["pct_t_recv_ns"] = round(100.0 * (recv or 0) / max(1, tot_t), 1)
        print(f"\n[8] INSTRUMENTACAO")
        print(f"  t_recv_ns preenchido... {recv or 0:>9,} / {tot_t:,}  ({s['pct_t_recv_ns']}%)")
        print(f"  time_msc preenchido.... {msc or 0:>9,} / {tot_t:,}")
        print(f"  versao do coletor...... {ver or 0:>9,} / {tot_t:,}")
        if (recv or 0) == 0:
            print("  <<< SEM LATENCIA: nao e possivel medir atraso real")

        # ───────────────────────────── 9. VEREDITO
        print(f"\n[9] VEREDITO DA SESSAO")
        problemas = []
        if pct_ts < 80:
            problemas.append(f"cobertura de tick {pct_ts:.0f}%")
        if pct_bk < 80:
            problemas.append(f"cobertura de book {pct_bk:.0f}%")
        if not ok:
            problemas.append("book assimetrico")
        if fora:
            problemas.append(f"{fora} ticks fora da grade")
        if (recv or 0) == 0:
            problemas.append("sem t_recv_ns")

        if not problemas:
            print("  UTILIZAVEL para pesquisa de microestrutura")
            s["veredito"] = "utilizavel"
        else:
            print("  PROBLEMAS: " + " · ".join(problemas))
            s["veredito"] = "restricao: " + "; ".join(problemas)
        s["problemas"] = problemas
        saida["sessoes"][d] = s

    # ───────────────────────────── CONSOLIDADO
    sec("CONSOLIDADO")
    print(f"  {'sessao':12s} {'ticks':>9s} {'snaps':>8s} {'%tick':>6s} {'%book':>6s} "
          f"{'gap max':>8s} {'fora gr':>8s} {'%recv':>6s}  veredito")
    for d, s in saida["sessoes"].items():
        if "n_tick" not in s:
            print(f"  {d:12s}  VAZIA")
            continue
        gmax = s.get("gap_max_s")
        gmax_s = f"{gmax:.0f}s" if gmax else "—"
        ver = "ok" if s.get("veredito") == "utilizavel" else "restricao"
        print(f"  {d:12s} {s['n_tick']:>9,} {s['n_snap']:>8,} "
              f"{s['pct_minutos_tick']:>5.0f}% {s['pct_minutos_book']:>5.0f}% "
              f"{gmax_s:>8s} "
              f"{s['ticks_fora_grade']:>8} {s['pct_t_recv_ns']:>5.0f}%  {ver}")

    arq = f"/tmp/qualidade_{datetime.now():%Y%m%d_%H%M}.json"
    json.dump(saida, open(arq, "w"), indent=1, ensure_ascii=False)
    print(f"\n{arq}")
    cn.close()


if __name__ == "__main__":
    main()
