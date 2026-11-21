"""Grafico dos 4 mecanismos: magnitude bruta vs custo.

TRES PAINEIS
    1. MAGNITUDE BRUTA por mecanismo e horizonte, com IC95 (bootstrap por dia).
       A linha horizontal marca o custo otimista (7,6 pts). Tudo abaixo dela
       nao tem chance operacional — nao importa o sinal.
    2. POR DIA — cada ponto e um dia. Mostra se o efeito e consistente ou se
       depende de um dia so.
    3. LIQUIDO nos 3 cenarios de custo.

O GRAFICO EXISTE PARA MOSTRAR TAMANHO, NAO SINAL.
    Um mecanismo com media +0,58 e chamado "positivo" no relatorio; aqui ele
    aparece encostado no zero, longe da linha de custo. E a leitura certa.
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
FUNDO = "#0a0a0c"

CUSTO_OTIM = 7.6
CUSTO_REAL = 12.6
CUSTO_PESS = 22.6

NOMES = {"M1": "M1 fade de agressão", "M2": "M2 absorção",
         "M3": "M3 continuação de fluxo"}


def main():
    alvos = json.load(open("/tmp/holm.json"))
    d = json.load(open("/tmp/mecanismos.json"))

    fig = plt.figure(figsize=(15, 10.4), dpi=110 * ESC)
    fig.patch.set_facecolor(FUNDO)
    gs = fig.add_gridspec(2, 2, hspace=0.40, wspace=0.20,
                          left=0.068, right=0.982, top=0.868, bottom=0.06)

    # ---------- 1. magnitude bruta ----------
    ax = fig.add_subplot(gs[0, :])
    ax.set_facecolor(FUNDO)
    ax.axhline(0, color=CINZA, lw=1.0)
    ax.axhline(-CUSTO_OTIM, color=AMBAR, lw=1.5, ls="--")
    ax.text(0.1, -CUSTO_OTIM - 3.2, "custo otimista 7,6 pts — nada acima daqui é operável",
            color=AMBAR, fontsize=7 * ESC, family="monospace")
    ax.axhline(CUSTO_OTIM, color=AMBAR, lw=0.8, ls=":", alpha=0.5)

    rotulos, medias, los, his, cores = [], [], [], [], []
    x = 0
    pos = []
    for mec in ("M1", "M2", "M3"):
        for h in (20, 60, 300):
            a = next((z for z in alvos if z["mec"] == mec and z["h"] == h), None)
            if not a:
                continue
            pos.append(x)
            rotulos.append(f"{mec}\n{h}t")
            medias.append(a["media"])
            los.append(a["lo"])
            his.append(a["hi"])
            cores.append(VERMELHO if a["media"] < 0 else VERDE)
            x += 1
        x += 0.6

    for i, p in enumerate(pos):
        ax.errorbar(p, medias[i],
                    yerr=[[medias[i] - los[i]], [his[i] - medias[i]]],
                    fmt="o", ms=8, color=cores[i], ecolor=cores[i],
                    elinewidth=1.8, capsize=4, zorder=5)
    ax.set_xticks(pos)
    ax.set_xticklabels(rotulos, color=CINZA, fontsize=6.5 * ESC)
    ax.set_ylabel("retorno do mid (pts)", color=CINZA, fontsize=8 * ESC)
    ax.set_title("magnitude bruta por mecanismo e horizonte · IC95 por bootstrap de dia",
                 color="#e0e0e0", fontsize=9.5 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.tick_params(colors=CINZA, labelsize=7 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 2. por dia ----------
    ax = fig.add_subplot(gs[1, 0])
    ax.set_facecolor(FUNDO)
    ax.axhline(0, color=CINZA, lw=1.0)
    for mec, cor, marc in (("M1", VERMELHO, "o"), ("M2", AMBAR, "s"), ("M3", AZUL, "^")):
        for h in (60,):
            vals = []
            for dia in sorted(d[mec].keys()):
                r = d[mec][dia]
                if r and r.get("h") and r["h"].get(str(h)):
                    vals.append(r["h"][str(h)]["media"])
            if vals:
                ax.plot(range(len(vals)), vals, marker=marc, ms=7, lw=1.6,
                        color=cor, label=f"{mec} {h}t", alpha=0.9)
    ax.set_xticks(range(4))
    ax.set_xticklabels(["16/11", "17/11", "18/11", "19/11"], color=CINZA,
                       fontsize=7 * ESC)
    ax.set_ylabel("retorno do mid (pts)", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title("h=60 ticks, dia por dia · instabilidade é o padrão",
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
    best = [a for a in alvos if a["h"] == 60]
    nomes = [a["mec"] for a in best]
    x = np.arange(len(best))
    w = 0.26
    for k, (cen, custo, cor) in enumerate((("otimista", CUSTO_OTIM, AMBAR),
                                           ("realista", CUSTO_REAL, "#d08a3a"),
                                           ("pessimista", CUSTO_PESS, VERMELHO))):
        vals = [a["media"] - custo for a in best]
        ax.bar(x + (k - 1) * w, vals, width=w, color=cor, alpha=0.85, label=cen)
    ax.set_xticks(x)
    ax.set_xticklabels(nomes, color=CINZA, fontsize=8 * ESC)
    ax.set_ylabel("pts/evento líquidos", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title("líquido nos 3 cenários de custo · todos negativos",
                 color="#e0e0e0", fontsize=8.6 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.legend(facecolor="#16161a", edgecolor="#2a2a2e", labelcolor="#c8c8c8",
              fontsize=6.5 * ESC)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    fig.text(0.068, 0.968, "4 MECANISMOS · MAGNITUDE NÃO SUPERA CUSTO",
             color="#e8e8e8", fontsize=13 * ESC, family="monospace", weight="bold")
    fig.text(0.068, 0.932,
             "melhor bruto: M3 h60 = +0,58 pts (IC95 [−0,71; +1,91]) · "
             "custo mínimo 7,6 pts · nenhum mecanismo sobrevive",
             color=CINZA, fontsize=8 * ESC, family="monospace")

    fig.savefig(sys.argv[1], facecolor=FUNDO, bbox_inches="tight")
    plt.close(fig)
    print(f"escrito {sys.argv[1]}")


if __name__ == "__main__":
    main()
