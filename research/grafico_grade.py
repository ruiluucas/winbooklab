"""Grade de alvo x stop simulada com MAE/MFE reais.

LEITURA
    Cada celula e o resultado em pts/op se o A9 tivesse usado aquele alvo e
    aquele stop. Verde = positivo, vermelho = negativo.

    O ponto importante NAO e achar a melhor celula — e achar PLATO. Se uma
    celula isolada e verde e as vizinhas sao vermelhas, e ruido. Se um bloco
    inteiro e verde, o efeito tem chance de ser real.

    DESEMPATE: quando o trade tocou alvo E stop no mesmo intervalo, o MAE/MFE
    nao sabe qual veio primeiro. A regra conta como STOP — assumir o melhor
    seria fabricar alpha.

RESSALVA (leia antes de usar)
    `mae_pts` e medido ate o FECHAMENTO real do trade, nao ate o stop. Um trade
    que o A9 fechou no stop de 60 pode ter passado de 80 depois. Simular stop
    de 50 sobre esse trade assume que ele seria fechado em 50 — verdadeiro so
    se o preco passou por 50 antes de ir a 80. Isso FAVORECE stops apertados.
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    d = json.loads(Path("/tmp/grade.json").read_text())
    alvos, stops = d["alvos"], d["stops"]

    M = np.array([[d["grade"][f"{a}_{s}"]["pts_op"] for s in stops] for a in alvos])
    A = np.array([[d["grade"][f"{a}_{s}"]["acerto"] for s in stops] for a in alvos])

    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(12, 8.4), dpi=110 * 2,
                                  gridspec_kw={"height_ratios": [3, 1.15],
                                               "hspace": 0.34})
    fig.patch.set_facecolor("#0a0a0c")

    # ---- heatmap ----
    ax.set_facecolor("#0a0a0c")
    vmax = max(abs(M.min()), abs(M.max()))
    im = ax.imshow(M, cmap="RdYlGn", vmin=-vmax, vmax=vmax, aspect="auto")

    for i, a in enumerate(alvos):
        for j, s in enumerate(stops):
            val = M[i, j]
            # FUNDO CHAPADO ESCURO por célula: resolve contraste de vez.
            # Texto branco sobre amarelo claro era ilegível, e escolher a cor
            # pelo valor falhava porque o colormap tem 3 zonas claras.
            ax.add_patch(plt.Rectangle((j - 0.42, i - 0.40), 0.84, 0.80,
                                       facecolor="#0a0a0c", alpha=0.72,
                                       edgecolor="none", zorder=3))
            ax.text(j, i - 0.06, f"{val:+.1f}", ha="center", va="center",
                    color="#ffffff", fontsize=10 * 1.4, family="monospace",
                    weight="bold", zorder=4)
            ax.text(j, i + 0.24, f"{A[i,j]:.0f}%", ha="center", va="center",
                    color="#b8b8b8", fontsize=6.4 * 1.4, family="monospace",
                    zorder=4)

    ax.set_xticks(range(len(stops)))
    ax.set_xticklabels([f"{s}" for s in stops], color="#c8c8c8",
                       fontsize=9 * 1.4, family="monospace")
    ax.set_yticks(range(len(alvos)))
    ax.set_yticklabels([f"{a}" for a in alvos], color="#c8c8c8",
                       fontsize=9 * 1.4, family="monospace")
    ax.set_xlabel("stop (pts)", color="#9a9a9a", fontsize=9 * 1.4)
    ax.set_ylabel("alvo (pts)", color="#9a9a9a", fontsize=9 * 1.4)
    ax.tick_params(colors="#9a9a9a")
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # marca a celula melhor
    i0, j0 = np.unravel_index(np.argmax(M), M.shape)
    ax.add_patch(plt.Rectangle((j0 - 0.5, i0 - 0.5), 1, 1, fill=False,
                               edgecolor="#ffffff", lw=2.6, zorder=5))
    # Sem rótulo dentro da grade: a borda branca já marca a melhor célula, e
    # qualquer texto ali cobre o vizinho. O valor está dito no subtítulo.
    ax.set_xlabel(f"stop (pts)  ·  melhor: alvo {alvos[i0]} / stop {stops[j0]} = "
                  f"{M[i0,j0]:+.1f} pts/op", color="#9a9a9a", fontsize=8.5 * 1.4)

    ax.set_title("alvo × stop · pts/op líquidos (e acerto %)",
                 color="#e8e8e8", fontsize=11 * 1.4, family="monospace",
                 loc="left", pad=12)

    # ---- painel de platô: media por stop e por alvo ----
    ax2.set_facecolor("#0a0a0c")
    media_stop = M.mean(axis=0)
    media_alvo = M.mean(axis=1)

    w = 0.38
    x = np.arange(len(stops))
    ax2.bar(x - w / 2, media_stop, width=w, color=[
        "#2ed684" if v > 0 else "#ff5a5f" for v in media_stop], alpha=0.85,
        label="média por stop")
    for i, v in enumerate(media_stop):
        ax2.text(i - w / 2, v + (0.25 if v >= 0 else -0.55), f"{v:+.1f}",
                 ha="center", color="#e0e0e0", fontsize=7 * 1.4, family="monospace")
    ax2.axhline(0, color="#9a9a9a", lw=1.0)
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"stop {s}" for s in stops], color="#c8c8c8",
                        fontsize=7.5 * 1.4, family="monospace")
    ax2.tick_params(colors="#9a9a9a", labelsize=6.5 * 1.4, left=False, labelleft=False)
    ax2.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    for s in ax2.spines.values():
        s.set_color("#2a2a2e")
    ax2.set_title(f"média por coluna · baseline real {d['baseline_pts_op']:+.1f} pts/op",
                  color="#c8c8c8", fontsize=8.5 * 1.4, family="monospace",
                  loc="left", pad=8)

    fig.text(0.012, 0.975, "SIMULAÇÃO ALVO × STOP · MAE/MFE reais",
             color="#e8e8e8", fontsize=12 * 1.4, family="monospace", weight="bold")
    fig.text(0.012, 0.945,
             "desempate a favor do stop · stop apertado é favorecido (MAE mede até "
             "o fechamento real) · 51 trades, 4 dias",
             color="#9a9a9a", fontsize=7 * 1.4, family="monospace")

    fig.savefig(sys.argv[1], facecolor="#0a0a0c", bbox_inches="tight")
    plt.close(fig)
    print(f"escrito {sys.argv[1]}")


if __name__ == "__main__":
    main()
