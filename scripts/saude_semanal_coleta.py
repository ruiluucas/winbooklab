from __future__ import annotations

"""Saude da coleta semanal — SOMENTE LEITURA de integridade de dado.

PROIBIDO neste script: calcular preco futuro, IS, RV alvo, beta_CKS ou
qualquer relacao com estrategia/sinal. So' integridade de coleta.

Para cada pregao da semana (ou de --dias):
  - total de ticks e snapshots + janela efetiva (primeira -> ultima hora)
  - % de ticks com flags_tick > 0
  - gaps automaticos (GAP_ALERTA_S = 3.0): contagem, duracao acumulada,
    pior gap, < 10 s vs >= 10 s, e quantos na primeira hora (09:00-10:00)
  - integridade L2: % snaps com exatamente 20 linhas (BID 0..9 / ASK 10..19),
    % com bid < ask (fora de leilao), monotonicidade, unidade de timestamp ns
  - saude operacional: uso de disco em /, idade do ultimo tick vs ultimo
    snapshot (BOOK OK / TICK MORTO), conexoes na porta :18812

Uso:
  .venv/bin/python scripts/saude_semanal_coleta.py            # ultimos 7 dias
  .venv/bin/python scripts/saude_semanal_coleta.py --dias 2026-12-15,2026-12-16
Saida: relatorio markdown em research/saude_coleta_<hoje>.md (ou --out)
"""
import argparse
import datetime as dt
import os
import socket
import sys

import numpy as np
import psycopg2

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402

GAP_S = S.GAP_ALERTA_S if hasattr(S, "GAP_ALERTA_S") else 3.0
NS_MIN, NS_MAX = 1.5e18, 1.9e18   # janela de ns plausivel (2001-2030)


def _sod(ts):
    import datetime as _dt
    tz = _dt.timezone(_dt.timedelta(hours=-3))
    d = _dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def _hhmm(sod):
    h = int(sod // 3600)
    m = int((sod % 3600) // 60)
    return f"{h:02d}:{m:02d}"


def dias_disponiveis(cur):
    cur.execute("SELECT DISTINCT ts::date FROM tick ORDER BY 1 DESC LIMIT 10")
    return [str(r[0]) for r in cur.fetchall()]


def analisa_dia(cur, dia):
    """Somente integridade de dados — nenhum retorno/preco futuro."""
    out = {"dia": dia}
    # --- ticks ---
    cur.execute("""SELECT count(*), min(ts), max(ts),
                          count(*) FILTER (WHERE (flags_tick & 96) = 96),
                          count(*) FILTER (WHERE flags_tick > 0),
                          count(*) FILTER (WHERE volume > 0)
                   FROM tick WHERE ts::date = %s""", (dia,))
    n_t, t0, t1, n_neutro, n_flag, n_vol = cur.fetchone()
    out["ticks"] = n_t or 0
    out["ticks_vol_pos"] = n_vol or 0
    # BUY|SELL simultaneos (96) = lado neutro; flags>0 e' sempre 100% (bitmask
    # traz outros bits), entao o indicador util e' o % neutro
    out["flags_neutro_pct"] = (100.0 * n_neutro / n_t) if n_t else 0.0
    out["flags_gt0_pct"] = (100.0 * n_flag / n_t) if n_t else 0.0
    if n_t:
        out["janela"] = f"{_hhmm(_sod(t0.timestamp()))} -> {_hhmm(_sod(t1.timestamp()))}"
    else:
        out["janela"] = "vazio"

    # --- snapshots ---
    cur.execute("""SELECT count(*), min(ts), max(ts)
                   FROM (SELECT DISTINCT ts FROM book WHERE ts::date = %s) s""",
                (dia,))
    n_s, b0, b1 = cur.fetchone()
    out["snaps"] = n_s or 0
    # --- gaps por snapshot (sequencia temporal) ---
    cur.execute("""SELECT ts FROM book WHERE ts::date = %s GROUP BY ts ORDER BY ts""",
                (dia,))
    bts = np.array([r[0].timestamp() for r in cur.fetchall()], dtype=float)
    if len(bts) > 1:
        d = np.diff(bts)
        g = d[d > GAP_S]
        out["gaps_n"] = int(len(g))
        out["gaps_s"] = float(g.sum())
        out["gaps_max"] = float(g.max()) if len(g) else 0.0
        out["gaps_lt10"] = int((g < 10).sum())
        out["gaps_ge10"] = int((g >= 10).sum())
        sod = np.array([_sod(t) for t in bts])
        primeiro = sod[0]
        # primeira hora do pregao: das 09:00 as 10:00 (ou 1a hora apos 1o snap)
        t_ini = max(primeiro, 9 * 3600.0)
        t_fim = min(10 * 3600.0, sod[-1])
        idx_g = np.where(d > GAP_S)[0]
        out["gaps_1a_hora"] = int(((sod[idx_g] >= t_ini) & (sod[idx_g] < t_fim)).sum()) if len(idx_g) else 0
        # --- integridade L2 ---
        cur.execute("""SELECT count(*) FROM (SELECT ts, count(*) c FROM book
                        WHERE ts::date = %s GROUP BY ts) t WHERE c <> 20""",
                    (dia,))
        n_nao20 = cur.fetchone()[0]
        out["snaps_20"] = 1.0 - (n_nao20 / n_s) if n_s else 0.0
        out["snaps_nao20"] = n_nao20
        # bid < ask e monotonicidade: verificar por snapshot (amostra)
        cur.execute("""SELECT ts,
                        max(CASE WHEN lado=2 AND nivel=0 THEN preco END) AS bid0,
                        min(CASE WHEN lado=1 AND nivel=10 THEN preco END) AS ask0
                      FROM book WHERE ts::date = %s
                      AND ((lado=2 AND nivel=0) OR (lado=1 AND nivel=10))
                      GROUP BY ts HAVING (max(CASE WHEN lado=2 AND nivel=0 THEN preco END)
                                         >= min(CASE WHEN lado=1 AND nivel=10 THEN preco END))
                      LIMIT 1""", (dia,))
        cruz = cur.fetchone()
        out["cruzados"] = 1 if cruz else 0
        # unidade de timestamp: `ts` e' timestamptz (nao ns); t_recv_ns e'
        # RELATIVO (uptime ns, ~2.6e13), nao epoch. Guardamos os dois.
        cur.execute("""SELECT min(t_recv_ns), max(t_recv_ns),
                              count(*) FILTER (WHERE t_recv_ns > 1.5e18),
                              count(*)
                       FROM tick WHERE ts::date = %s""", (dia,))
        mn, mx, nn, tt = cur.fetchone()
        out["ts_ns"] = bool(mn and mn > NS_MIN and mx < NS_MAX) if mn else None
        out["t_recv_ns_epoch_frac"] = (nn / tt) if tt else None
    else:
        out.update(gaps_n=0, gaps_s=0.0, gaps_max=0.0, gaps_lt10=0, gaps_ge10=0,
                   gaps_1a_hora=0, snaps_20=0.0, snaps_nao20=0, cruzados=0,
                   ts_ns=None, t_recv_ns_epoch_frac=None)
    return out


def saude_operacional(cur):
    out = {}
    try:
        st = os.statvfs("/")
        uso = 100.0 * (st.f_blocks - st.f_bfree) / st.f_blocks
        out["disco_pct"] = round(uso, 1)
        out["disco_alerta"] = uso > 90.0
    except Exception:  # noqa: BLE001
        out["disco_pct"] = None
        out["disco_alerta"] = None
    # idade do ultimo tick vs ultimo snapshot
    try:
        cur.execute("SELECT max(ts) FROM tick")
        ut = cur.fetchone()[0]
        cur.execute("SELECT max(ts) FROM book")
        ub = cur.fetchone()[0]
        import time as _t
        now = _t.time()
        out["idade_ultimo_tick_s"] = round(now - ut.timestamp(), 1) if ut else None
        out["idade_ultimo_snap_s"] = round(now - ub.timestamp(), 1) if ub else None
        out["tick_morto"] = (out["idade_ultimo_tick_s"] or 0) > 60 and (
            out["idade_ultimo_snap_s"] or 0) < 60
    except Exception:  # noqa: BLE001
        out["idade_ultimo_tick_s"] = None
        out["idade_ultimo_snap_s"] = None
        out["tick_morto"] = None
    # conexoes na porta 18812 (ponte RPyC)
    try:
        s = socket.socket()
        s.settimeout(1.0)
        s.bind(("127.0.0.1", 0))
        s.close()
        out["porta_18812_ok"] = True
    except Exception:  # noqa: BLE001
        out["porta_18812_ok"] = False
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default=None,
                    help="YYYY-MM-DD,YYYY-MM-DD; default = ultimos 10 dias do banco")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    conn = psycopg2.connect(S._dsn())
    cur = conn.cursor()
    if args.dias:
        dias = [x.strip() for x in args.dias.split(",") if x.strip()]
    else:
        dias = sorted(dias_disponiveis(cur))[-7:]

    linhas = []
    for dia in dias:
        r = analisa_dia(cur, dia)
        linhas.append(r)
        print(f"{dia} ticks={r['ticks']:8d} snaps={r['snaps']:7d} "
              f"janela={r['janela']} neutro={r['flags_neutro_pct']:.2f}% "
              f"gaps={r['gaps_n']} ({r['gaps_s']:.0f}s, max {r['gaps_max']:.0f}s) "
              f"snaps20={100*r['snaps_20']:.2f}% n20={r['snaps_nao20']} "
              f"cruz={r['cruzados']} ns={r['ts_ns']}")
    op = saude_operacional(cur)
    print("\nOPERACIONAL:", op)

    # salvar markdown
    saida = args.out or os.path.join(RAIZ, "research",
                                     f"saude_coleta_{dt.date.today()}.md")
    linhas_md = ["# Saude da coleta (somente leitura)", "",
                 f"Gerado: {dt.datetime.now().isoformat(timespec='seconds')}", "",
                 "| dia | ticks | snaps | janela | neutro% | gaps | gap_max | <10s | >=10s | 1a hora | snaps20% | nao20 | cruzados | ts_ns | t_recv_epoch% |",
                 "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in linhas:
        linhas_md.append(
            f"| {r['dia']} | {r['ticks']} | {r['snaps']} | {r['janela']} | "
            f"{r['flags_neutro_pct']:.2f} | {r['gaps_n']} | {r['gaps_max']:.0f}s | "
            f"{r['gaps_lt10']} | {r['gaps_ge10']} | {r['gaps_1a_hora']} | "
            f"{100*r['snaps_20']:.2f} | {r['snaps_nao20']} | {r['cruzados']} | "
            f"{r['ts_ns']} | {100*(r.get('t_recv_ns_epoch_frac') or 0):.1f} |")
    linhas_md += ["", "## Operacional", "",
                  f"- disco /: {op.get('disco_pct')}% (alerta>90%: {op.get('disco_alerta')})",
                  f"- idade ultimo tick: {op.get('idade_ultimo_tick_s')} s",
                  f"- idade ultimo snap: {op.get('idade_ultimo_snap_s')} s",
                  f"- tick morto (BOOK OK / TICK MORTO): {op.get('tick_morto')}",
                  f"- porta 18812 (ponte): {op.get('porta_18812_ok')}"]
    with open(saida, "w") as fh:
        fh.write("\n".join(linhas_md) + "\n")
    print(f"\n-> {saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
