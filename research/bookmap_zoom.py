"""Bookmap com ZOOM: um painel por entrada, 5 minutos em volta do trade.

POR QUE 5 MINUTOS
    As faixas de 30 min mostravam o contexto mas nao a ENTRADA. Medido: numa
    faixa de 30 min o candle de 1 min ocupa 3% da largura; o retangulo do trade
    inteiro fica com 2 px. Impossivel ver onde ele entrou no book.

    Aqui cada painel e de 300 s em volta da entrada (-90 s antes, +210 s
    depois), com a escala de preco do TRECHO, nao do dia. O heatmap usa
    resolucao de 1 s x 1 tick (5 pts), que e o maximo que o dado permite.

O QUE APARECE EM CADA PAINEL
    fundo   liquidez do book: verde bid, vermelho ask, intensidade = volume
    linha   mid
    faixa   a entrada (linha vertical) e o alvo/stop em horizontal
    caixa   o retangulo do trade: x = duracao, y = entrada->saida
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

ESC = 2.0
ANTES, DEPOIS = 90, 210      # segundos em volta da entrada
TICK = 2.5     # meio tick do WIN: dobra a densidade vertical do heatmap

CMAP_BID = LinearSegmentedColormap.from_list("bid", [
    (0.00, (0.03, 0.06, 0.04, 0.0)), (0.10, (0.05, 0.28, 0.17, 0.6)),
    (0.35, (0.10, 0.62, 0.34, 0.9)), (0.65, (0.22, 0.88, 0.55, 1.0)),
    (1.00, (0.80, 1.00, 0.90, 1.0)),
])
CMAP_ASK = LinearSegmentedColormap.from_list("ask", [
    (0.00, (0.06, 0.03, 0.03, 0.0)), (0.10, (0.30, 0.05, 0.08, 0.6)),
    (0.35, (0.68, 0.10, 0.15, 0.9)), (0.65, (0.94, 0.28, 0.32, 1.0)),
    (1.00, (1.00, 0.85, 0.85, 1.0)),
])


def s2(iso):
    return int(iso[11:13]) * 3600 + int(iso[14:16]) * 60 + int(iso[17:19])


def s2_epoch(v):
    from datetime import datetime
    d = datetime.fromtimestamp(float(v))
    return d.hour * 3600 + d.minute * 60 + d.second


def painel(ax, cells, mid, t_ent, trade):
    """Desenha uma janela de 5 min em volta da entrada."""
    t0, t1 = t_ent - ANTES, t_ent + DEPOIS
    sub = [c for c in cells if t0 <= c[0] <= t1]
    if len(sub) < 30:
        return False

    pl = min(c[1] for c in sub)
    ph = max(c[1] for c in sub)
    span = max(40.0, ph - pl)
    pad = span * 0.12
    pl, ph = pl - pad, ph + pad

    nb_t = int((t1 - t0) / 2)      # bin de 2 s: preenche buraco de leitura
    nb_p = int((ph - pl) / TICK) + 1
    gb = np.zeros((nb_p, nb_t))
    ga = np.zeros((nb_p, nb_t))
    vols = sorted(c[3] for c in sub) or [1]
    p95 = max(1.0, vols[int(len(vols) * 0.95)])

    for t, p, lado, v in sub:
        it = int((t - t0) / 2)
        ip = int((p - pl) / TICK)
        if not (0 <= it < nb_t and 0 <= ip < nb_p):
            continue
        vn = 100.0 * min(1.0, np.log1p(v) / np.log1p(p95))
        if lado:
            ga[ip, it] = max(ga[ip, it], vn)
        else:
            gb[ip, it] = max(gb[ip, it], vn)

    ax.set_facecolor("#0a0a0c")

    # HEATMAP COMO SCATTER, NAO IMSHOW.
    # `imshow` com 300x54 celulas em 2.772 pontos ficou invisivel: a grade e
    # esparsa e a interpolacao dilu0ui. Cada nivel do book vira um PONTO cujo
    # tamanho e a intensidade — cobre o intervalo sem depender de grade cheia.
    for g, cor_base, lado in ((gb, (30, 170, 105), 0), (ga, (215, 75, 82), 1)):
        ys, xs_, ss_, al_ = [], [], [], []
        for ip in range(nb_p):
            for it in range(nb_t):
                val = g[ip, it]
                if val <= 0:
                    continue
                preco = pl + ip * TICK
                instante = t0 + it * 2
                ys.append(preco)
                xs_.append(instante)
                ss_.append(6 + 46 * (val / 100.0) ** 0.8)
                al_.append(0.10 + 0.80 * (val / 100.0) ** 0.55)
        if xs_:
            rgba = [(cor_base[0] / 255, cor_base[1] / 255, cor_base[2] / 255, a)
                    for a in al_]
            ax.scatter(xs_, ys, s=ss_, c=rgba, marker="s", linewidths=0, zorder=1)

    # mid
    ms = [(t, p) for t, p in mid if t0 <= t <= t1]
    if len(ms) > 1:
        ax.plot([m[0] for m in ms], [m[1] for m in ms], color="#ffffff",
                lw=1.3, zorder=5, solid_capstyle="round")

    # entrada
    ax.axvline(t_ent, color="#ffffff", lw=1.6, ls="--", alpha=0.85, zorder=6)
    ax.axhline(trade["entrada"], color="#8a8a8a", lw=0.8, ls=":", alpha=0.7, zorder=4)

    # trade
    x0 = max(s2(trade["ts_entrada"]), t0)
    x1 = min(s2(trade["ts_saida"]), t1)
    y0, y1 = trade["entrada"], trade["saida"]
    ganhou = trade["pontos_liquidos"] > 0
    c = "#2ed684" if ganhou else "#ff5a5f"
    w = max(x1 - x0, 3)
    ax.add_patch(plt.Rectangle((x0, min(y0, y1)), w, max(abs(y1 - y0), TICK * 0.8),
                               facecolor=c, alpha=0.35, edgecolor=c, lw=2.2, zorder=7))

    ax.set_xlim(t0, t1)
    ax.set_ylim(pl - 3, ph + 3)
    ax.tick_params(colors="#9a9a9a", labelsize=5.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.05, lw=0.4, zorder=2)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")
    return True


def main():
    dia = sys.argv[1]
    cells = [[s2_epoch(c[0]), c[1], str(c[2]) == "1", c[3]]
             for c in json.loads(Path(sys.argv[2]).read_text())]
    mids = [(s2(str(m[0])), float(m[1]))
            for m in json.loads(Path(sys.argv[3]).read_text())]
    todos = [t for t in json.loads(Path("/tmp/a9h2.json").read_text())["trades"]
             if t["sessao_id"] == dia and t.get("ts_entrada")]

    pasta = Path(sys.argv[4])
    pasta.mkdir(parents=True, exist_ok=True)

    for t in todos:
        te = s2(t["ts_entrada"])
        fig, ax = plt.subplots(figsize=(13, 5.6), dpi=110 * ESC)
        fig.patch.set_facecolor("#0a0a0a")
        ok = painel(ax, cells, mids, te, t)
        if not ok:
            plt.close(fig)
            continue

        hh, mm, ss = t["ts_entrada"][11:19].split(":")
        dur = s2(t["ts_saida"]) - te
        ganhou = t["pontos_liquidos"] > 0
        ax.set_title(
            f"{dia}  entrada {hh}:{mm}:{ss}   ·   "
            f"{'LONG' if t['direcao']>0 else 'SHORT'} @ {t['entrada']:.0f}   ·   "
            f"{t['pontos_liquidos']:+.1f} pts   ·   durou {dur}s   ·   "
            f"{t['motivo'].split(':')[-1]}",
            color="#2ed684" if ganhou else "#ff5a5f",
            fontsize=9 * ESC, family="monospace", loc="left", pad=10)

        nome = pasta / f"{dia.replace('-','')}_{hh}{mm}{ss}.png"
        fig.tight_layout()
        fig.savefig(nome, facecolor="#0a0a0a", bbox_inches="tight")
        plt.close(fig)

    print(f"{dia}: {len(list(pasta.glob(f'{dia.replace(chr(45),chr(39))}*.png')))} paineis")


if __name__ == "__main__":
    main()
