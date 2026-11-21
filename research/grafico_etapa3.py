"""Grafico de sintese da Etapa 3: excesso sobre o controle por mecanismo e dia.

FONTE: /tmp/etapa3_v2.json
"""
import json
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("/tmp/etapa3_v2.json"))
OUT = "/home/rui/Projetos/winbooklab/app/etapa3_sintese.png"
HOR = (20, 60, 300)
MECS = ("absorcao", "exaustao", "rompimento", "rejeicao")
COR = {"2026-11-17": "#1565c0", "2026-11-18": "#c62828"}


def media(vals):
    return sum(vals) / len(vals) if vals else None


fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.5), gridspec_kw={"width_ratios": [1.35, 1]})

# ── painel 1: excesso sobre controle
ax = axes[0]
larg = 0.36
pos = []
for k, mec in enumerate(MECS):
    for j, dia in enumerate(("2026-11-17", "2026-11-18")):
        evs = D["eventos"].get(dia, {}).get(mec, [])
        ctrl = D["controle"].get(dia, [])
        base = k * 1.0
        x = base + (j - 0.5) * larg
        vals = []
        for h in HOR:
            ce = media([e[f"ret_{h}"] for e in evs if e.get(f"ret_{h}") is not None])
            cc = media([c[f"ret_{h}"] for c in ctrl if c.get(f"ret_{h}") is not None])
            vals.append((ce - cc) if (ce is not None and cc is not None) else 0)
        # desenha 3 barras pequenas por dia
        for bi, h in enumerate(HOR):
            xx = x + (bi - 1) * 0.10
            ax.bar(xx, vals[bi], width=0.09, color=COR[dia],
                   alpha=0.4 + 0.3 * bi, edgecolor="white", linewidth=0.4)
            ax.text(xx, vals[bi] + (0.5 if vals[bi] >= 0 else -0.5),
                    f"{vals[bi]:.0f}", ha="center", fontsize=6.5,
                    va="bottom" if vals[bi] >= 0 else "top")
        pos.append((base, mec))

ax.axhline(0, color="black", lw=1.1)
ax.set_xticks([p for p, _ in pos])
ax.set_xticklabels([n for _, n in pos])
ax.set_ylabel("excesso sobre o controle do dia (pts)")
ax.set_title("Evento − controle do MESMO dia\nbarras escuras = h300 · médias = h60 · claras = h20",
             fontsize=10)
ax.grid(axis="y", alpha=0.3)
ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=COR["2026-11-17"], label="17/11"),
                   plt.Rectangle((0, 0), 1, 1, color=COR["2026-11-18"], label="18/11")],
          fontsize=8, loc="lower left")

# ── painel 2: a pergunta central (delta ± dentro/fora de referência)
ax2 = axes[1]
larg2 = 0.34
grupos = [
    ("em ref\ndelta+", lambda c: (c["no_poc"] or c["no_hvn"]) and c["delta"] > 0),
    ("em ref\ndelta−", lambda c: (c["no_poc"] or c["no_hvn"]) and c["delta"] < 0),
    ("fora\ndelta+", lambda c: not (c["no_poc"] or c["no_hvn"]) and c["delta"] > 0),
    ("fora\ndelta−", lambda c: not (c["no_poc"] or c["no_hvn"]) and c["delta"] < 0),
]
for j, dia in enumerate(("2026-11-17", "2026-11-18")):
    ctrl = D["controle"].get(dia, [])
    xs, ys, ns = [], [], []
    for g, (nome, f) in enumerate(grupos):
        sub = [c["ret_60"] for c in ctrl if f(c) and c.get("ret_60") is not None]
        xs.append(g + (j - 0.5) * larg2)
        ys.append(media(sub) or 0)
        ns.append(len(sub))
    ax2.bar(xs, ys, width=larg2 * 0.92, color=COR[dia], alpha=0.8, edgecolor="white")
    for x, y, n in zip(xs, ys, ns):
        ax2.text(x, y + (0.15 if y >= 0 else -0.15), f"{y:+.1f}", ha="center",
                 fontsize=7.5, va="bottom" if y >= 0 else "top")

ax2.axhline(0, color="black", lw=1.1)
ax2.set_xticks(range(len(grupos)))
ax2.set_xticklabels([g[0] for g in grupos], fontsize=8)
ax2.set_ylabel("retorno em 60 ticks (pts)")
ax2.set_title("O contexto de volume acrescenta?\nretorno por sinal de delta, dentro vs fora de POC/HVN",
              fontsize=10)
ax2.grid(axis="y", alpha=0.3)
ax2.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=COR["2026-11-17"], label="17/11"),
                    plt.Rectangle((0, 0), 1, 1, color=COR["2026-11-18"], label="18/11")],
           fontsize=8)

fig.suptitle("WIN — Etapa 3, fase descritiva · 2 dias · nenhum mecanismo aprovado",
             fontsize=11.5, y=1.01)
fig.tight_layout()
fig.savefig(OUT, dpi=140, bbox_inches="tight")
print("ok:", OUT)
