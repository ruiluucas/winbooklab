"""BOOKMAP DE MECANISMO — absorcao e exaustao visiveis.

POR QUE O GRAFICO ANTERIOR NAO SERVIA
    O bookmap classico mostra liquidez passiva (heatmap) e agressao liquida
    (barra). Nem absorcao nem exaustao aparecem ali:
      ABSORCAO = volume executado ALTO com deslocamento de preco BAIXO.
                 Isso e uma RAZAO por instante, nao uma cor de fundo.
      EXAUSTAO = o deslocamento por contrato CAI ao longo do movimento.
                 Tambem e razao, e precisa de serie temporal.
    Sem plotar as razoes, o olho nao tem onde ancorar.

4 PAINEIS, cada um respondendo a uma pergunta
    1. PREco     heatmap de liquidez + mid + entrada/saida + POC/HVN/LVN
    2. EFICIENCIA  pts por contrato (deslocamento / volume executado).
                   Absorcao = barra de volume alta embaixo de eficiencia baixa.
    3. VOLUME      volume executado por segundo, separado compra/venda
    4. CONSUMO     quanto do topo do book foi consumido vs reposto
                   (book_delta_v2: vol_down = consumo OU cancelamento)

O QUE MARCA ABSORCAO
    Faixa sombreada onde volume executado >= p75 E eficiencia <= p40
    (os mesmos criterios da ETAPA 3, aplicados por JANELA DESLIZANTE de 3 s).
    Nao e previsao: e a definicao operacional desenhada no grafico.

O QUE MARCA EXAUSTAO
    Faixa onde a eficiencia cai a <=30% da media da janela anterior, com
    volume ainda >= p75. Movimento perde forca.

FONTE ... wbl-db: book (heatmap), tick (eficiencia/volume), book_delta_v2 (consumo)
USO ..... WBL_RESEARCH_DSN=... .venv/bin/python research/bookmap_mecanismo.py --dias 16 --limite 8
"""
import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psycopg  # psycopg3 (02/12/2026), era psycopg2
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
SAIDA = Path("/home/rui/Projetos/winbooklab/app/mecanismo")
TRADES_JSON = "/tmp/a9h2.json"

ESC = 1.7
DPI = 110 * ESC

CMAP_BID = LinearSegmentedColormap.from_list("bid", [
    (0.00, (0.05, 0.22, 0.13, 0.55)),
    (0.25, (0.08, 0.45, 0.26, 0.85)),
    (0.50, (0.12, 0.65, 0.36, 0.95)),
    (0.75, (0.30, 0.86, 0.55, 1.00)),
    (1.00, (0.80, 1.00, 0.90, 1.00)),
])
CMAP_ASK = LinearSegmentedColormap.from_list("ask", [
    (0.00, (0.28, 0.10, 0.12, 0.55)),
    (0.25, (0.55, 0.12, 0.16, 0.85)),
    (0.50, (0.78, 0.18, 0.22, 0.95)),
    (0.75, (0.95, 0.40, 0.42, 1.00)),
    (1.00, (1.00, 0.84, 0.84, 1.00)),
])

# criterios (declarados, os mesmos da Etapa 3 — nada otimizado aqui)
JANELA_EFI = 3.0      # segundos para medir eficiencia
P_VOL = 75            # volume no p75
P_EFI = 40            # eficiencia no p40
RAZAO_EXA = 0.30      # exaustao: eficiencia cai a 30% da anterior


def q(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    return s[min(len(s) - 1, int(p / 100.0 * len(s)))]


def carrega_book(cur, t0, t1):
    cur.execute(f"""
      with n as (
        select date_trunc('second', ts) s, preco, lado, max(volume) v
        from book where symbol=%s and ts >= %s and ts < %s
        group by 1,2,3)
      select extract(epoch from s), preco, lado, v from n order by 1""", (SYM, t0, t1))
    return [(float(a), float(b), int(c), float(d or 0)) for a, b, c, d in cur.fetchall()]


def carrega_tick(cur, t0, t1):
    cur.execute(f"""
      select extract(epoch from ts), last, volume, lado_inferido, bid, ask
      from tick where symbol=%s and ts >= %s and ts < %s
        and volume > 0 and last > 0 and (last::bigint %% 5) = 0
        and bid > 0 and ask > 0 and ask > bid
      order by ts""", (SYM, t0, t1))
    return [(float(t), float(l), float(v), int(sd), float(b), float(a))
            for t, l, v, sd, b, a in cur.fetchall()]


def carrega_consumo(cur, t0, t1):
    """Consumo/reposicao do TOPO do book, por segundo."""
    cur.execute(f"""
      with topo as (
        select distinct on (ts, lado) ts, lado, preco, volume
        from book where symbol=%s and ts >= %s and ts < %s
        order by ts, lado, preco desc),   -- bid: maior preco; ask: corrigido abaixo
      d as (
        select date_trunc('second', d.ts) s, d.lado, d.delta, d.evento
        from book_delta_v2 d
        where d.symbol=%s and d.ts >= %s and d.ts < %s
          and d.evento in ('vol_down','vol_up'))
      select extract(epoch from s),
        sum(delta) filter (where evento='vol_down' and lado=2),
        sum(delta) filter (where evento='vol_down' and lado=1),
        sum(delta) filter (where evento='vol_up' and lado=2),
        sum(delta) filter (where evento='vol_up' and lado=1)
      from d group by 1 order by 1""", (SYM, t0, t1, SYM, t0, t1))
    return [(float(a), float(b or 0), float(c or 0), float(d or 0), float(e or 0))
            for a, b, c, d, e in cur.fetchall()]


def serie_janela(ticks, janela):
    """Para cada segundo: volume executado, deslocamento e eficiencia na janela."""
    if not ticks:
        return []
    ini = ticks[0][0]
    fim = ticks[-1][0]
    out = []
    t = ini
    while t <= fim:
        sub = [x for x in ticks if t - janela <= x[0] <= t]
        if not sub:
            t += 1.0
            continue
        vol = sum(x[2] for x in sub)
        desl = abs(sub[-1][1] - sub[0][1])
        comp = sum(x[2] for x in sub if x[3] > 0)
        vend = sum(x[2] for x in sub if x[3] < 0)
        out.append({"t": t, "vol": vol, "desl": desl,
                    "efi": (desl / vol) if vol > 0 else None,
                    "comp": comp, "vend": vend})
        t += 1.0
    return out


def perfil_dia(cur, dia_iso):
    cur.execute(f"""
      select last, sum(volume) from tick
      where symbol=%s and volume>0 and (last::bigint %% 5)=0
        and (ts at time zone '{TZ}')::date = %s::date
      group by 1""", (SYM, dia_iso))
    vol = {float(p): float(v) for p, v in cur.fetchall()}
    if not vol:
        return None
    precos = sorted(vol)
    total = sum(vol.values())
    poc = max(vol, key=lambda k: vol[k])
    media = total / len(precos)
    hvn, lvn = [], []
    for i in range(3, len(precos) - 3):
        v = vol[precos[i]]
        esq = [vol[precos[i - k]] for k in (1, 2, 3)]
        drt = [vol[precos[i + k]] for k in (1, 2, 3)]
        if v >= 2.0 * media and all(v > x for x in esq + drt):
            if ((esq[0] > esq[1] > esq[2]) and (drt[0] > drt[1] > drt[2])) or v >= 3.0 * media:
                hvn.append(precos[i])
        if v <= 0.4 * media and all(v < x for x in esq + drt):
            if ((esq[0] < esq[1] < esq[2]) and (drt[0] < drt[1] < drt[2])) or v <= 0.2 * media:
                lvn.append(precos[i])
    return {"poc": poc, "hvn": hvn, "lvn": lvn}


def desenha(tr, cells, ticks, consumo, ref, janela, destino):
    t_ent, t_sai = tr["_t_ent"], tr["_t_sai"]
    ini = min(t_ent - janela, t_sai - janela * 0.35)
    fim = max(t_sai + janela * 0.35, t_ent + janela)
    dur = fim - ini

    sub = [c for c in cells if ini <= c[0] < fim]
    tks = [t for t in ticks if ini <= t[0] < fim]
    if not sub or not tks:
        return None

    serie = serie_janela(tks, JANELA_EFI)
    if not serie:
        return None

    # criterios de absorcao/exaustao (percentis DESTA janela)
    vols = [s["vol"] for s in serie]
    efis = [s["efi"] for s in serie if s["efi"] is not None]
    lv, le = q(vols, P_VOL), q(efis, P_EFI)

    # ═══════════════════════════ agrupa em REGIOES, nao pontos
    # A serie e deslizante (1 s de passo, janela de 3 s): um unico evento de
    # absorcao acende 3 segundos seguidos e era contado 3 vezes. Medido na 1a
    # versao: 58 "absorcoes" num trade de 90 s — ruido, nao leitura.
    # Agrupo segundos CONTIGUOS num bloco e reporto o bloco, nao o segundo.
    def blocos(segs):
        if not segs:
            return []
        segs = sorted(segs)
        out = [[segs[0]]]
        for s in segs[1:]:
            if s - out[-1][-1] <= 1.5:
                out[-1].append(s)
            else:
                out.append([s])
        return out

    abs_jan = [s for s in serie if s["vol"] >= (lv or 0)
               and s["efi"] is not None and s["efi"] <= (le or 0)]
    exa_jan = []
    for i in range(1, len(serie)):
        a, b = serie[i - 1], serie[i]
        if a["efi"] and b["efi"] is not None and b["vol"] >= (lv or 0):
            if b["efi"] <= RAZAO_EXA * a["efi"]:
                exa_jan.append(b)

    blocos_abs = blocos([s["t"] for s in abs_jan])
    blocos_exa = blocos([s["t"] for s in exa_jan])
    # so blocos com >= 2 s contam como regiao (1 s isolado e ruido de janela)
    blocos_abs = [b for b in blocos_abs if len(b) >= 2]
    blocos_exa = [b for b in blocos_exa if len(b) >= 2]

    # preco
    precos = [c[1] for c in sub] + [tr["entrada"], tr["saida"]]
    pl, ph = min(precos), max(precos)
    if ph - pl < 40:
        m = (ph + pl) / 2
        pl, ph = m - 20, m + 20
    pad = (ph - pl) * 0.06
    pl, ph = pl - pad, ph + pad

    fig, axes = plt.subplots(
        4, 1, figsize=(14 * ESC, 10.5 * ESC), dpi=DPI, sharex=True,
        gridspec_kw={"height_ratios": [3.6, 1.05, 0.9, 0.85], "hspace": 0.06})
    fig.patch.set_facecolor("#0a0a0c")
    ax, ax_e, ax_v, ax_c = axes
    for a in axes:
        a.set_facecolor("#0a0a0c")
        for s in a.spines.values():
            s.set_color("#2a2a2e")
        a.tick_params(colors="#bdbdbd", labelsize=7 * ESC)

    def x(t):
        return t - ini

    # ═══════════════════════════ 1. PRECO + HEATMAP
    nb_t = max(120, int(dur * 3))
    p_lo = round(pl / 5) * 5
    p_hi = round(ph / 5) * 5
    precos_grid = np.arange(p_lo, p_hi + 5, 5)
    idx_preco = {p: i for i, p in enumerate(precos_grid)}
    gb = np.zeros((len(precos_grid), nb_t))
    ga = np.zeros((len(precos_grid), nb_t))
    vv = sorted(c[3] for c in sub) or [1]
    p95 = max(1.0, vv[int(len(vv) * 0.95)])
    por_seg = defaultdict(list)
    for t, p, lado, v in sub:
        ip = idx_preco.get(round(p / 5) * 5)
        if ip is not None:
            por_seg[int(t)].append((ip, lado, v))
    for seg in sorted(por_seg):
        it = int((seg - ini) / dur * (nb_t - 1))
        if not (0 <= it < nb_t):
            continue
        for ip, lado, v in por_seg[seg]:
            vn = 100.0 * min(1.0, np.log1p(v) / np.log1p(p95))
            (gb if lado == 2 else ga)[ip, it] = max((gb if lado == 2 else ga)[ip, it], vn)
    for grid in (gb, ga):
        for ip in range(len(precos_grid)):
            linha = grid[ip]
            pre = np.flatnonzero(linha > 0)
            for a, b in zip(pre[:-1], pre[1:]):
                if b - a > 1:
                    linha[a + 1:b] = linha[a]
    for grid, cmap in ((gb, CMAP_BID), (ga, CMAP_ASK)):
        m = np.ma.masked_where(grid <= 0, grid)
        ax.imshow(m, aspect="auto", origin="lower", cmap=cmap,
                  extent=[0, dur, p_lo - 2.5, p_hi + 2.5], vmin=0, vmax=100,
                  interpolation="bilinear", zorder=1)

    # faixas de mecanismo — desenhadas por BLOCO, nao por segundo
    for b in blocos_abs:
        ax.axvspan(x(b[0]) - 0.5, x(b[-1]) + 0.5, color="#00e5ff",
                   alpha=0.14, zorder=3, lw=0)
    for b in blocos_exa:
        ax.axvspan(x(b[0]) - 0.5, x(b[-1]) + 0.5, color="#ff9100",
                   alpha=0.17, zorder=3, lw=0)

    # referencias
    if ref:
        for nivel, cor, rot in [(ref["poc"], "#42a5f5", "POC")] + \
                [(h, "#ffb300", "HVN") for h in ref["hvn"]] + \
                [(l, "#90a4ae", "LVN") for l in ref["lvn"]]:
            if pl <= nivel <= ph:
                ax.axhline(nivel, color=cor, lw=1.2 if rot == "POC" else 0.8,
                           ls="-" if rot == "POC" else "--", alpha=0.8, zorder=5)
                ax.text(dur * 0.004, nivel, f" {rot} {nivel:.0f}", color=cor,
                        fontsize=6.3 * ESC, va="bottom", zorder=8)

    ax.plot([x(t[0]) for t in tks], [t[1] for t in tks],
            color="#ffffff", lw=1.1 * ESC, zorder=6)

    risco = tr.get("risco_pts") or 0
    direc = tr["direcao"]
    if risco:
        stop = tr["entrada"] - direc * risco
        alvo = tr["entrada"] + direc * risco
        for y, cor, rot in ((stop, "#ef5350", "STOP"), (alvo, "#66bb6a", "ALVO")):
            if pl <= y <= ph:
                ax.axhline(y, color=cor, lw=0.9, ls="--", alpha=0.5, zorder=5)
                ax.text(dur * 0.996, y, f"{rot} {y:.0f} ", color=cor,
                        fontsize=6.2 * ESC, va="center", ha="right", zorder=8)

    cor_res = "#2ed684" if tr["pontos_liquidos"] > 0 else "#ec4a52"
    ax.axvline(x(t_ent), color="#ffffff", lw=1.0, ls=":", alpha=0.75, zorder=7)
    ax.scatter([x(t_ent)], [tr["entrada"]], marker="^" if direc > 0 else "v",
               s=300 * ESC, c="#ffffff", edgecolors="#000", linewidths=1.3, zorder=10)
    ax.scatter([x(t_sai)], [tr["saida"]], marker="o", s=210 * ESC,
               c=cor_res, edgecolors="#fff", linewidths=1.4, zorder=10)
    ax.annotate(f"ENTRADA {tr['entrada']:.0f}", (x(t_ent), tr["entrada"]),
                xytext=(8, 12 if direc < 0 else -16), textcoords="offset points",
                color="#fff", fontsize=8 * ESC, weight="bold", zorder=11,
                bbox=dict(boxstyle="round,pad=0.22", fc="#000", ec="#fff", alpha=0.8))
    ax.annotate(f"SAÍDA {tr['saida']:.0f}", (x(t_sai), tr["saida"]),
                xytext=(8, 12 if direc > 0 else -16), textcoords="offset points",
                color=cor_res, fontsize=8 * ESC, weight="bold", zorder=11,
                bbox=dict(boxstyle="round,pad=0.22", fc="#000", ec=cor_res, alpha=0.8))

    ax.set_ylim(pl, ph)
    ax.set_xlim(0, dur)
    ax.set_ylabel("preço (pontos)", color="#bdbdbd", fontsize=8 * ESC)
    ax.grid(color="#fff", alpha=0.05, lw=0.4, zorder=2)

    # ═══════════════════════════ 2. EFICIENCIA
    xs = [x(s["t"]) for s in serie]
    efi = [s["efi"] for s in serie]
    ax_e.plot(xs, [e if e is not None else np.nan for e in efi],
              color="#00e5ff", lw=1.3 * ESC, zorder=5)
    ax_e.fill_between(xs, 0, [e if e is not None else 0 for e in efi],
                      color="#00e5ff", alpha=0.18, zorder=3)
    if le:
        ax_e.axhline(le, color="#00e5ff", lw=0.9, ls="--", alpha=0.6, zorder=4)
        ax_e.text(dur * 0.996, le, f"p{P_EFI}={le:.3f} ", ha="right", va="bottom",
                  color="#00e5ff", fontsize=6.5 * ESC)
    for b in blocos_abs:
        ax_e.axvspan(x(b[0]) - 0.5, x(b[-1]) + 0.5, color="#00e5ff", alpha=0.14, lw=0)
    for b in blocos_exa:
        ax_e.axvspan(x(b[0]) - 0.5, x(b[-1]) + 0.5, color="#ff9100", alpha=0.17, lw=0)
    ax_e.axvline(x(t_ent), color="#fff", lw=0.9, ls=":", alpha=0.6)
    ax_e.set_ylabel("eficiência\n(pts/contrato)", color="#00e5ff", fontsize=7.5 * ESC)
    ax_e.set_ylim(bottom=0)
    ax_e.grid(color="#fff", alpha=0.05, lw=0.4)

    # ═══════════════════════════ 3. VOLUME
    ax_v.bar(xs, [s["comp"] for s in serie], width=0.9, color="#2ed684",
             alpha=0.85, label="compra")
    ax_v.bar(xs, [-s["vend"] for s in serie], width=0.9, color="#ec4a52",
             alpha=0.85, label="venda")
    if lv:
        ax_v.axhline(lv, color="#ffffff", lw=0.8, ls="--", alpha=0.5)
        ax_v.text(dur * 0.996, lv, f"p{P_VOL}={lv:.0f} ", ha="right", va="bottom",
                  color="#bdbdbd", fontsize=6.5 * ESC)
    for b in blocos_abs:
        ax_v.axvspan(x(b[0]) - 0.5, x(b[-1]) + 0.5, color="#00e5ff", alpha=0.14, lw=0)
    ax_v.axvline(x(t_ent), color="#fff", lw=0.9, ls=":", alpha=0.6)
    ax_v.axhline(0, color="#9e9e9e", lw=0.5, alpha=0.5)
    ax_v.set_ylabel("volume exec.\n(contratos/3s)", color="#bdbdbd", fontsize=7.5 * ESC)
    ax_v.grid(color="#fff", alpha=0.05, lw=0.4)

    # ═══════════════════════════ 4. CONSUMO DO BOOK
    if consumo:
        cx = [x(c[0]) for c in consumo if ini <= c[0] < fim]
        cd_bid = [c[1] for c in consumo if ini <= c[0] < fim]   # vol_down bid (negativo)
        cd_ask = [c[2] for c in consumo if ini <= c[0] < fim]
        up_bid = [c[3] for c in consumo if ini <= c[0] < fim]
        up_ask = [c[4] for c in consumo if ini <= c[0] < fim]
        ax_c.bar(cx, cd_bid, width=0.9, color="#2ed684", alpha=0.75,
                 label="bid consumido")
        ax_c.bar(cx, up_bid, width=0.9, color="#2ed684", alpha=0.30, bottom=0,
                 label="bid reposto")
        ax_c.bar(cx, cd_ask, width=0.9, color="#ec4a52", alpha=0.75,
                 label="ask consumido")
        ax_c.bar(cx, [-(u) for u in up_ask], width=0.9, color="#ec4a52",
                 alpha=0.30, label="ask reposto")
    ax_c.axvline(x(t_ent), color="#fff", lw=0.9, ls=":", alpha=0.6)
    ax_c.axhline(0, color="#9e9e9e", lw=0.5, alpha=0.5)
    ax_c.set_ylabel("consumo/reposição\ndo topo", color="#bdbdbd", fontsize=7.5 * ESC)
    ax_c.grid(color="#fff", alpha=0.05, lw=0.4)
    ax_c.legend(fontsize=5.8 * ESC, loc="lower left", ncol=2, framealpha=0.2,
                labelcolor="#bdbdbd")

    # eixo x
    tx = np.linspace(0, dur, 8)
    ax_c.set_xticks(tx)
    ax_c.set_xticklabels([f"{int(v - x(t_ent)):+d}s" if abs(v - x(t_ent)) > 1.5
                          else "entrada" for v in tx], fontsize=7 * ESC)
    ax_c.set_xlabel("tempo relativo à entrada", color="#9e9e9e", fontsize=7.5 * ESC)

    # titulo
    dur_s = (t_sai - t_ent)
    fig.suptitle(
        f"{tr['sessao_id']} · trade #{tr['ordem_na_sessao']} · "
        f"{'COMPRA' if direc > 0 else 'VENDA'} · {tr['pontos_liquidos']:+.1f} pts · "
        f"{dur_s:.0f}s · {tr['motivo'].split(':')[-1]}",
        color=cor_res, fontsize=11 * ESC, weight="bold", y=0.996)

    # legenda dos mecanismos
    n_abs = len(blocos_abs)
    n_exa = len(blocos_exa)
    fig.text(0.5, 0.006,
             f"faixa AZUL = absorção (volume ≥ p{P_VOL} e eficiência ≤ p{P_EFI}) · "
             f"faixa LARANJA = exaustão (eficiência cai a ≤{int(RAZAO_EXA*100)}%) · "
             f"nesta janela: {n_abs} absorção · {n_exa} exaustão",
             ha="center", color="#8a8a8a", fontsize=7 * ESC)

    fig.savefig(destino, facecolor="#0a0a0c", bbox_inches="tight", pad_inches=0.22)
    plt.close(fig)
    return {"abs": n_abs, "exa": n_exa}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="16")
    ap.add_argument("--janela", type=float, default=30.0)
    ap.add_argument("--limite", type=int, default=6, help="quantos trades por dia")
    a = ap.parse_args()

    dias = [f"2026-11-{d.strip().zfill(2)}" for d in a.dias.split(",")]
    trades = json.loads(Path(TRADES_JSON).read_text())["trades"]
    trades = [t for t in trades if t["sessao_id"] in dias and t.get("ts_entrada")]
    # piores primeiro
    trades.sort(key=lambda t: t["pontos_liquidos"])
    por_dia = defaultdict(list)
    for t in trades:
        if len(por_dia[t["sessao_id"]]) < a.limite:
            por_dia[t["sessao_id"]].append(t)
    sel = [t for d in sorted(por_dia) for t in por_dia[d]]

    SAIDA.mkdir(parents=True, exist_ok=True)
    cn = psycopg.connect(DSN, connect_timeout=10)
    cur = cn.cursor()

    todos = sorted({t["sessao_id"] for t in sel})
    refs = {}
    for d in todos:
        prev = todos[max(0, todos.index(d) - 1)]
        if prev == d:
            prev = (__import__("datetime").date.fromisoformat(d)
                    - timedelta(days=1)).isoformat()
        refs[d] = perfil_dia(cur, prev)

    print(f"gerando {len(sel)} bookmaps de mecanismo...", flush=True)
    tot_abs = tot_exa = 0
    for tr in sel:
        te = __import__("datetime").datetime.fromisoformat(tr["ts_entrada"])
        ts_ = __import__("datetime").datetime.fromisoformat(tr["ts_saida"])
        tr["_t_ent"], tr["_t_sai"] = te.timestamp(), ts_.timestamp()
        t0 = te - timedelta(seconds=a.janela + 2)
        t1 = max(ts_, te) + timedelta(seconds=a.janela + 2)
        cells = carrega_book(cur, t0, t1)
        ticks = carrega_tick(cur, t0, t1)
        cons = carrega_consumo(cur, t0, t1)
        nome = (f"{tr['sessao_id'].replace('-','')}_{tr['ordem_na_sessao']:02d}"
                f"_{'C' if tr['direcao']>0 else 'V'}"
                f"_{tr['pontos_liquidos']:+.0f}.png").replace("+", "p").replace("-", "m")
        r = desenha(tr, cells, ticks, cons, refs.get(tr["sessao_id"]), a.janela, SAIDA / nome)
        if r:
            tot_abs += r["abs"]
            tot_exa += r["exa"]
            print(f"  {nome}: {r['abs']} absorção · {r['exa']} exaustão", flush=True)
    cn.close()
    print(f"\n{len(sel)} PNGs · {tot_abs} marcações de absorção · {tot_exa} de exaustão")
    print(SAIDA)


if __name__ == "__main__":
    main()
