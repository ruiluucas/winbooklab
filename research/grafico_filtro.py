"""Grafico do efeito do filtro: o que sobrevive quando se exige cobertura.

LEITURA
    Cada linha e um dia. A barra mostra o dia inteiro dividido em:
      verde escuro  = capturado dentro do pregao
      verde claro   = capturado fora do pregao (after-market, residual)
      vermelho      = buraco
    A coluna da direita mostra quantos trades sobrevivem ao criterio e qual o
    resultado. Quando a cobertura e baixa, a barra fica vermelha e a linha
    aparece RISCADA — o dia nao entra na conta.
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
DIAS = ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19"]
PREGAO = (10 * 60, 17 * 60)


def carrega_cob(dia):
    arq = Path(f"/tmp/cob_{dia}.json")
    return {int(k): v for k, v in json.loads(arq.read_text()).items()} if arq.exists() else {}


def main():
    dados = json.loads(Path(sys.argv[1]).read_text())
    trades_todos = json.loads(Path("/tmp/a9h2.json").read_text())["trades"]
    validos = dados["validos"]
    aceitas = set(dados["aceitas"])
    cob = dados["cobertura"]

    fig = plt.figure(figsize=(15, 8.6), dpi=110 * ESC)
    fig.patch.set_facecolor("#0a0a0c")
    gs = fig.add_gridspec(4, 1, hspace=0.72, left=0.075, right=0.985,
                          top=0.855, bottom=0.05)

    for i, dia in enumerate(DIAS):
        ax = fig.add_subplot(gs[i])
        ax.set_facecolor("#0a0a0c")
        c = carrega_cob(dia)

        ini, fim = 9 * 60 + 45, 19 * 60 + 40
        xs = np.arange(ini, fim)
        dentro, fora, buraco = [], [], []
        for m in xs:
            tem = c.get(m, 0) > 0
            no_pregao = PREGAO[0] <= m < PREGAO[1]
            dentro.append(1.0 if (tem and no_pregao) else 0.0)
            fora.append(1.0 if (tem and not no_pregao) else 0.0)
            buraco.append(1.0 if not tem else 0.0)

        ax.bar(xs, dentro, width=1, color="#1c9e5c", linewidth=0, align="edge")
        ax.bar(xs, fora, width=1, color="#2b6b46", linewidth=0, align="edge",
               bottom=dentro)
        ax.bar(xs, buraco, width=1, color="#e5484d", alpha=0.38, linewidth=0,
               align="edge", bottom=np.add(dentro, fora))

        # trades validos (cheio) e os excluidos (oco, riscado)
        for t in trades_todos:
            if t["sessao_id"] != dia:
                continue
            h, mm = int(t["ts_entrada"][11:13]), int(t["ts_entrada"][14:16])
            tm = h * 60 + mm
            ok = t in validos
            ganhou = t["pontos_liquidos"] > 0
            ax.plot([tm], [1.26], marker="v", ms=6.5, zorder=6,
                    color=("#2ed684" if ganhou else "#ff5a5f") if ok else "none",
                    markeredgecolor=("#2ed684" if ganhou else "#ff5a5f"),
                    markeredgewidth=1.2 if not ok else 0.6)

        ax.axvspan(*PREGAO, color="#ffffff", alpha=0.03, zorder=0)
        for x in PREGAO:
            ax.axvline(x, color="#8a8a8a", lw=0.8, ls="--", alpha=0.5)
        ax.text(PREGAO[0] + 6, 1.40, "pregão", color="#7d7d7d", fontsize=6.5 * ESC,
                family="monospace", va="center")

        ax.set_xlim(ini, fim)
        ax.set_ylim(0, 1.5)
        ax.set_yticks([])
        ax.set_xticks([x * 60 for x in range(10, 20)])
        ax.set_xticklabels([f"{x:02d}h" for x in range(10, 20)],
                           color="#9a9a9a", fontsize=7.5 * ESC)
        for s in ax.spines.values():
            s.set_color("#2a2a2e")
            if dia not in aceitas:
                s.set_linestyle((0, (4, 3)))

        v = [t for t in validos if t["sessao_id"] == dia]
        pts = sum(t["pontos_liquidos"] for t in v)
        n_exc = sum(1 for t in trades_todos if t["sessao_id"] == dia) - len(v)
        pct = cob[dia]

        if dia in aceitas:
            cor = "#2ed684"
            txt = (f"{dia}   cobertura {pct:.0f}%   ·   ACEITA   ·   "
                   f"{len(v)} trades · {pts:+.0f} pts · {pts/max(1,len(v)):+.2f}/op")
        else:
            cor = "#e5484d"
            txt = (f"{dia}   cobertura {pct:.0f}%   ·   RECUSADA   ·   "
                   f"0 de {len(v)+n_exc} trades sobrevivem")

        ax.text(0, 1.22, txt, transform=ax.transAxes, color=cor,
                fontsize=8.6 * ESC, family="monospace", va="bottom")

    fig.text(0.075, 0.975, "FILTRO DE SESSÃO", color="#e8e8e8",
             fontsize=13 * ESC, family="monospace", weight="bold")
    fig.text(0.075, 0.938,
             "verde escuro = capturado no pregão   ·   verde claro = after-market   "
             "·   vermelho = buraco   ·   ▼ cheio = trade válido, vazado = excluído",
             color="#9a9a9a", fontsize=7.8 * ESC, family="monospace")

    tv = sum(t["pontos_liquidos"] for t in validos)
    fig.text(0.075, 0.905,
             f"resultado: {tv:+.1f} pts em {len(validos)} trades  "
             f"(de {sum(1 for _ in trades_todos)} originais)   ·   "
             f"critério: cobertura ≥ {dados.get('cob_min', 50):.0f}% do pregão",
             color="#c8c8c8", fontsize=8.6 * ESC, family="monospace")

    saida = sys.argv[2]
    fig.savefig(saida, facecolor="#0a0a0c", bbox_inches="tight")
    plt.close(fig)
    print(f"escrito {saida}")


if __name__ == "__main__":
    main()
