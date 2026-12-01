"""AUDITORIA do A9: roda o MotorA9 REAL (core/python/winbookcore/estrategia.py)
contra o banco, reproduzindo o que main.py faz em producao.

Diferenca essencial para o MotorA9: aqui o "relogio" e o ts do snapshot vindo do
banco, nao time.time(). A estrategia e puramente causal, entao o resultado tem
que ser o mesmo do tempo real. O que muda e so a fonte da agressao.

Uso:
    /home/rui/Projetos/quant-lab/.venv/bin/python scripts/auditoria/audita_a9_core.py 2026-11-16

Fonte: tabela `book` (lado 2=bid preco decrescente, lado 1=ask crescente) e
`tick` (lado_inferido: +1 compra, -1 venda, 0 indefinido) do postgres
127.0.0.1:5435, db mercado. Janela 09:00-12:15 local, igual ao db.py de referencia.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime

import psycopg2

AQUI = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(AQUI, "..", "..", "core", "python")
sys.path.insert(0, os.path.normpath(CORE))

from winbookcore import estrategia as est  # noqa: E402

DB = dict(host=os.getenv("WIN_DB_HOST", "127.0.0.1"),
          port=int(os.getenv("WIN_DB_PORT", "5435")),
          user=os.getenv("WIN_DB_USER", "postgres"),
          dbname=os.getenv("WIN_DB_NAME", "mercado"),
          # Senha NUNCA no código: ela estava hardcoded aqui e foi removida do
          # histórico do git. Exporte WIN_DB_PASS (ou PGPASSWORD) antes de rodar.
          password=os.getenv("WIN_DB_PASS") or os.getenv("PGPASSWORD"))


def conexao():
    cn = psycopg2.connect(**DB)
    cn.set_session(readonly=True, autocommit=True)
    return cn


def carrega_mids(dia, ini="09:00", fim="12:15"):
    """Um mid por snapshot. mesma definicao do db.carrega_book: bid=max(lado2),
    ask=min(lado1)."""
    q = f"""
      SELECT ts, max(CASE WHEN lado = 2 THEN preco END) AS bid,
                 min(CASE WHEN lado = 1 THEN preco END) AS ask
      FROM book
      WHERE ts >= '{dia}' AND ts < '{dia}'::date + interval '1 day'
        AND (ts AT TIME ZONE 'America/Sao_Paulo')::time BETWEEN '{ini}' AND '{fim}'
      GROUP BY ts ORDER BY ts"""
    with conexao() as cn, cn.cursor() as cur:
        cur.execute(q)
        rows = cur.fetchall()
    return [(r[0], (float(r[1]) + float(r[2])) / 2.0) for r in rows
            if r[1] is not None and r[2] is not None]


def carrega_ticks(dia, ini="09:00", fim="12:15"):
    q = f"""
      SELECT ts, volume, lado_inferido
      FROM tick
      WHERE ts >= '{dia}' AND ts < '{dia}'::date + interval '1 day'
        AND (ts AT TIME ZONE 'America/Sao_Paulo')::time BETWEEN '{ini}' AND '{fim}'
      ORDER BY ts"""
    with conexao() as cn, cn.cursor() as cur:
        cur.execute(q)
        rows = cur.fetchall()
    return [(r[0], float(r[1] or 0), int(r[2] or 0)) for r in rows]


def roda(dia, por_volume=False):
    snaps = carrega_mids(dia)
    ticks = carrega_ticks(dia)
    print(f"{dia}: {len(snaps)} snapshots | {len(ticks)} ticks")

    # relogio := ts do snapshot corrente (o motor nao distingue tempo real de
    # replay; so precisa de um relogio monotono coerente com os ticks)
    estado = {"t": snaps[0][0].timestamp() if snaps else 0.0}

    def relogio():
        return estado["t"]

    motor = est.MotorA9(simbolo="WINZ26", modo="paper", relogio=relogio)
    motor.ligar("paper")

    j = 0
    eventos = []
    for ts, mid in snaps:
        t = ts.timestamp()
        estado["t"] = t
        # agressao: mesmos ticks que main.py montaria na deque de 30 s.
        # por_volume=False  -> 1 unidade por TICK (o que coletor/main.py fazem)
        # por_volume=True   -> 1 unidade por CONTRATO (o que o backtest mede)
        while j < len(ticks) and ticks[j][0].timestamp() <= t:
            t_tick, vol, lado = ticks[j]
            if lado:
                n = int(vol) if por_volume else 1
                for _ in range(n):
                    motor.empurra_tick(t_tick.timestamp(), lado)
            j += 1
        motor.empurra(mid, t)
        ev = motor.passo()
        if ev:
            eventos.append(ev)

    # backtest de referencia NAO forca saida: posicao aberta no fim e reportada,
    # nao somada ao total (grade_frequencia.py conta como 'fim' com o ultimo mid)
    aberta = motor.posicao
    final = None
    if aberta is not None:
        final = (motor.ultimo_mid - aberta["entrada"]) * aberta["direcao"] - est.CUSTO

    trades = motor.trades
    pnls = [t["pnl"] for t in trades]
    n = len(pnls)
    if n:
        med = est.pct(pnls, 50)
        print(f"  pernadas finais: {len(motor.pernadas)} | alvo {motor.alvo} | stop {motor.stop}")
        print(f"  TRADES {n} | total {sum(pnls):+.1f} | mediana {med:+.1f} "
              f"| acerto {sum(1 for x in pnls if x > 0)}/{n} "
              f"({sum(1 for x in pnls if x > 0) / n * 100:.0f}%)")
        print(f"  saidas: {dict((m, sum(1 for t in trades if t['motivo'] == m)) for m in ('alvo', 'stop'))}")
        print(f"  posicao aberta no fim: {'nao' if final is None else f'sim, pnl se fechasse {final:+.1f}'}")
    else:
        print("  NENHUM TRADE")
    return trades, eventos, motor


if __name__ == "__main__":
    dia = sys.argv[1] if len(sys.argv) > 1 else "2026-11-16"
    roda(dia)
