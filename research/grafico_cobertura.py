"""Gráfico de cobertura da captura: onde eu gravei e onde faltei.

POR QUE ESTE GRAFICO
    O Rui pediu para investigar 19/11, o dia que parecia positivo (+143 pts).
    A causa nao estava na estrategia: o coletor ficou 6 h fora e o A9 operou de
    16:55 a 19:30 — depois do fechamento do pregao. Nenhuma media de resultado
    faz sentido em cima de um dia em que o dado nao existe.

    Este painel mostra a COBERTURA por minuto do pregao, dia a dia. Barra cheia
    = coletou; vazio = buraco. E a primeira coisa a olhar antes de qualquer
    numero: se o dado falta, o numero nao vale.
"""
import json
import os
import sys
from datetime import datetime, timedelta

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

ESC = 2.0
DPI = 110 * ESC

DIAS = ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19"]

# COBERTURA: vem de JSON extraido por psql antes (o python do sistema tem
# matplotlib mas nao psycopg2; o venv do core tem psycopg2 mas nao matplotlib).
# Separar dado de desenho evita brigar com o ambiente.
cobertura = {}
for dia in DIAS:
    arq = Path(f"/tmp/cob_{dia}.json")
    if arq.exists():
        cobertura[dia] = {int(k): v for k, v in json.loads(arq.read_text()).items()}
    else:
        cobertura[dia] = {}

# ---- trades ----
trades = json.loads(open(sys.argv[1]).read())["trades"]

fig = plt.figure(figsize=(15, 9.5), dpi=DPI)
fig.patch.set_facecolor("#0a0a0c")
gs = fig.add_gridspec(4, 1, hspace=0.62, left=0.07, right=0.985,
                      top=0.895, bottom=0.06)

for i, dia in enumerate(DIAS):
    ax = fig.add_subplot(gs[i])
    ax.set_facecolor("#0a0a0c")
    cob = cobertura[dia]

    # pregao 09:50 -> 18:30
    ini, fim = 9 * 60 + 50, 18 * 60 + 30
    xs = np.arange(ini, fim)
    ys = np.array([1.0 if cob.get(m, 0) > 0 else 0.0 for m in xs])

    # barra cheia = tem dado, vazio = buraco
    ax.bar(xs, ys, width=1.0, color="#1c9e5c", linewidth=0, align="edge")
    ax.bar(xs, 1 - ys, width=1.0, color="#e5484d", alpha=0.45,
           linewidth=0, align="edge", bottom=ys)

    # marca os trades
    tr = [t for t in trades if t["sessao_id"] == dia]
    for t in tr:
        h, m, s = (int(x) for x in t["ts_entrada"][11:19].split(":"))
        tm = h * 60 + m + s / 60
        ganhou = t["pontos_liquidos"] > 0
        ax.plot([tm], [1.22], marker="v", ms=6, zorder=6,
                color="#2ed684" if ganhou else "#ff5a5f",
                markeredgecolor="#0a0a0c", markeredgewidth=0.6)

    # faixa de fechamento do pregao
    ax.axvspan(10 * 60, 17 * 60, color="#ffffff", alpha=0.035, zorder=0)
    ax.axvline(10 * 60, color="#7f7f7f", lw=0.7, ls="--", alpha=0.55)
    ax.axvline(17 * 60, color="#7f7f7f", lw=0.7, ls="--", alpha=0.55)

    # % de cobertura dentro do pregao
    dentro = [m for m in xs if 10 * 60 <= m <= 17 * 60]
    cob_pct = 100 * sum(1 for m in dentro if cob.get(m, 0) > 0) / max(1, len(dentro))

    tot = sum(t["pontos_liquidos"] for t in tr)
    n_fora = sum(1 for t in tr
                 if not (10 * 60 <= int(t["ts_entrada"][11:13]) * 60
                         + int(t["ts_entrada"][14:16]) <= 17 * 60))

    ax.set_xlim(ini, fim)
    ax.set_ylim(0, 1.45)
    ax.set_yticks([])
    ax.set_xticks([x * 60 for x in range(10, 19)])
    ax.set_xticklabels([f"{x:02d}h" for x in range(10, 19)],
                       color="#9a9a9a", fontsize=8 * ESC)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    cor_cob = "#2ed684" if cob_pct > 90 else ("#e8b84b" if cob_pct > 60 else "#e5484d")
    ax.text(0, 1.20,
            f"{dia}   cobertura {cob_pct:.0f}%   ·   {len(tr)} trades   ·   {tot:+.0f} pts"
            + (f"   ·   {n_fora} fora do pregão" if n_fora else ""),
            transform=ax.transAxes, color=cor_cob, fontsize=9 * ESC,
            family="monospace", va="bottom")

fig.text(0.07, 0.975, "COBERTURA DA CAPTURA", color="#e8e8e8",
         fontsize=13 * ESC, family="monospace", weight="bold")
fig.text(0.07, 0.945,
         "verde = gravou  ·  vermelho = buraco  ·  ▼ = trade  ·  "
         "se o dado falta, o número da estratégia não vale",
         color="#9a9a9a", fontsize=8.5 * ESC, family="monospace")

saida = sys.argv[2] if len(sys.argv) > 2 else "/tmp/cobertura.png"
fig.savefig(saida, facecolor="#0a0a0c", bbox_inches="tight")
plt.close(fig)
print(f"escrito {saida}")
for dia in DIAS:
    cob = cobertura[dia]
    dentro = range(10 * 60, 17 * 60)
    pct = 100 * sum(1 for m in dentro if cob.get(m, 0) > 0) / len(list(dentro))
    print(f"  {dia}: {pct:.0f}% do pregão coberto")
