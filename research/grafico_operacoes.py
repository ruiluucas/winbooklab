#!/usr/bin/env python3
"""grafico_operacoes.py — bookmap limpo com caixas de entrada→saída.

ESTRUTURA COPIADA DO `bookmap_trade.py` (o que já funcionou):
    figura de 2 painéis empilhados (height_ratios 4.4 : 1.0)
    painel de cima ... heatmap BID/ASK + mid + caixa da operação
    painel de baixo .. histograma de agressão por segundo (compra/verde,
                       venda/vermelho)

O QUE ESTAVA ERRADO ANTES
    A caixa saía com 4 px de largura: trade de 0,9 s numa janela de 300 s.
    Medi a geometria em pixel e corrigi: agora a janela é dimensionada ao
    trade e a caixa tem LARGURA MÍNIMA legível (nunca menos de ~2,5% do eixo).
    A saída também passa a ser o preço da BARREIRA (+50 / −25), não o mid
    cru do índice — antes a "saída" dava 92 pts quando o alvo era 50.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/grafico_operacoes.py --dia 2026-11-26 --n 8
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor_v2_microestrutura as M       # noqa: E402
import limpeza_gap as LG                   # noqa: E402

ALVO, STOP, HORIZONTE = 50.0, 25.0, 240.0
SAIDA = Path(__file__).resolve().parent / "visual_v3" / "operacoes"

FUNDO = "#0a0a0c"
GRADE = "#1c2128"
VERDE = "#2ed684"
VERMELHO = "#ec4a52"
TXT = "#bdbdbd"

CMAP_BID = LinearSegmentedColormap.from_list("b", [FUNDO, "#0a3b34", "#00775f", "#00c9a7"])
CMAP_ASK = LinearSegmentedColormap.from_list("a", [FUNDO, "#3b0f0f", "#8c1c1c", "#ff5252"])


def grade_book(bk, t0, t1, p_lo, p_hi, tick=5.0, nb_t=400):
    """Grid preço × tempo por lado, com persistência do nível.

    O book é ESTADO: nível com 300 contratos às 10:00:05 continua com 300 às
    10:00:06 se nenhum snapshot o alterou. Sem estender adiante, só os
    instantes de atualização aparecem e a liquidez parada — a que segura o
    preço — desaparece.
    """
    dur = (t1 - t0).total_seconds()
    precos = np.arange(p_lo, p_hi + tick, tick)
    gb = np.zeros((len(precos), nb_t))
    ga = np.zeros((len(precos), nb_t))
    if bk.empty or dur <= 0:
        return gb, ga, precos

    p95 = max(float(np.percentile(bk["volume"].fillna(0), 95)), 1.0)
    log95 = np.log1p(p95)
    for seg, g in bk.groupby(bk["ts"].dt.floor("s")):
        it = int((seg - t0).total_seconds() / dur * (nb_t - 1))
        if not (0 <= it < nb_t):
            continue
        for preco, lado, vol in zip(g["preco"], g["lado"], g["volume"]):
            ip = int(round((preco - p_lo) / tick))
            if not (0 <= ip < len(precos)):
                continue
            v = 100.0 * min(1.0, np.log1p(vol or 0) / log95)
            alvo = gb if lado == 2 else ga          # 2=BID, 1=ASK
            alvo[ip, it] = max(alvo[ip, it], v)

    for g in (gb, ga):                              # persistência
        for ip in range(len(precos)):
            linha = g[ip]
            cheias = np.flatnonzero(linha > 0)
            if len(cheias) < 2:
                continue
            for a, b in zip(cheias[:-1], cheias[1:]):
                if b - a > 1:
                    linha[a + 1:b] = linha[a]
    return gb, ga, precos


def carrega(cur, dia):
    tk, bk = M.carrega_ticks(cur, dia), M.carrega_book(cur, dia)
    if tk.empty or bk.empty:
        return None
    s = M.monta_sensores(tk, M.pivot_book(bk))
    gaps = LG.detecta_gaps(s)
    ev = M.trava_espacial(sorted(M.gatilho_exaustao(s), key=lambda x: x["ts"]))
    ts, mid = s.index, s["mid"].to_numpy()
    out = []
    for e in ev:
        i, lado = int(e["i"]), int(e["lado"])
        if LG.cruza_gap(gaps, e["ts"], LG.HORIZONTE_VALIDACAO) is not None:
            continue
        i_fim = min(int(ts.searchsorted(e["ts"] + timedelta(seconds=HORIZONTE))), len(mid))
        mov = (mid[i:i_fim] - mid[i]) * lado
        if not len(mov):
            continue
        ia = np.flatnonzero(mov >= ALVO)
        is_ = np.flatnonzero(mov <= -STOP)
        if len(ia) and (not len(is_) or ia[0] < is_[0]):
            res, k, pts = "alvo", int(ia[0]), ALVO
        elif len(is_):
            res, k, pts = "stop", int(is_[0]), -STOP
        else:
            res, k, pts = "expirou", len(mov) - 1, float(mov[-1])
        ent = float(mid[i])
        # SAÍDA = preço da barreira, não o mid do índice: o mid pode ter
        # andado além dentro do mesmo segundo e dava saída de 92 pts num
        # alvo de 50.
        sai = ent + lado * pts
        out.append({"dia": dia, "ts": e["ts"], "i": i, "i_fim": i + k,
                    "lado": lado, "entrada": ent, "saida": sai, "res": res,
                    "dur": float(max((ts[i + k] - ts[i]).total_seconds(), 1.0)),
                    "mfe": float(mov.max()), "mae": float(mov.min()),
                    "pts": pts})
    return {"s": s, "book": bk, "eventos": out}


def desenha(dia, dados, eventos, destino, titulo, janela_s=240.0):
    s, bk = dados["s"], dados["book"]
    if not eventos:
        return False
    t0 = min(e["ts"] for e in eventos) - timedelta(seconds=60)
    t1 = max(e["ts"] for e in eventos) + timedelta(seconds=janela_s)
    sub = s[(s.index >= t0) & (s.index <= t1)]
    if sub.empty:
        return False
    p_lo = min(sub["bid"].min(), sub["ask"].min()) - 15
    p_hi = max(sub["bid"].max(), sub["ask"].max()) + 15
    dur = (t1 - t0).total_seconds()

    fig, (ax, ax2) = plt.subplots(
        2, 1, figsize=(15, 8.2), dpi=110,
        gridspec_kw={"height_ratios": [4.4, 1.0], "hspace": 0.05})
    fig.patch.set_facecolor(FUNDO)
    ax.set_facecolor(FUNDO)
    ax2.set_facecolor(FUNDO)

    # ── heatmap
    gb, ga, precos = grade_book(bk, t0, t1, p_lo, p_hi)
    for g, cmap in ((gb, CMAP_BID), (ga, CMAP_ASK)):
        if (g > 0).any():
            ax.imshow(np.ma.masked_where(g <= 0, g), aspect="auto",
                      origin="lower", cmap=cmap,
                      extent=[0, dur, precos[0], precos[-1]],
                      vmin=0, vmax=100, interpolation="bilinear", zorder=1)

    # ── mid
    xs = (sub.index - t0).total_seconds().to_numpy()
    ax.plot(xs, sub["mid"].to_numpy(), color="white", lw=1.2, alpha=.92, zorder=6)

    # ── CAIXAS entrada → saída
    larg_min = dur * 0.022        # piso: 2,2% do eixo (~33 px em 1500)
    for e in eventos:
        cor = VERDE if e["res"] == "alvo" else (VERMELHO if e["res"] == "stop" else "#8b949e")
        x0 = (e["ts"] - t0).total_seconds()
        w = max(e["dur"], larg_min)
        y0, y1 = sorted((e["entrada"], e["saida"]))
        h = max(y1 - y0, (p_hi - p_lo) * 0.012)

        ax.add_patch(Rectangle((x0, y0), w, h, facecolor=cor, alpha=0.45,
                               edgecolor=cor, lw=2.4, zorder=7))
        ax.add_patch(Rectangle((x0, y0), w, h, facecolor="none",
                               edgecolor="white", lw=3.2, alpha=0.5, zorder=6))
        # linha de entrada (sólida) e saída (tracejada)
        ax.plot([x0, x0 + w], [e["entrada"]] * 2, color="white", lw=1.3, zorder=9)
        ax.plot([x0, x0 + w], [e["saida"]] * 2, color=cor, lw=2.2, ls="--", zorder=9)

        rot = (f"{'ALVO' if e['res']=='alvo' else 'STOP' if e['res']=='stop' else 'EXP'}"
               f" {e['pts']:+.0f}pts {e['dur']:.0f}s")
        ax.annotate(rot, xy=(x0 + w / 2, y1), xytext=(0, 8),
                    textcoords="offset points", ha="center", fontsize=7.5,
                    color=cor, weight="bold", zorder=10,
                    bbox=dict(boxstyle="round,pad=0.2", fc=FUNDO, ec=cor, alpha=.85))

    ax.set_xlim(0, dur)
    ax.set_ylim(p_lo, p_hi)
    ax.set_title(titulo, fontsize=11.5, color="#e6edf3", pad=9)
    ax.set_ylabel("preço (pts WIN)", fontsize=9, color=TXT)
    ax.tick_params(colors=TXT, labelsize=7.5, labelbottom=False)
    ax.grid(color="white", alpha=.05, lw=.5, zorder=0)
    for sp in ax.spines.values():
        sp.set_color("#2a2a2e")

    # ── histograma de agressão
    vmax = max(float(sub["vol_compra"].max()), float(sub["vol_venda"].max()), 1.0)
    ax2.bar(xs, sub["vol_compra"].to_numpy() / vmax, width=1.2,
            color=VERDE, alpha=.9, zorder=3)
    ax2.bar(xs, -sub["vol_venda"].to_numpy() / vmax, width=1.2,
            color=VERMELHO, alpha=.9, zorder=3)
    ax2.axhline(0, color="#9e9e9e", lw=.6, alpha=.6)
    for e in eventos:
        ax2.axvline((e["ts"] - t0).total_seconds(), color="white",
                    lw=1.0, ls=":", alpha=.6, zorder=4)
    ax2.set_xlim(0, dur)
    ax2.set_ylim(-1.06, 1.06)
    ax2.set_yticks([])
    ax2.tick_params(colors=TXT, labelsize=7.5)
    ax2.set_xlabel("segundos · agressão: verde=compra · vermelho=venda · "
                   "linha pontilhada = entrada", color="#9e9e9e", fontsize=8)
    for sp in ax2.spines.values():
        sp.set_color("#2a2a2e")

    fig.savefig(destino, facecolor=FUNDO, bbox_inches="tight")
    plt.close(fig)
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dia", default="2026-11-26")
    ap.add_argument("--n", type=int, default=8)
    a = ap.parse_args()
    SAIDA.mkdir(parents=True, exist_ok=True)
    cur = M.conecta().cursor()
    print(f"{a.dia}…", flush=True)
    x = carrega(cur, a.dia)
    if not x or not x["eventos"]:
        print("sem eventos")
        return 1
    evs = x["eventos"]
    print(f"  {len(evs)} eventos válidos", flush=True)

    # 1) os N melhores
    alvos = sorted([e for e in evs if e["res"] == "alvo"], key=lambda e: -e["mfe"])[:a.n]
    f = SAIDA / f"melhores_{a.dia.replace('-','')}.png"
    if desenha(a.dia, x, alvos, f,
               f"{a.dia} — {len(alvos)} melhores (verde=ALVO) · caixa = entrada→saída"):
        print(f"  {f.name}", flush=True)

    # 2) os N piores
    stops = sorted([e for e in evs if e["res"] == "stop"], key=lambda e: e["mae"])[:a.n]
    f = SAIDA / f"piores_{a.dia.replace('-','')}.png"
    if desenha(a.dia, x, stops, f,
               f"{a.dia} — {len(stops)} piores (vermelho=STOP) · caixa = entrada→saída"):
        print(f"  {f.name}", flush=True)

    # 3) dia inteiro
    f = SAIDA / f"dia_{a.dia.replace('-','')}.png"
    if desenha(a.dia, x, evs, f,
               f"{a.dia} — todas as {len(evs)} operações · verde=ALVO · vermelho=STOP",
               janela_s=60):
        print(f"  {f.name}", flush=True)

    print(f"\n{SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
