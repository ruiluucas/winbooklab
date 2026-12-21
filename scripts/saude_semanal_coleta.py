from __future__ import annotations

"""Saude da coleta semanal — SOMENTE LEITURA de integridade de dado.

PROIBIDO neste script: calcular preco futuro, IS, RV alvo, beta_CKS ou
qualquer relacao com estrategia/sinal. So' integridade de coleta.

Para cada pregao:
  - ticks, snapshots, janela efetiva (primeira -> ultima hora)
  - flags_tick em 3 contagens: sem_lado (flags&96)==0, neutro (==96),
    valido (apenas bit 32 ou 64)
  - gaps > GAP_ALERTA_S=3.0: contagem, duracao acumulada (gaps_total_s),
    pior gap, <10 s vs >=10 s, 1a hora, separados book vs tick e quantos
    congelaram os dois juntos
  - integridade L2: % snaps com 20 linhas, nao20, cruzados (bid>=ask),
    monotonicidade
  - timestamps: ts_mono_ok (sem retroceder, fora resets), tipo/unidade da
    coluna, t_recv_mono_resets (quedas no uptime), % rtt_ponte_ns > 0,
    % t_commit_ns > 0
  - operacional: disco /, idade ultimo tick/snap, conexoes em :18812 (n)

Uso:
  .venv/bin/python scripts/saude_semanal_coleta.py
  .venv/bin/python scripts/saude_semanal_coleta.py --dias 2026-12-15,2026-12-16
Saida: research/saude_coleta_<hoje>.md (ou --out)
"""
import argparse
import datetime as dt
import os
import re
import subprocess
import sys

import numpy as np
import psycopg2

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402

GAP_S = getattr(S, "GAP_ALERTA_S", 3.0)
JANELA_LO, JANELA_HI = 9.5 * 3600.0, 14.6667 * 3600.0   # 09:30 -> 14:40


def _sod(ts):
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def _hms(ts):
    tz = dt.timezone(dt.timedelta(hours=-3))
    return dt.datetime.fromtimestamp(float(ts), tz).strftime("%H:%M:%S")


def _hhmm(sod):
    return f"{int(sod // 3600):02d}:{int((sod % 3600) // 60):02d}"


def dias_disponiveis(cur):
    cur.execute("SELECT DISTINCT ts::date FROM tick ORDER BY 1 DESC LIMIT 10")
    return [str(r[0]) for r in cur.fetchall()]


def _gaps(arr):
    """(idx, d) para gaps > GAP_S de uma serie temporal ordenada."""
    if len(arr) < 2:
        return np.array([], dtype=int), np.array([], dtype=float)
    d = np.diff(arr)
    idx = np.where(d > GAP_S)[0]
    return idx, d[idx]


def analisa_dia(cur, dia):  # noqa: PLR0915
    out = {"dia": dia}
    # --- ticks ---
    cur.execute("""SELECT count(*), min(ts), max(ts),
                          count(*) FILTER (WHERE (flags_tick & 96) = 0),
                          count(*) FILTER (WHERE (flags_tick & 96) = 96),
                          count(*) FILTER (WHERE (flags_tick & 96) IN (32, 64)),
                          count(*) FILTER (WHERE volume > 0)
                   FROM tick WHERE ts::date = %s""", (dia,))
    n_t, t0, t1, n_semlado, n_neutro, n_valido, n_vol = cur.fetchone()
    out["ticks"] = n_t or 0
    out["ticks_vol_pos"] = n_vol or 0
    if n_t:
        out["sem_lado_pct"] = 100.0 * n_semlado / n_t
        out["neutro_pct"] = 100.0 * n_neutro / n_t
        out["valido_pct"] = 100.0 * n_valido / n_t
        out["janela"] = f"{_hhmm(_sod(t0.timestamp()))} -> {_hhmm(_sod(t1.timestamp()))}"
    else:
        out["sem_lado_pct"] = out["neutro_pct"] = out["valido_pct"] = 0.0
        out["janela"] = "vazio"

    # --- snapshots + gaps (book) ---
    cur.execute("""SELECT ts FROM book WHERE ts::date = %s
                   GROUP BY ts ORDER BY ts""", (dia,))
    bts = np.array([r[0].timestamp() for r in cur.fetchall()], dtype=float)
    out["snaps"] = len(bts)
    bi, bg = _gaps(bts)
    out["gaps_n"] = int(len(bg))
    out["gaps_total_s"] = float(bg.sum())
    out["gaps_max"] = float(bg.max()) if len(bg) else 0.0
    out["gaps_lt10"] = int((bg < 10).sum())
    out["gaps_ge10"] = int((bg >= 10).sum())
    if len(bts):
        sod = np.array([_sod(t) for t in bts])
        out["gaps_1a_hora"] = int(((sod[bi] >= 9 * 3600) & (sod[bi] < 10 * 3600)).sum()) if len(bi) else 0
        # tempo de gap dentro da janela 09:30-14:40
        dent = 0.0
        for i in bi:
            sa, sz = _sod(bts[i]), _sod(bts[i + 1])
            dent += max(0.0, min(sz, JANELA_HI) - max(sa, JANELA_LO))
        out["gaps_s_janela"] = float(dent)
    else:
        out["gaps_1a_hora"] = 0
        out["gaps_s_janela"] = 0.0

    # --- gaps (tick) + congelamento conjunto ---
    cur.execute("SELECT ts FROM tick WHERE ts::date = %s ORDER BY ts", (dia,))
    tts = np.array([r[0].timestamp() for r in cur.fetchall()], dtype=float)
    ti, tg = _gaps(tts)
    out["gaps_tick_n"] = int(len(tg))
    out["gaps_tick_s"] = float(tg.sum())
    # quantos gaps de book tem parada de tick sobreposta (bilateral)
    conj = 0
    for i in bi:
        a, z = bts[i], bts[i + 1]
        if len(tg) and ((tts[ti] < z) & (tts[ti + 1] > a)).any():
            conj += 1
    out["gaps_bilateral"] = int(conj)

    # --- integridade L2 ---
    if len(bts):
        cur.execute("""SELECT count(*) FROM (SELECT ts, count(*) c FROM book
                        WHERE ts::date = %s GROUP BY ts) t WHERE c <> 20""", (dia,))
        n_nao20 = cur.fetchone()[0]
        out["snaps_nao20"] = int(n_nao20)
        out["snaps_20_pct"] = 100.0 * (1.0 - n_nao20 / max(len(bts), 1))
        cur.execute("""SELECT count(*) FROM (
                        SELECT ts,
                          max(CASE WHEN lado=2 AND nivel=0 THEN preco END) b0,
                          min(CASE WHEN lado=1 AND nivel=10 THEN preco END) a0
                        FROM book WHERE ts::date = %s
                        AND ((lado=2 AND nivel=0) OR (lado=1 AND nivel=10))
                        GROUP BY ts) x WHERE b0 >= a0""", (dia,))
        out["cruzados"] = int(cur.fetchone()[0])
    else:
        out["snaps_nao20"] = 0
        out["snaps_20_pct"] = 0.0
        out["cruzados"] = 0

    # --- timestamps: unidade, monotonicidade, resets ---
    cur.execute("""SELECT data_type FROM information_schema.columns
                   WHERE table_name='tick' AND column_name='ts'""")
    out["ts_tipo"] = cur.fetchone()[0]
    out["ts_mono_ok"] = bool(len(bts) < 2 or (np.diff(bts) > 0).all())
    # quedas no uptime relativo t_recv_ns (resets)
    cur.execute("""SELECT count(*) FROM (
                    SELECT t_recv_ns,
                           lag(t_recv_ns) OVER (ORDER BY ts) pv
                    FROM tick WHERE ts::date = %s) x
                   WHERE pv IS NOT NULL AND t_recv_ns < pv""", (dia,))
    out["t_recv_mono_resets"] = int(cur.fetchone()[0])
    cur.execute("""SELECT count(*) FILTER (WHERE rtt_ponte_ns > 0),
                          count(*) FILTER (WHERE t_commit_ns > 0), count(*)
                   FROM tick WHERE ts::date = %s""", (dia,))
    nr, nc, nt = cur.fetchone()
    out["rtt_pos_pct"] = 100.0 * nr / nt if nt else None
    out["commit_pos_pct"] = 100.0 * nc / nt if nt else None
    return out


def saude_operacional(cur):
    out = {}
    try:
        st = os.statvfs("/")
        uso = 100.0 * (st.f_blocks - st.f_bfree) / st.f_blocks
        out["disco_pct"] = round(uso, 1)
        out["disco_alerta"] = uso > 90.0
    except Exception:  # noqa: BLE001
        out["disco_pct"] = out["disco_alerta"] = None
    try:
        cur.execute("SELECT max(ts) FROM tick")
        ut = cur.fetchone()[0]
        cur.execute("SELECT max(ts) FROM book")
        ub = cur.fetchone()[0]
        now = dt.datetime.now(dt.timezone.utc).timestamp()
        out["idade_ultimo_tick_s"] = round(now - ut.timestamp(), 1) if ut else None
        out["idade_ultimo_snap_s"] = round(now - ub.timestamp(), 1) if ub else None
        out["tick_morto"] = bool((out["idade_ultimo_tick_s"] or 0) > 60 and
                                 (out["idade_ultimo_snap_s"] or 0) < 60)
    except Exception:  # noqa: BLE001
        out["idade_ultimo_tick_s"] = out["idade_ultimo_snap_s"] = None
        out["tick_morto"] = None
    # conexoes em :18812 (contagem exata)
    n_con = 0
    try:
        r = subprocess.run(["ss", "-tn"], capture_output=True, text=True, timeout=5)
        n_con = len(re.findall(r":18812\b", r.stdout))
    except Exception:  # noqa: BLE001
        n_con = None
    out["conexoes_18812"] = n_con
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cur = psycopg2.connect(S._dsn()).cursor()
    dias = ([x.strip() for x in args.dias.split(",") if x.strip()]
            if args.dias else sorted(dias_disponiveis(cur))[-7:])
    linhas = []
    for dia in dias:
        r = analisa_dia(cur, dia)
        linhas.append(r)
        print(f"{dia} ticks={r['ticks']:8d} snaps={r['snaps']:7d} "
              f"janela={r['janela']} semlado={r['sem_lado_pct']:.2f}% "
              f"neutro={r['neutro_pct']:.2f}% valido={r['valido_pct']:.1f}% "
              f"gaps={r['gaps_n']} tot={r['gaps_total_s']:.0f}s "
              f"max={r['gaps_max']:.0f}s <10={r['gaps_lt10']} >=10={r['gaps_ge10']} "
              f"jan={r['gaps_s_janela']:.0f}s bilat={r['gaps_bilateral']} "
              f"20={r['snaps_20_pct']:.2f}% nao20={r['snaps_nao20']} "
              f"cruz={r['cruzados']} mono={r['ts_mono_ok']} resets={r['t_recv_mono_resets']} "
              f"rtt>0={r['rtt_pos_pct']:.0f}% commit>0={r['commit_pos_pct']:.0f}%")
    op = saude_operacional(cur)
    print("\nOPERACIONAL:", op)

    saida = args.out or os.path.join(RAIZ, "research",
                                     f"saude_coleta_{dt.date.today()}.md")
    md = ["# Saude da coleta (somente leitura)", "",
          f"Gerado: {dt.datetime.now().isoformat(timespec='seconds')}", "",
          "| dia | ticks | snaps | janela | sem_lado% | neutro% | valido% | gaps | gaps_total_s | gap_max | <10s | >=10s | 1a hora | gaps_s 09:30-14:40 | bilateral | snaps 20% | nao20 | cruzados | ts_mono | resets | rtt>0% | commit>0% |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in linhas:
        md.append(
            f"| {r['dia']} | {r['ticks']} | {r['snaps']} | {r['janela']} | "
            f"{r['sem_lado_pct']:.2f} | {r['neutro_pct']:.2f} | {r['valido_pct']:.1f} | "
            f"{r['gaps_n']} | {r['gaps_total_s']:.0f} | {r['gaps_max']:.0f}s | "
            f"{r['gaps_lt10']} | {r['gaps_ge10']} | {r['gaps_1a_hora']} | "
            f"{r['gaps_s_janela']:.0f} | {r['gaps_bilateral']} | "
            f"{r['snaps_20_pct']:.2f} | {r['snaps_nao20']} | {r['cruzados']} | "
            f"{r['ts_mono_ok']} | {r['t_recv_mono_resets']} | "
            f"{r['rtt_pos_pct']:.0f} | {r['commit_pos_pct']:.0f} |")
    md += ["", "## Gaps >= 10 s (book vs tick)", "",
           "| dia | book inicio->fim | dur s | tick gap no mesmo intervalo |",
           "|---|---|---|---|"]
    for dia in dias:
        cur.execute("SELECT ts FROM book WHERE ts::date = %s GROUP BY ts ORDER BY ts", (dia,))
        b = np.array([r[0].timestamp() for r in cur.fetchall()], dtype=float)
        cur.execute("SELECT ts FROM tick WHERE ts::date = %s ORDER BY ts", (dia,))
        t = np.array([r[0].timestamp() for r in cur.fetchall()], dtype=float)
        d = np.diff(b)
        for i in np.where(d >= 10.0)[0]:
            a, z = b[i], b[i + 1]
            tgap = np.diff(t); ti = np.where(tgap >= 10)[0]
            hit = any((t[k] < z) and (t[k + 1] > a) for k in ti)
            md.append(f"| {dia} | {_hms(a)} -> {_hms(z)} | {d[i]:.0f} | "
                      f"{'sim' if hit else 'nao'} |")
    md += ["", "## Operacional", "",
           f"- disco /: {op.get('disco_pct')}% (alerta>90%: {op.get('disco_alerta')})",
           f"- idade ultimo tick: {op.get('idade_ultimo_tick_s')} s",
           f"- idade ultimo snap: {op.get('idade_ultimo_snap_s')} s",
           f"- tick morto (BOOK OK / TICK MORTO): {op.get('tick_morto')}",
           f"- conexoes :18812: {op.get('conexoes_18812')}"]
    with open(saida, "w") as fh:
        fh.write("\n".join(md) + "\n")
    print(f"\n-> {saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
