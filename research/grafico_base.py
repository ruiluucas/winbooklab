"""Anatomia da base valida: o que 51 trades mostram, em grafico.

QUATRO PAINEIS, uma pergunta cada
    1. CURVA      — o resultado acumulado ao longo dos 51 trades. Mostra se o
                    prejuizo e distribuido ou concentrado num trecho.
    2. DURACAO    — dispersao de pontos por tempo de vida do trade. A hipotese
                    do operador (trades curtos morrem) aparece aqui se for
                    verdade: eixo x = segundos, y = pontos.
    3. ACERTO     — alvo vs stop, com a linha do ponto de equilibrio. 39% de
                    acerto contra 41% necessario: a distancia e o tamanho do
                    problema.
    4. POR DIA    — os 4 dias lado a lado. Um positivo, tres negativos; se o
                    negativo e um dia so, o diagnostico muda.

NAO OTIMIZO NADA AQUI. So mostro o que existe na base.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ESC = 2.0
VERDE = "#2ed684"
VERMELHO = "#ff5a5f"
CINZA = "#9a9a9a"
FUNDO = "#0a0a0c"


def main():
    d = json.loads(Path(sys.argv[1]).read_text())
    tr = d["trades"]

    # ordena por tempo
    tr.sort(key=lambda t: t["ts_entrada"])

    # ---- 1. curva acumulada ----
    acum, ys = 0.0, [0.0]
    for t in tr:
        acum += t["pontos_liquidos"]
        ys.append(acum)
    xs = np.arange(len(ys))

    fig = plt.figure(figsize=(15, 10.2), dpi=110 * ESC)
    fig.patch.set_facecolor(FUNDO)
    gs = fig.add_gridspec(2, 2, hspace=0.34, wspace=0.16,
                          left=0.065, right=0.982, top=0.875, bottom=0.055)

    # ---------- 1. curva ----------
    ax = fig.add_subplot(gs[0, 0])
    ax.set_facecolor(FUNDO)
    ax.axhline(0, color=CINZA, lw=0.9, ls="--", alpha=0.6)
    cor_curva = VERDE if acum > 0 else VERMELHO
    ax.plot(xs, ys, color=cor_curva, lw=1.9 * ESC, solid_capstyle="round")
    ax.fill_between(xs, 0, ys, color=cor_curva, alpha=0.12)
    # marca os dias
    for dia in sorted({t["sessao_id"] for t in tr}):
        i = next(i for i, t in enumerate(tr) if t["sessao_id"] == dia)
        ax.axvline(i, color="#3a3a40", lw=0.8)
        ax.text(i + 0.6, max(ys) * 0.92, dia[5:], color=CINZA,
                fontsize=6.5 * ESC, family="monospace")
    ax.set_title(f"resultado acumulado · {acum:+.0f} pts em {len(tr)} trades",
                 color="#e0e0e0", fontsize=9 * ESC, family="monospace", loc="left", pad=10)
    ax.set_xlabel("trade #", color=CINZA, fontsize=7 * ESC)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 2. duracao x pontos ----------
    ax = fig.add_subplot(gs[0, 1])
    ax.set_facecolor(FUNDO)
    ax.axhline(0, color=CINZA, lw=0.9, ls="--", alpha=0.6)
    ax.axvline(60, color="#e8b84b", lw=1.1, ls=":", alpha=0.85)
    for t in tr:
        dur = (datetime.fromisoformat(t["ts_saida"])
               - datetime.fromisoformat(t["ts_entrada"])).total_seconds()
        ganhou = t["pontos_liquidos"] > 0
        ax.scatter(dur, t["pontos_liquidos"], s=34 * ESC,
                   color=VERDE if ganhou else VERMELHO, alpha=0.8,
                   edgecolors=FUNDO, linewidths=0.5, zorder=3)
    ax.set_xscale("log")
    ax.set_title("pontos por duração do trade · linha = 60 s",
                 color="#e0e0e0", fontsize=9 * ESC, family="monospace", loc="left", pad=10)
    ax.set_xlabel("segundos (log)", color=CINZA, fontsize=7 * ESC)
    ax.set_ylabel("pts", color=CINZA, fontsize=7 * ESC)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    n_curtos = sum(1 for t in tr
                   if (datetime.fromisoformat(t["ts_saida"])
                       - datetime.fromisoformat(t["ts_entrada"])).total_seconds() < 60)
    ax.text(0.02, 0.06, f"< 60 s: {n_curtos} de {len(tr)} ({100*n_curtos/len(tr):.0f}%)",
            transform=ax.transAxes, color="#e8b84b", fontsize=7.5 * ESC, family="monospace")

    # ---------- 3. acerto vs breakeven ----------
    ax = fig.add_subplot(gs[1, 0])
    ax.set_facecolor(FUNDO)
    alvo = [t for t in tr if "alvo" in t["motivo"]]
    stop = [t for t in tr if "stop" in t["motivo"]]
    outros = [t for t in tr if t not in alvo and t not in stop]
    acerto = 100 * len(alvo) / len(tr)
    # ponto de equilibrio: precisa acertar 1/(1+RR)
    rr = 110 / 75      # alvo p60 / stop p30 medidos
    breakeven = 100 / (1 + rr)

    barras = ax.bar([0, 1], [acerto, 100 - acerto], width=0.55,
                    color=[VERDE, VERMELHO], alpha=0.85)
    ax.axhline(breakeven, color="#e8b84b", lw=1.4, ls="--")
    ax.text(1.42, breakeven + 1.5, f"equilíbrio {breakeven:.0f}%",
            color="#e8b84b", fontsize=7.5 * ESC, family="monospace", ha="right")
    ax.set_ylim(0, 100)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["acertou", "errou"], color=CINZA, fontsize=8 * ESC)
    ax.set_title(f"acerto {acerto:.0f}% · precisa {breakeven:.0f}% para empatar",
                 color="#e0e0e0", fontsize=9 * ESC, family="monospace", loc="left", pad=10)
    for b, v in zip(barras, [acerto, 100 - acerto]):
        ax.text(b.get_x() + b.get_width() / 2, v + 2, f"{v:.0f}%",
                ha="center", color="#e0e0e0", fontsize=9 * ESC,
                family="monospace", weight="bold")
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC, left=False, labelleft=False)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 4. por dia ----------
    ax = fig.add_subplot(gs[1, 1])
    ax.set_facecolor(FUNDO)
    dias = sorted({t["sessao_id"] for t in tr})
    pts = [sum(t["pontos_liquidos"] for t in tr if t["sessao_id"] == d_) for d_ in dias]
    cores = [VERDE if p > 0 else VERMELHO for p in pts]
    ax.bar(range(len(dias)), pts, color=cores, alpha=0.85, width=0.6)
    ax.axhline(0, color=CINZA, lw=0.9)
    for i, (p, d_) in enumerate(zip(pts, dias)):
        n = sum(1 for t in tr if t["sessao_id"] == d_)
        ax.text(i, p + (18 if p >= 0 else -32), f"{p:+.0f}", ha="center",
                color=cores[i], fontsize=8.5 * ESC, family="monospace", weight="bold")
        ax.text(i, -0.14, f"{n} tr", ha="center", color=CINZA,
                fontsize=6.5 * ESC, family="monospace", transform=ax.get_xaxis_transform())
    ax.set_xticks(range(len(dias)))
    ax.set_xticklabels([d_[5:] for d_ in dias], color=CINZA, fontsize=8 * ESC)
    ax.set_title("resultado por sessão", color="#e0e0e0",
                 fontsize=9 * ESC, family="monospace", loc="left", pad=10)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, axis="y")
    lim = max(abs(min(pts)), abs(max(pts))) * 1.35
    ax.set_ylim(-lim, lim)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    fig.text(0.065, 0.972, "ANATOMIA DA BASE VÁLIDA · A9",
             color="#e8e8e8", fontsize=13 * ESC, family="monospace", weight="bold")
    fig.text(0.065, 0.938,
             f"{len(tr)} trades · {acum:+.0f} pts · {acum/len(tr):+.2f} pts/op"
             f"   ·   só captura com bloco ≥ 10 min, dentro do pregão 10h–17h",
             color=CINZA, fontsize=8 * ESC, family="monospace")

    fig.savefig(sys.argv[2], facecolor=FUNDO, bbox_inches="tight")
    plt.close(fig)
    print(f"escrito {sys.argv[2]}")
    print(f"  {len(tr)} trades · {acum:+.0f} pts · acerto {acerto:.0f}% "
          f"(equilibrio {breakeven:.0f}%) · {n_curtos} curtos")


if __name__ == "__main__":
    main()
