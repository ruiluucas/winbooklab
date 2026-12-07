"""Quanto um espelho de `tick` SEM os índices redundantes economiza.

POR QUE MEDIR ISTO
    `tick` tem 4 índices: UNIQUE (symbol,time_msc,t_recv_ns,ts),
    (ts DESC), (symbol,ts DESC) e mais um "agrupamento" implícito.
    (symbol, ts DESC) deixa (ts DESC) SUPÉRFLUO para qualquer filtro por
    símbolo; e num único símbolo (WINZ26) nenhum dos dois serve de nada —
    toda query filtra por tempo.

Como a produção não pode ser tocada, o A/B é feito em espelho:
    tick_idx  = 4 índices (como hoje)
    tick_noi  = 1 índice (o UNIQUE, que é o que o dedupe precisa)
e o mesmo lote é gravado nos dois, medindo `commit` (síncrono).

Uso:  PYTHONPATH= .venv-audit/bin/python tools/bench_indices_tick.py
"""
import statistics
import sys
import time

sys.path.insert(0, "/home/rui/Projetos/winbooklab/core/python")
import psycopg  # noqa: E402

senha = open("/home/rui/Projetos/winbooklab/.env").read() \
    .split("DB_PASSWORD=")[1].split()[0]
DSN = f"host=127.0.0.1 port=5435 dbname=mercado user=postgres password={senha}"
LOTES = 200
TICKS = 65   # ~ o que cai em 100 ms num minuto denso (variável, medido)
COLS = ("ts,symbol,time_msc,bid,ask,last,volume,lado_inferido,versao,"
        "t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns,flags_tick")

with psycopg.connect(DSN, autocommit=True) as c:
    for nome in ("public.tick_idx", "public.tick_noi"):
        c.execute(f"DROP TABLE IF EXISTS {nome}")
        c.execute(f"CREATE TABLE {nome} (LIKE public.tick INCLUDING DEFAULTS)")
    c.execute("CREATE UNIQUE INDEX tick_idx_uidx ON public.tick_idx (symbol, time_msc, t_recv_ns, ts)")
    c.execute("CREATE INDEX tick_idx_ts ON public.tick_idx (ts DESC)")
    c.execute("CREATE INDEX tick_idx_sym_ts ON public.tick_idx (symbol, ts DESC)")
    c.execute("CREATE INDEX tick_idx_msc ON public.tick_idx (time_msc)")
    c.execute("CREATE UNIQUE INDEX tick_noi_uidx ON public.tick_noi (symbol, time_msc, t_recv_ns, ts)")
    # dados REAIS de um minuto denso (10:06 = 6.922 negócios)
    base = c.execute("""SELECT ts,symbol,time_msc,bid,ask,last,volume,lado_inferido,
                               versao,t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns,flags_tick
                        FROM public.tick
                        WHERE ts >= '2026-12-07 10:06:00-03' AND ts < '2026-12-07 10:07:00-03'
                        ORDER BY t_recv_ns""").fetchall()
    print(f"fonte: {len(base)} negócios reais do minuto 10:06 (o mais denso antes da ponte travar)")

    for nome in ("tick_idx", "tick_noi"):
        c.execute(f"TRUNCATE {nome}")
        amostras = []
        for k in range(LOTES):
            # t_recv_ns único por lote (na produção também é: medido 350.437/350.437)
            lote = list(base[(k * TICKS) % (len(base) - TICKS):][:TICKS])
            lote = [r[:9] + (r[9] + k, ) + r[10:] for r in lote]
            ini = time.perf_counter()
            with c.cursor().copy(f"COPY {nome} ({COLS}) FROM STDIN") as cp:
                for r in lote:
                    cp.write_row(r)
            amostras.append(time.perf_counter() - ini)
        idx = c.execute("SELECT count(*) FROM pg_indexes WHERE tablename = %s", (nome,)).fetchone()[0]
        print(f"{nome:<10} {idx} índices  p50={(statistics.median(amostras)*1000):6.2f} ms  "
              f"p90={(sorted(amostras)[int(LOTES*.9)]*1000):6.2f} ms  "
              f"linhas/s={LOTES*TICKS/sum(amostras):8.0f}")

    for nome in ("public.tick_idx", "public.tick_noi"):
        c.execute(f"DROP TABLE IF EXISTS {nome}")
