"""M4 — reposicao aparente: magnitudo, consistencia e liquido.

TRES PAINEIS
    1. POR DIA — retorno em 20/60/300 ticks, dia a dia. A dispersao entre dias
       e o dado principal: mostra que o sinal troca de sinal.
    2. EXECUTAVEL vs PLACEBO — retorno com latencia de 50 ms comparado ao
       placebo (mesmo evento, 5 min depois). Se evento ~ placebo, nao ha sinal.
    3. LIQUIDO nos 3 cenarios — todos negativos, como nos outros mecanismos.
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
AZUL = "#5b8fd4"
ROXO = "#a97bf0"
FUNDO = "#0a0a0c"

CENARIOS = {"otimista 7,6": 7.6, "realista 12,6": 12.6, "pessimista 22,6": 22.6}


def main():
    d = json.load(open("/tmp/m4.json"))
    pd_ = d["por_dia"]
    dias = sorted(pd_.keys())
    H = [20, 60, 300]

    fig = plt.figure(figsize=(15, 9.8), dpi=110 * ESC)
    fig.patch.set_facecolor(FUNDO)
    gs = fig.add_gridspec(2, 2, hspace=0.42, wspace=0.20,
                          left=0.07, right=0.982, top=0.862, bottom=0.06)

    # ---------- 1. por dia ----------
    ax = fig.add_subplot(gs[0, :])
    ax.set_facecolor(FUNDO)
    ax.axhline(0, color=CINZA, lw=1.0)
    cores = {20: VERDE, 60: AMBAR, 300: AZUL}
    w = 0.26
    x = np.arange(len(dias))
    for k, h in enumerate(H):
        vals = []
        for dia in dias:
            x_ = (pd_[dia]["h"].get(str(h)) or {}).get("media")
            vals.append(x_ if x_ is not None else 0)
        ax.bar(x + (k - 1) * w, vals, width=w, color=cores[h], alpha=0.85,
               label=f"{h} ticks")
        for i, v in enumerate(vals):
            ax.text(x[i] + (k - 1) * w, v + (0.35 if v >= 0 else -0.9),
                    f"{v:+.1f}", ha="center", color=cores[h],
                    fontsize=6.5 * ESC, family="monospace")
    ax.axhline(-7.6, color=VERMELHO, lw=1.3, ls="--", alpha=0.8)
    ax.text(len(dias) - 0.45, -7.0, "custo otimista 7,6", color=VERMELHO,
            fontsize=6.8 * ESC, family="monospace", ha="right")
    ax.set_xticks(x)
    ax.set_xticklabels([d_ for d_ in dias], color=CINZA, fontsize=8 * ESC)
    ax.set_ylabel("retorno do mid (pts)", color=CINZA, fontsize=8 * ESC)
    ax.set_title("M4 reposição aparente · retorno por dia e horizonte · "
                 "o sinal troca de direção entre dias",
                 color="#e0e0e0", fontsize=9.5 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.legend(facecolor="#16161a", edgecolor="#2a2a2e", labelcolor="#c8c8c8",
              fontsize=7 * ESC)
    ax.tick_params(colors=CINZA, labelsize=7 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 2. executavel vs placebo ----------
    ax = fig.add_subplot(gs[1, 0])
    ax.set_facecolor(FUNDO)
    ax.axhline(0, color=CINZA, lw=1.0)
    ex, pl = [], []
    for dia in dias:
        e = ((pd_[dia]["h"].get("60") or {}).get("exec") or {}).get("media")
        p = (pd_[dia]["placebo"].get("60") or {}).get("media")
        ex.append(e if e is not None else 0)
        pl.append(p if p is not None else 0)
    x = np.arange(len(dias))
    ax.bar(x - 0.19, ex, width=0.36, color=VERDE, alpha=0.85, label="evento (exec 50ms)")
    ax.bar(x + 0.19, pl, width=0.36, color=ROXO, alpha=0.85, label="placebo (5 min depois)")
    ax.set_xticks(x)
    ax.set_xticklabels(dias, color=CINZA, fontsize=7 * ESC)
    ax.set_ylabel("pts em 60 ticks", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title("evento vs placebo · não há separação",
                 color="#e0e0e0", fontsize=8.6 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.legend(facecolor="#16161a", edgecolor="#2a2a2e", labelcolor="#c8c8c8",
              fontsize=6.5 * ESC)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 3. liquido ----------
    ax = fig.add_subplot(gs[1, 1])
    ax.set_facecolor(FUNDO)
    ax.axhline(0, color=CINZA, lw=1.2)
    medias = [np.mean([(pd_[d_]["h"].get(str(h)) or {}).get("media", 0) for d_ in dias])
              for h in H]
    x = np.arange(len(H))
    w2 = 0.26
    for k, (nome, custo) in enumerate(CENARIOS.items()):
        vals = [m - custo for m in medias]
        ax.bar(x + (k - 1) * w2, vals, width=w2, alpha=0.85,
               color=[AMBAR, "#d08a3a", VERMELHO][k], label=nome)
        for i, v in enumerate(vals):
            ax.text(x[i] + (k - 1) * w2, v - 1.4, f"{v:+.0f}", ha="center",
                    color=CINZA, fontsize=5.8 * ESC, family="monospace")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{h}t" for h in H], color=CINZA, fontsize=8 * ESC)
    ax.set_ylabel("pts/evento líquidos", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title("líquido nos 3 cenários · negativo em todos",
                 color="#e0e0e0", fontsize=8.6 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.legend(facecolor="#16161a", edgecolor="#2a2a2e", labelcolor="#c8c8c8",
              fontsize=6.2 * ESC)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    tot_ind = sum(v["n_indep"] for v in pd_.values())
    fig.text(0.07, 0.968, "M4 — REPOSIÇÃO APARENTE DO BOOK",
             color="#e8e8e8", fontsize=13 * ESC, family="monospace", weight="bold")
    fig.text(0.07, 0.932,
             f"{tot_ind:,} eventos independentes em 3 dias elegíveis (19/11 excluído: "
             f"snapshots a 2,1 s) · melhor horizonte: 20t = +0,02 pts · "
             f"placebo indistinguível",
             color=CINZA, fontsize=8 * ESC, family="monospace")

    fig.savefig(sys.argv[1], facecolor=FUNDO, bbox_inches="tight")
    plt.close(fig)
    print(f"escrito {sys.argv[1]}")


if __name__ == "__main__":
    main()
