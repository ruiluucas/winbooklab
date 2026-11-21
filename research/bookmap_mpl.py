"""Bookmap em PNG via matplotlib: gradiente interpolado de verdade.

POR QUE SAIR DO CANVAS
    Tres tentativas de gradiente no canvas falharam pelo mesmo motivo: num
    canvas de 1600 px com ~300 colunas de dados, cada celula ocupa 3-5 px. Nao
    existe "suave" em 3 px — por mais cores que eu interpole, o olho ve bloco.
    Medido: 7.643 cores unicas e a leitura humana continuou "mosaico".

    matplotlib resolve porque `imshow` INTERPOLA entre as celulas na hora de
    gravar o PNG: o gradiente e geometrico, nao discreto. E o PNG sai pronto,
    sem depender de JS no preview.

O QUE CADA ELEMENTO É
    fundo    imshow com cmap proprio (bid verde / ask vermelho), interpolacao
             bilinear, normalizado por log-p95 (a cauda longa do volume
             esmaga a escala linear: medido p90=20 com max=100)
    linha    mid
    retang.  trade: x = abertura->fechamento, y = entrada->saida
    barra    agressao da fita: compra acima, venda abaixo do zero
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

FAIXA = 1800

# ESCALA DE RENDER
# 110 dpi dava 1367x674 px — resolucao de miniatura para um grafico com
# heatmap, retangulo e histograma. 220 dpi da 2726x1348 (4x os pixels), mas
# com as fontes e linhas originais o texto vira poeira: pontos nao escalam
# com dpi. ESC multiplica tudo que e medido em PONTO.
ESC = 2.0
DPI = 110 * ESC


def s2(iso):
    return int(iso[11:13]) * 3600 + int(iso[14:16]) * 60 + int(iso[17:19])


def s2_epoch(v):
    d = datetime.fromtimestamp(float(v))
    return d.hour * 3600 + d.minute * 60 + d.second


# --- paletas: matiz fixa por lado, luminosidade cresce com o volume ---
# CONTRASTE: a versao anterior escurecia demais a base e o gradiente sumia
# (medido: p95 ancorado deixava 70% das celulas no primeiro quinto da escala).
# Agora a base e translucida sobre fundo preto, o meio da escala ja e cor viva
# e o topo satura. Luminosidade sobe mais rapido que a saturacao.
CMAP_BID = LinearSegmentedColormap.from_list("bid", [
    (0.00, (0.02, 0.05, 0.03, 0.0)),   # vazio: transparente
    (0.08, (0.05, 0.25, 0.15, 0.55)),
    (0.30, (0.08, 0.55, 0.30, 0.85)),
    (0.55, (0.15, 0.80, 0.45, 0.95)),
    (0.78, (0.45, 0.95, 0.65, 1.00)),
    (1.00, (0.88, 1.00, 0.93, 1.00)),
])
CMAP_ASK = LinearSegmentedColormap.from_list("ask", [
    (0.00, (0.05, 0.02, 0.02, 0.0)),
    (0.08, (0.28, 0.05, 0.07, 0.55)),
    (0.30, (0.62, 0.10, 0.14, 0.85)),
    (0.55, (0.88, 0.20, 0.24, 0.95)),
    (0.78, (0.98, 0.50, 0.52, 1.00)),
    (1.00, (1.00, 0.90, 0.90, 1.00)),
])


def monta_faixa(ax, sub, tr, mid, agr, ini, fim, pl, ph, dur):
    """Desenha uma faixa de 30 min em um eixo."""
    nb_t, nb_p = 320, 190
    grid_bid = np.zeros((nb_p, nb_t))
    grid_ask = np.zeros((nb_p, nb_t))

    # NORMALIZACAO: o volume cru vai de 1 a 2.682 (medido 16/11). Com
    # `vmax=100` tudo acima de 100 saturava em branco e o heatmap ficava
    # monocromatico — foi o que a leitura visual pegou antes de mim.
    # Ancoro no p95 em escala log e reescalo para 0-100.
    vols = sorted(c[3] for c in sub) or [1]
    p95 = max(1.0, vols[int(len(vols) * 0.95)])
    norm = {c[3]: 100.0 * min(1.0, np.log1p(c[3]) / np.log1p(p95)) for c in sub}

    for t, p, lado, v in sub:
        it = int((t - ini) / dur * (nb_t - 1))
        ip = int((p - pl) / max(1e-9, ph - pl) * (nb_p - 1))
        if not (0 <= it < nb_t and 0 <= ip < nb_p):
            continue
        vn = norm[v]
        if lado:
            grid_ask[ip, it] = max(grid_ask[ip, it], vn)
        else:
            grid_bid[ip, it] = max(grid_bid[ip, it], vn)

    # --- fundo: dois imshow sobrepostos, cada um só onde tem valor ---
    ax.set_facecolor("#0a0a0c")
    for grid, cmap in ((grid_bid, CMAP_BID), (grid_ask, CMAP_ASK)):
        m = np.ma.masked_where(grid <= 0, grid)
        ax.imshow(m, aspect="auto", origin="lower", cmap=cmap,
                  extent=[0, dur, pl, ph], vmin=0, vmax=100,
                  interpolation="bilinear", zorder=1)

    # --- mid ---
    if len(mid) > 1:
        ax.plot([m[0] - ini for m in mid], [m[1] for m in mid],
                color="#ffffff", lw=1.15*ESC, zorder=4, solid_capstyle="round")

    # --- trades: retangulo ---
    for t in tr:
        # trades vem crus: ts_entrada/ts_saida (hora) e entrada/saida (preco)
        x0 = max(s2(t["ts_entrada"]) - ini, 0)
        x1 = min(s2(t["ts_saida"]) - ini, dur)
        y0, y1 = t["entrada"], t["saida"]
        ganhou = t["pontos_liquidos"] > 0
        fc = "#2ed684" if ganhou else "#ec4a52"
        w = max(x1 - x0, dur * 0.004)
        h = abs(y1 - y0)
        ax.add_patch(Rectangle(
            (x0, min(y0, y1)), w, max(h, (ph - pl) * 0.006),
            facecolor=fc, edgecolor="#ffffff", linewidth=1.1*ESC,
            alpha=0.45, zorder=6))
        ax.add_patch(Rectangle(
            (x0, min(y0, y1)), w, max(h, (ph - pl) * 0.006),
            facecolor="none", edgecolor=fc, linewidth=1.9*ESC, zorder=7))

    ax.set_xlim(0, dur)
    ax.set_ylim(pl, ph)
    ax.tick_params(colors="#9a9a9a", labelsize=7*ESC)
    ax.grid(color="#ffffff", alpha=0.07, lw=0.5*ESC, zorder=2)

    return ax


def desenha_agressao(ax2, agr, ini, dur):
    """Barra de agressao em EIXO PROPRIO.

    No mesmo eixo, a barra some: o eixo esta em coordenadas de preco (171k) e a
    barra em fracao (0-1). Eixo secundario com limite -1..1 resolve e deixa a
    agressao legivel sem comprimir o book.
    """
    if not agr:
        return
    vmax = max(max(a[1], a[2]) for a in agr) or 1
    xs = [a[0] - ini for a in agr]
    cs = [a[1] / vmax for a in agr]
    vs = [-a[2] / vmax for a in agr]
    w = dur / max(1, len(agr)) * 1.05
    ax2.bar(xs, cs, width=w, color="#2ed684", alpha=0.9, zorder=5)
    ax2.bar(xs, vs, width=w, color="#ec4a52", alpha=0.9, zorder=5)
    ax2.axhline(0, color="#9a9a9a", lw=0.6*ESC, alpha=0.5)
    ax2.set_ylim(-1.05, 1.05)
    ax2.set_xlim(0, max(dur, 1))
    ax2.set_yticks([])
    ax2.tick_params(colors="#9a9a9a", labelsize=7*ESC)
    for s in ax2.spines.values():
        s.set_color("#2a2a2e")


def main():
    dia = sys.argv[1]
    cells = [[s2_epoch(c[0]), c[1], str(c[2]) == "1", c[3]]
             for c in json.loads(Path(sys.argv[2]).read_text())]
    trades = [t for t in json.loads(Path("/tmp/a9h2.json").read_text())["trades"]
              if t["sessao_id"] == dia]
    mids = [(s2(str(m[0])), float(m[1]))
            for m in json.loads(Path(sys.argv[3]).read_text())]
    agr_arq = Path(f"/tmp/agr_{dia}.json")
    agrs = [(s2_epoch(a[0]), a[1], a[2])
            for a in json.loads(agr_arq.read_text())] if agr_arq.exists() else []

    pasta = Path(sys.argv[4])
    pasta.mkdir(parents=True, exist_ok=True)

    t_ini, t_fim = int(min(c[0] for c in cells)), int(max(c[0] for c in cells))
    fatias = []
    ini = t_ini
    while ini < t_fim:
        fim = ini + FAIXA
        sub = [c for c in cells if ini <= c[0] < fim]
        if sub:
            tr = [t for t in trades if t.get("ts_entrada") and
                  ini <= s2(t["ts_entrada"]) < fim]
            if tr or len(sub) > 500:
                fatias.append((ini, fim, sub, tr))
        ini = fim

    for ini, fim, sub, tr in fatias:
        pl = min(c[1] for c in sub)
        ph = max(c[1] for c in sub)
        if ph - pl < 40:
            m = (pl + ph) / 2
            pl, ph = m - 20, m + 20
        else:
            pad = (ph - pl) * 0.07
            pl, ph = pl - pad, ph + pad

        mid_f = [m for m in mids if ini <= m[0] < fim]
        agr_f = [a for a in agrs if ini <= a[0] < fim]

        fig, (ax, ax2) = plt.subplots(
            2, 1, figsize=(15, 7.2), dpi=DPI,
            gridspec_kw={"height_ratios": [5.2, 1], "hspace": 0.06})
        fig.patch.set_facecolor("#0a0a0c")
        ax.set_facecolor("#0a0a0c")
        ax2.set_facecolor("#0a0a0c")

        monta_faixa(ax, sub, tr, mid_f, agr_f, ini, fim, pl, ph, FAIXA)
        desenha_agressao(ax2, agr_f, ini, FAIXA)

        tot = sum(t["pontos_liquidos"] for t in tr)
        hh, mm = ini // 3600, ini % 3600 // 60
        hh2, mm2 = fim // 3600, fim % 3600 // 60
        vc = sum(a[1] for a in agr_f)
        vv = sum(a[2] for a in agr_f)
        acertos = sum(1 for t in tr if t["pontos_liquidos"] > 0)
        ax.set_title(
            f"{dia}  {hh:02d}:{mm:02d}–{hh2:02d}:{mm2:02d}   "
            f"{len(tr)} trades · {tot:+.0f} pts · acerto {100*acertos/max(1,len(tr)):.0f}%   "
            f"agressão  {vc:.0f}c / {vv:.0f}v",
            color="#e8e8e8", fontsize=10*ESC, loc="left", family="monospace")

        for s in ax.spines.values():
            s.set_color("#2a2a2e")

        nome = pasta / f"{dia.replace('-','')}_{hh:02d}{mm:02d}.png"
        fig.tight_layout()
        fig.savefig(nome, facecolor="#0a0a0c", bbox_inches="tight")
        plt.close(fig)
        print(f"  {nome.name}: {len(tr)} trades {tot:+.0f}pts", flush=True)

    print(f"{dia}: {len(fatias)} faixas", flush=True)


if __name__ == "__main__":
    main()
