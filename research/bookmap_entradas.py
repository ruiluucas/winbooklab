#!/usr/bin/env python3
"""bookmap_entradas.py — visão agregada das entradas no bookmap do dia.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \
        research/bookmap_entradas.py --json /tmp/bt.json

    O `--json` é a saída do `backtest_comparativo.py`.

O QUE ELE DESENHA
    1 PNG por dia e por estratégia, com TODAS as entradas sobrepostas sobre o
    heatmap do book:
      - heatmap de liquidez (segundo × preço, claro = mais volume)
      - POC / VAH / VAL do dia (linhas)
      - cada entrada como um marcador no preço e instante reais:
        triângulo para cima = LONG, para baixo = SHORT
        verde = deu lucro, vermelho = deu prejuízo (líquido do custo)
      - faixa do buraco de gravação em cinza, quando existir

    Não são centenas de PNGs: são 2 dias × 2 estratégias = 4 imagens.

POR QUE AGREGADO E NÃO POR TRADE
    Um bookmap por trade (o que existe em `app/trades/`) serve para ler o
    mecanismo de UMA entrada. Para comparar estratégias o que importa é onde,
    no dia, cada uma entrou — e se repetiu o mesmo erro de lugar.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psycopg  # psycopg3 (02/12/2026), era psycopg2
from matplotlib.colors import LinearSegmentedColormap

DSN = os.getenv("WBL_RESEARCH_DSN") or \
    "postgresql://postgres:wbl_local_570402@127.0.0.1:5435/mercado"
SYM = "WINZ26"
BRT = timezone(timedelta(hours=-3))
CUSTO = 7.5

SAIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "app", "bookmap_entradas")

BURACOS = [("2026-11-24", "09:47", "10:31")]


def conecta():
    return psycopg.connect(DSN)


def carrega_celulas(cur, dia: str):
    """Célula de liquidez: (epoch_s, preco, volume) — máximo por nível no segundo."""
    cur.execute("""
        with n as (
          select date_trunc('second', ts) s, preco, volume
          from book where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day'
            and lado=2
        )
        select extract(epoch from s)::bigint, preco, max(volume)
        from n group by 1,2
    """, (SYM, dia, dia))
    return cur.fetchall()


def carrega_mid(cur, dia: str):
    """Mid por segundo, um snapshot por segundo."""
    cur.execute("""
        with s as (
          select date_trunc('second', ts) t,
                 max(case when lado=2 then preco end) bid,
                 min(case when lado=1 then preco end) ask,
                 row_number() over (partition by date_trunc('second', ts)
                                    order by ts desc) rn
          from book where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day' group by ts
        )
        select extract(epoch from t)::bigint, (bid+ask)/2.0
        from s where rn=1 and bid is not null and ask is not null
        order by 1
    """, (SYM, dia, dia))
    return cur.fetchall()


def perfil(ticks_preco_vol):
    """POC/VAH/VAL por volume, bin de 5 pts."""
    if not ticks_preco_vol:
        return None, None, None
    precos = np.round(np.array([p for p, _ in ticks_preco_vol]) / 5) * 5
    vols = np.array([v for _, v in ticks_preco_vol])
    import pandas as pd
    h = pd.Series(vols).groupby(precos).sum().sort_index()
    idx = list(h.index)
    poc_i = int(np.argmax(h.to_numpy()))
    alvo = 0.70 * h.sum()
    lo = hi = poc_i
    acum = float(h.iloc[poc_i])
    while acum < alvo and (lo > 0 or hi < len(idx) - 1):
        ab = float(h.iloc[lo - 1]) if lo > 0 else -1.0
        ac = float(h.iloc[hi + 1]) if hi < len(idx) - 1 else -1.0
        if ac >= ab:
            hi += 1
            acum += ac
        else:
            lo -= 1
            acum += ab
    return float(idx[poc_i]), float(idx[hi]), float(idx[lo])


def carrega_ticks(cur, dia: str):
    cur.execute("""
        select last, volume from tick
        where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day' and last is not null and volume>0
    """, (SYM, dia, dia))
    return [(float(p), float(v)) for p, v in cur.fetchall()]


def para_epoch(ts) -> int:
    """Aceita datetime, string ISO ou epoch."""
    if isinstance(ts, (int, float)):
        return int(ts)
    if isinstance(ts, str):
        try:
            d = datetime.fromisoformat(ts)
        except ValueError:
            return int(float(ts))
    else:
        d = ts
    if d.tzinfo is None:
        d = d.replace(tzinfo=BRT)
    return int(d.timestamp())


def desenha(dia: str, estrategia: str, trades: list, celulas, mids,
            poc, vah, val, janelas, destino):
    if not celulas or not mids:
        print(f"  {dia} {estrategia}: sem dado para desenhar")
        return None

    ep = np.array([c[0] for c in celulas], dtype=np.int64)
    pr = np.array([c[1] for c in celulas], dtype=float)
    vl = np.array([c[2] for c in celulas], dtype=float)

    t_ini, t_fim = int(ep.min()), int(ep.max())
    p_ini, p_fim = float(pr.min()), float(pr.max())
    pad = max(20.0, (p_fim - p_ini) * 0.04)
    p_ini -= pad
    p_fim += pad

    # Densidade medida: 104.417 células em 14.471 s × 374 preços = 1,9%.
    # Com `nearest` isso vira ruído preto. Duas correções:
    #   1. bin de 60 s no eixo tempo (o olho não resolve mais que isso em 18 cm)
    #   2. dilatação vertical de 1 nível, para o nível não sumir entre linhas
    passo_p = 5.0
    bin_t = 60
    n_t = (t_fim - t_ini) // bin_t + 1
    n_p = int((p_fim - p_ini) / passo_p) + 1
    grade = np.zeros((n_p, n_t), dtype=float)

    ix = ((ep - t_ini) // bin_t).astype(int)
    iy = ((pr - p_ini) / passo_p).round().astype(int)
    ok = (ix >= 0) & (ix < n_t) & (iy >= 0) & (iy < n_p)
    np.add.at(grade, (iy[ok], ix[ok]), vl[ok])
    # normaliza pelo número de segundos do bin: sem isso, bins com mais
    # snapshot parecem sempre mais líquidos
    grade /= bin_t
    # dilata 1 nível para cima e para baixo
    g2 = grade.copy()
    g2[1:, :] = np.maximum(g2[1:, :], grade[:-1, :])
    g2[:-1, :] = np.maximum(g2[:-1, :], grade[1:, :])
    grade = g2

    # escala log e recorte no p99: o pico (eventos de leilão) esmaga o resto
    g = np.log1p(grade)
    nz = g[g > 0.01]
    if nz.size:
        topo = float(np.percentile(nz, 99))
        g = np.clip(g / topo, 0, 1) if topo > 0 else g
    # Célula VAZIA fica transparente. A máscara tem de ser feita sobre `grade`
    # (volume bruto), NUNCA sobre `g` — `g` já está normalizado em 0..1 e
    # comparar com 1.0 apagava quase tudo. Foi o que deixou o dia 24 preto:
    # sobravam 99 células de 265.036.
    g[grade <= 0] = np.nan

    fig, ax = plt.subplots(figsize=(18, 9), dpi=110)
    cmap = LinearSegmentedColormap.from_list(
        "liq", ["#0d1117", "#1b2a41", "#2d4a7c", "#4f86c6", "#9cc9e8", "#ffffff"])
    cmap.set_bad((0.05, 0.07, 0.09, 1.0))     # célula vazia = fundo, não branco
    ax.imshow(g, aspect="auto", origin="lower", cmap=cmap,
              extent=[t_ini, t_fim, p_ini, p_fim],
              interpolation="nearest")

    # mid — fino e translúcido: o heatmap é o dado principal, o mid é referência
    mt = np.array([m[0] for m in mids], dtype=float)
    mp = np.array([m[1] for m in mids], dtype=float)
    ax.plot(mt, mp, color="#ffffff", lw=0.6, alpha=0.55, zorder=4, label="mid")

    # POC / VAH / VAL
    for valor, rot, cor, ls in ((poc, f"POC {poc:,.0f}", "#ffd166", "-"),
                                (vah, f"VAH {vah:,.0f}", "#06d6a0", "--"),
                                (val, f"VAL {val:,.0f}", "#06d6a0", "--")):
        if valor is not None:
            ax.axhline(valor, color=cor, lw=1.2, ls=ls, alpha=0.9, zorder=5)
            ax.text(t_ini + (t_fim - t_ini) * 0.005, valor, rot,
                    color=cor, fontsize=9, va="bottom", zorder=6)

    # buraco
    for ini_s, fim_s in janelas:
        e0 = int(ini_s.timestamp())
        e1 = int(fim_s.timestamp())
        ax.axvspan(e0, e1, color="#555555", alpha=0.55, zorder=3)
        ax.text((e0 + e1) / 2, p_fim - pad * 0.6, "buraco de gravação",
                ha="center", va="top", fontsize=9, color="#ffffff", zorder=7)

    # entradas — marcador grande o suficiente para ler num canvas de 1980 px.
    # s=110 num PNG de 18 pol @110 dpi some: medido 46 triângulos renderizavam
    # como 6-7 pontos visíveis. s=260 com contorno branco resolve.
    for t in trades:
        te = para_epoch(t["ts_ent"])
        pe = float(t["preco_ent"])
        liq = float(t["pnl"]) - CUSTO
        cor = "#00e676" if liq > 0 else "#ff5252"
        marcador = "^" if int(t["dir"]) > 0 else "v"
        ax.scatter([te], [pe], marker=marcador, s=260, c=cor,
                   edgecolors="white", linewidths=0.9, zorder=9,
                   alpha=0.95)

    lucro = sum(1 for t in trades if float(t["pnl"]) - CUSTO > 0)
    total = sum(float(t["pnl"]) - CUSTO for t in trades)

    ax.set_title(f"{dia} — {estrategia}  ·  {len(trades)} entradas  ·  "
                 f"{lucro} no lucro  ·  líquido {total:+.1f} pts  ·  "
                 f"custo {CUSTO} pts/round trip\n"
                 f"heatmap = liquidez no bid (log) · ▲ LONG · ▼ SHORT · "
                 f"verde = lucro líquido · vermelho = prejuízo",
                 fontsize=11, loc="left")
    ax.set_xlabel("horário (BRT)")
    ax.set_ylabel("preço (pts)")

    ticks_x = np.linspace(t_ini, t_fim, 10)
    ax.set_xticks(ticks_x)
    ax.set_xticklabels([datetime.fromtimestamp(int(x)).strftime("%H:%M")
                        for x in ticks_x])
    ax.set_xlim(t_ini, t_fim)
    ax.set_ylim(p_ini, p_fim)
    ax.grid(alpha=0.12, lw=0.5)
    # barra de cor: sem ela não dá para ler que intensidade = liquidez
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import Normalize
    sm = ScalarMappable(cmap=cmap, norm=Normalize(vmin=0, vmax=1))
    sm.set_array([])
    cb = fig.colorbar(sm, ax=ax, pad=0.01, fraction=0.025)
    cb.set_label("liquidez no bid (log, normalizada p99)", fontsize=9)
    cb.ax.tick_params(labelsize=8)
    fig.tight_layout()
    fig.savefig(destino, dpi=110, facecolor="#0d1117")
    plt.close(fig)
    return destino


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True, help="saída de backtest_comparativo.py")
    a = ap.parse_args()

    dados = json.load(open(a.json))
    os.makedirs(SAIDA, exist_ok=True)
    cur = conecta().cursor()

    gerados = []
    for dia in ("2026-11-23", "2026-11-24"):
        print(f"\n{dia}")
        celulas = carrega_celulas(cur, dia)
        mids = carrega_mid(cur, dia)
        ticks = carrega_ticks(cur, dia)
        poc, vah, val = perfil(ticks)

        janelas = []
        for d, i, f in BURACOS:
            if d != dia:
                continue
            base = datetime.strptime(dia, "%Y-%m-%d").date()
            janelas.append((datetime.combine(base, datetime.strptime(i, "%H:%M").time(), BRT),
                            datetime.combine(base, datetime.strptime(f, "%H:%M").time(), BRT)))

        for chave, nome in (("A9", "A9"), ("ABS", "absorção")):
            blo = dados.get(chave, {})
            todos = blo.get("todos", [])
            # filtra só os trades do dia
            do_dia = [t for t in todos
                      if str(t.get("ts_ent", "")).startswith(dia)]
            if not do_dia:
                print(f"  {nome}: sem trades")
                continue
            destino = os.path.join(SAIDA, f"{dia.replace('-','')}_{nome}.png")
            desenha(dia, nome, do_dia, celulas, mids, poc, vah, val,
                    janelas, destino)
            gerados.append(destino)
            print(f"  {nome}: {len(do_dia)} entradas → {destino}")

    print(f"\n{len(gerados)} imagens em {SAIDA}")
    for g in gerados:
        print(g)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
