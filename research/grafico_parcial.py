"""Parcial: o que o tape reading faria, medido nos 51 trades.

TRES PAINEIS
    1. O DIAGNOSTICO — quanto cada trade andou a favor ANTES de morrer. A barra
       e o MFE; verde se o trade acabou bem, vermelho se morreu no stop. A linha
       em 30 mostra quantos stops teriam chance de salvar alguma coisa.
    2. A CURVA — resultado com parcial em cada nivel (20 a 60 pts), comparado
       com o baseline real e com "sem parcial, alvo 90 / stop 50".
    3. A FRACAO — quanto sai na parcial (1/4, 1/3, 1/2, 2/3). Se a linha for
       plana, a fracao nao importa; se subir, mais parcial e melhor.

O QUE NAO ESTA SENDO MOSTRADO, E POR QUE
    O MAE/MFE mede até o FECHAMENTO REAL do trade. Um trade que o A9 fechou no
    stop de 60 nao mostra o que aconteceria depois. Entao esta simulacao e
    CONSERVADORA para a parcial: ela nao inventa o caso "a parcial sairia e o
    preco voltaria ainda mais". O ganho da parcial aqui e o PISO.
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


def main():
    d = json.loads(open("/tmp/parcial.json").read())
    linhas = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
    base = json.loads(open("/home/rui/Projetos/winbooklab/research/base/a9_validos.json").read())
    chave = {(t["sessao_id"], t["ordem_na_sessao"]) for t in base["trades"]}
    v = [l for l in linhas if (l["sessao_id"], l["ordem_na_sessao"]) in chave]

    fig = plt.figure(figsize=(15, 9.6), dpi=110 * ESC)
    fig.patch.set_facecolor(FUNDO)
    gs = fig.add_gridspec(2, 2, hspace=0.38, wspace=0.19,
                          left=0.068, right=0.982, top=0.87, bottom=0.06)

    # ---------- 1. MFE de cada trade ----------
    ax = fig.add_subplot(gs[0, :])
    ax.set_facecolor(FUNDO)
    ordenados = sorted(v, key=lambda t: t["mfe_pts"])
    xs = np.arange(len(ordenados))
    mfes = [t["mfe_pts"] for t in ordenados]
    cores = [VERDE if t["pontos_liquidos"] > 0 else VERMELHO for t in ordenados]
    ax.bar(xs, mfes, color=cores, alpha=0.85, width=0.86)

    ax.axhline(30, color=AMBAR, lw=1.5, ls="--")
    ax.text(len(v) - 0.5, 32, "parcial em 30 pts", color=AMBAR, fontsize=7.5 * ESC,
            family="monospace", ha="right")
    ax.axhline(110, color=AZUL, lw=1.2, ls=":")
    ax.text(len(v) - 0.5, 112, "alvo atual 110", color=AZUL, fontsize=7.5 * ESC,
            family="monospace", ha="right")

    # marca os que morreram no stop mas andaram +30 a favor
    salvos = [i for i, t in enumerate(ordenados)
              if "stop" in t["motivo"] and t["mfe_pts"] >= 30]
    for i in salvos:
        ax.plot(i, mfes[i] + 5, marker="v", ms=5.5, color=AMBAR, zorder=5)

    ax.set_xlim(-1, len(v))
    ax.set_ylabel("MFE — melhor excursão a favor (pts)", color=CINZA, fontsize=7.5 * ESC)
    ax.set_xlabel("trades, ordenados pelo quanto andaram a favor", color=CINZA,
                  fontsize=7.5 * ESC)
    ax.set_title(f"quanto cada trade andou a favor antes de fechar · "
                 f"{d['stops_salvos']} stops (▼) passaram de 30 pts",
                 color="#e0e0e0", fontsize=9 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 2. curva por nivel de parcial ----------
    ax = fig.add_subplot(gs[1, 0])
    ax.set_facecolor(FUNDO)
    niveis = sorted(int(k) for k in d["curvas"])
    pess = [d["curvas"][str(n)]["pessimista"] for n in niveis]
    ax.axhline(0, color=CINZA, lw=0.9, ls="--", alpha=0.6)
    ax.axhline(d["baseline"], color=VERMELHO, lw=1.4, ls=":")
    ax.text(niveis[-1], d["baseline"] - 0.9, f"baseline {d['baseline']:+.1f}",
            color=VERMELHO, fontsize=6.5 * ESC, family="monospace", ha="right")
    ax.plot(niveis, pess, marker="o", ms=5, color=AMBAR, lw=1.9 * ESC,
            solid_capstyle="round")
    for n, y in zip(niveis, pess):
        ax.text(n, y + 0.55, f"{y:+.1f}", ha="center", color=AMBAR,
                fontsize=6.5 * ESC, family="monospace")
    ax.set_xticks(niveis)
    ax.set_ylabel("pts/op", color=CINZA, fontsize=7.5 * ESC)
    ax.set_xlabel("nível da parcial (pts a favor)", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title("resultado com parcial 50% · resto alvo 110 / stop 75",
                 color="#e0e0e0", fontsize=8.6 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 3. fracao ----------
    ax = fig.add_subplot(gs[1, 1])
    ax.set_facecolor(FUNDO)
    fr = sorted((float(k), val) for k, val in d["fracoes"].items())
    xs2 = [f for f, _ in fr]
    ys2 = [val["pessimista"] for _, val in fr]
    ax.axhline(0, color=CINZA, lw=0.9, ls="--", alpha=0.6)
    ax.plot(xs2, ys2, marker="o", ms=6, color=AZUL, lw=1.9 * ESC)
    for x, y in zip(xs2, ys2):
        ax.text(x, y + 0.22, f"{y:+.1f}", ha="center", color=AZUL,
                fontsize=6.5 * ESC, family="monospace")
    ax.set_xticks(xs2)
    ax.set_xticklabels(["1/4", "1/3", "1/2", "2/3"], color=CINZA, fontsize=7.5 * ESC)
    ax.set_ylabel("pts/op", color=CINZA, fontsize=7.5 * ESC)
    ax.set_xlabel("fração que sai na parcial (em 30 pts)", color=CINZA, fontsize=7.5 * ESC)
    ax.set_title("a fração importa? (linha plana = não)",
                 color="#e0e0e0", fontsize=8.6 * ESC, family="monospace",
                 loc="left", pad=10)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    fig.text(0.068, 0.968, "PARCIAL · o caso do tape reading, medido",
             color="#e8e8e8", fontsize=13 * ESC, family="monospace", weight="bold")
    fig.text(0.068, 0.934,
             f"{len(v)} trades · {d['stops_salvos']} de {d['stops_total']} stops "
             f"andaram +30 a favor antes de morrer (45%)   ·   "
             f"simulação conservadora: MAE/MFE medem até o fechamento real",
             color=CINZA, fontsize=7.6 * ESC, family="monospace")

    fig.savefig(sys.argv[2], facecolor=FUNDO, bbox_inches="tight")
    plt.close(fig)
    print(f"escrito {sys.argv[2]}")


if __name__ == "__main__":
    main()
