"""Distribuicoes: onde o resultado mora e se a otimização e real.

QUATRO PAINEIS
    1. SUPERFICIE alvo x stop (sem parcial) — a cor mostra regiao estavel ou pico.
    2. PARCIAL muda o resultado? — cada linha e um nivel de parcial.
    3. DISTRIBUICAO por trade — a melhor config vs o baseline real. Se a
       distribuicao for assimetrica com cauda a esquerda, a media engana.
    4. BOOTSTRAP da melhor config — IC de trades e de dias. O de dias e o que
       vale: trades dentro do dia sao correlacionados.

A LEITURA QUE IMPORTA
    Otimização real aparece como PLATO: celulas vizinhas parecidas.
    Overfit aparece como PICO: uma celula boa cercada de ruins.
    Este grafico existe para distinguir os dois.
"""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ESC = 2.0
VERDE = "#2ed684"
VERMELHO = "#ff5a5f"
CINZA = "#9a9a9a"
AMBAR = "#e8b84b"
FUNDO = "#0a0a0c"
RNG = np.random.default_rng(42)


def main():
    d = json.loads(open("/tmp/otim.json").read())
    alvos, stops, parciais = d["alvos"], d["stops"], d["parciais"]
    grade = d["grade"]

    fig = plt.figure(figsize=(15, 10.6), dpi=110 * ESC)
    fig.patch.set_facecolor(FUNDO)
    gs = fig.add_gridspec(2, 2, hspace=0.40, wspace=0.20,
                          left=0.068, right=0.982, top=0.872, bottom=0.06)

    # ---------- 1. superficie sem parcial ----------
    ax = fig.add_subplot(gs[0, 0])
    ax.set_facecolor(FUNDO)
    M = np.array([[grade[f"{a}_{s}_None"]["pts_op"] for s in stops] for a in alvos])
    vmax = max(abs(M.min()), abs(M.max()))
    ax.imshow(M, cmap="RdYlGn", vmin=-vmax, vmax=vmax, aspect="auto")
    for i in range(len(alvos)):
        for j in range(len(stops)):
            val = M[i, j]
            ax.add_patch(plt.Rectangle((j - 0.40, i - 0.38), 0.80, 0.76,
                                       facecolor=FUNDO, alpha=0.78, edgecolor="none", zorder=3))
            ax.text(j, i, f"{val:+.1f}", ha="center", va="center", color="#ffffff",
                    fontsize=8.5 * ESC, family="monospace", weight="bold", zorder=4)
    ax.set_xticks(range(len(stops)))
    ax.set_xticklabels(stops, color=CINZA, fontsize=7.5 * ESC)
    ax.set_yticks(range(len(alvos)))
    ax.set_yticklabels(alvos, color=CINZA, fontsize=7.5 * ESC)
    ax.set_xlabel("stop (pts)", color=CINZA, fontsize=7.5 * ESC)
    ax.set_ylabel("alvo (pts)", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title("superfície alvo × stop · sem parcial (pts/op)",
                 color="#e0e0e0", fontsize=9 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 2. parcial por nivel ----------
    ax = fig.add_subplot(gs[0, 1])
    ax.set_facecolor(FUNDO)
    ax.axhline(0, color=CINZA, lw=0.9, ls="--", alpha=0.6)
    cores = {None: "#8a8a8a", 30: AMBAR, 40: "#5b8fd4", 50: VERDE}
    rot = {None: "sem parcial", 30: "parcial 30", 40: "parcial 40", 50: "parcial 50"}
    for p in parciais:
        ys = [grade[f"{a}_50_{p}"]["pts_op"] for a in alvos]
        ax.plot(alvos, ys, marker="o", ms=5, lw=1.8 * ESC,
                color=cores[p], label=rot[p])
    ax.set_xticks(alvos)
    ax.set_xlabel("alvo (pts) · stop fixo em 50", color=CINZA, fontsize=7.5 * ESC)
    ax.set_ylabel("pts/op", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title("a parcial muda a curva? (stop 50)",
                 color="#e0e0e0", fontsize=9 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.legend(facecolor="#16161a", edgecolor="#2a2a2e", labelcolor="#c8c8c8",
              fontsize=6.5 * ESC, loc="lower left")
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 3. distribuicao por trade ----------
    ax = fig.add_subplot(gs[1, 0])
    ax.set_facecolor(FUNDO)
    melhor = d["melhor"]
    a, s, p = melhor["alvo"], melhor["stop"], melhor["parcial"]
    sim = list(d["trades_sim"].values())
    real = [t for t in json.loads(
        open("/home/rui/Projetos/winbooklab/research/base/a9_validos.json").read())["trades"]]

    bins = np.linspace(-120, 130, 26)
    ax.hist([t["pontos_liquidos"] for t in real], bins=bins, alpha=0.55,
            color=VERMELHO, label="baseline real", edgecolor="none")
    ax.hist(sim, bins=bins, alpha=0.72, color=VERDE,
            label=f"alvo {a}/stop {s}/parcial {p}", edgecolor="none")
    ax.axvline(0, color=CINZA, lw=1.0, ls="--")
    ax.set_xlabel("pts por trade", color=CINZA, fontsize=7.5 * ESC)
    ax.set_ylabel("nº de trades", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title("distribuição por trade · a média esconde a forma",
                 color="#e0e0e0", fontsize=9 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.legend(facecolor="#16161a", edgecolor="#2a2a2e", labelcolor="#c8c8c8",
              fontsize=6.5 * ESC)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    for sp in ax.spines.values():
        sp.set_color("#2a2a2e")

    # ---------- 4. bootstrap ----------
    ax = fig.add_subplot(gs[1, 1])
    ax.set_facecolor(FUNDO)
    arr = np.array(sim)
    bt = np.array([arr[RNG.integers(0, len(arr), len(arr))].mean() for _ in range(8000)])
    ax.hist(bt, bins=55, color="#5b8fd4", alpha=0.8, edgecolor="none")
    ax.axvline(0, color=CINZA, lw=1.3, ls="--")
    ax.axvline(arr.mean(), color=AMBAR, lw=1.9)
    lo, hi, prob = d["boot_dias"]
    ax.axvline(lo, color=VERMELHO, lw=1.2, ls=":")
    ax.axvline(hi, color=VERMELHO, lw=1.2, ls=":")
    ax.set_xlabel("pts/op simulado", color=CINZA, fontsize=7.5 * ESC)
    ax.set_ylabel("frequência", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title(f"bootstrap · IC95 dias [{lo:+.1f}; {hi:+.1f}] · P(>0) = {prob:.0f}%",
                 color="#e0e0e0", fontsize=8.6 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.05, lw=0.5, axis="y")
    for sp in ax.spines.values():
        sp.set_color("#2a2a2e")

    fig.text(0.068, 0.968, "OTIMIZAÇÃO DE PARÂMETROS · platô ou pico?",
             color="#e8e8e8", fontsize=13 * ESC, family="monospace", weight="bold")
    fig.text(0.068, 0.932,
             f"{len(real)} trades · 4 dias · melhor da grade: alvo {a} / stop {s} / "
             f"parcial {p} = {melhor['pts_op']:+.2f} pts/op   ·   "
             f"IC95 cruza zero: não é resultado, é hipótese",
             color=CINZA, fontsize=7.6 * ESC, family="monospace")

    fig.savefig(sys.argv[1], facecolor=FUNDO, bbox_inches="tight")
    plt.close(fig)
    print(f"escrito {sys.argv[1]}")


if __name__ == "__main__":
    main()
