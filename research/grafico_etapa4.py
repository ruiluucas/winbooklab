"""Grafico da Etapa 4: correlacao por feature/dia e R2 incremental.

FONTE: /tmp/etapa4_resultados.json + /tmp/etapa4_features.parquet
"""
import json
import warnings

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore")
OUT = "/home/rui/Projetos/winbooklab/app/etapa4_sintese.png"

D = pd.read_parquet("/tmp/etapa4_features.parquet")
D["dia"] = D["dia"].astype(str)
# features derivadas (mesma definicao do etapa4_3_incremental.py)
D["delta_sinal"] = np.sign(D["delta_est"]).fillna(0)
D["em_ref"] = ((D["dist_poc"] <= 5) | (D["dist_hvn"] <= 10)).astype(float)
D["em_lvn"] = (D["dist_lvn"] <= 10).astype(float)
D.loc[D["dist_poc"].isna(), "em_ref"] = np.nan
D.loc[D["dist_lvn"].isna(), "em_lvn"] = np.nan
D = D.sort_values("ts").reset_index(drop=True)
D["_g"] = np.arange(len(D)) // 60
D = D.groupby("_g").nth(0).reset_index(drop=True)

R = json.load(open("/tmp/etapa4_resultados.json"))

fig, axes = plt.subplots(1, 3, figsize=(16, 5.2),
                         gridspec_kw={"width_ratios": [1.25, 1.1, 1.1]})

# ── painel 1: correlacao por dia, h=20
ax = axes[0]
feats = ["delta_sinal", "qos", "ofi_aprox", "em_ref", "em_lvn", "repo_bid", "repo_ask"]
dias = sorted(D["dia"].unique())
cores = {"2026-11-16": "#1565c0", "2026-11-17": "#2e7d32", "2026-11-18": "#c62828"}
larg = 0.26
for j, dia in enumerate(dias):
    sub = D[D["dia"] == dia]
    vals = []
    for f in feats:
        m = sub[f].notna() & sub["ret_20"].notna()
        if m.sum() < 30:
            vals.append(0.0)
            continue
        r, _ = stats.spearmanr(sub[f][m], sub["ret_20"][m])
        vals.append(0.0 if np.isnan(r) else r)
    ax.bar(np.arange(len(feats)) + (j - 1) * larg, vals, width=larg,
           color=cores[dia], label=dia[5:], alpha=0.85, edgecolor="white")

ax.axhline(0, color="black", lw=1)
ax.set_xticks(range(len(feats)))
ax.set_xticklabels([f.replace("_", "\n") for f in feats], fontsize=8)
ax.set_ylabel("correlação de Spearman com retorno em 20 ticks")
ax.set_title("Sinal por feature, dentro de cada sessão\nconsistência entre dias", fontsize=10)
ax.legend(fontsize=8)
ax.grid(axis="y", alpha=0.3)

# ── painel 2: R2 fora da amostra por camada
ax2 = axes[1]
camadas = ["A_delta", "B_vp", "C_delta_vp", "D_delta_book", "E_tudo"]
mapa = {"A_delta": "A\ndelta", "B_vp": "B\nVP", "C_delta_vp": "C\ndelta+VP",
        "D_delta_book": "D\ndelta+book", "E_tudo": "E\ntudo"}
for h, cor in ((20, "#1565c0"), (60, "#f9a825"), (300, "#6a1b9a")):
    vals = [R.get(f"r2_{c}_h{h}", {}).get("r2", 0.0) for c in camadas]
    ax2.plot(range(len(camadas)), vals, "o-", color=cor, label=f"h={h}", lw=1.8, ms=6)
ax2.axhline(0, color="black", lw=1, ls="--")
ax2.set_xticks(range(len(camadas)))
ax2.set_xticklabels([mapa[c] for c in camadas], fontsize=8)
ax2.set_ylabel("R² fora da amostra")
ax2.set_title("Capacidade preditiva por camada\n(validado por dia, OLS linear)", fontsize=10)
ax2.legend(fontsize=8)
ax2.grid(alpha=0.3)
ax2.text(0.02, 0.02, "abaixo de 0 = pior que a média",
         transform=ax2.transAxes, fontsize=7.5, style="italic", color="#666")

# ── painel 3: decil de delta_3s vs retorno h=20
ax3 = axes[2]
d = D.dropna(subset=["delta_3s", "ret_20"])
d = d[d["delta_3s"].abs() > 0]
d["dec"] = pd.qcut(d["delta_3s"], 10, labels=False, duplicates="drop")
med = d.groupby("dec")["ret_20"].mean()
dn = d.groupby("dec")["ret_20"].count()
cores_dec = ["#c62828" if x < 0 else "#2e7d32" for x in med.values]
ax3.bar(med.index, med.values, color=cores_dec, alpha=0.85, edgecolor="white")
for i, (x, y) in enumerate(zip(med.index, med.values)):
    ax3.text(x, y + (0.12 if y >= 0 else -0.12), f"{y:+.2f}", ha="center",
             fontsize=7, va="bottom" if y >= 0 else "top")
ax3.axhline(0, color="black", lw=1)
ax3.set_xlabel("decil de delta executado (3 s) — 0 = mais vendedor")
ax3.set_ylabel("retorno médio em 20 ticks (pts)")
ax3.set_title("Delta estimado ordena o futuro?\n(decil 9 = mais comprador)", fontsize=10)
ax3.grid(axis="y", alpha=0.3)
ax3.text(0.03, 0.05,
         f"spread topo−fundo: {med.iloc[-1]-med.iloc[0]:+.2f} pts",
         transform=ax3.transAxes, fontsize=8.5, weight="bold")

fig.suptitle("WIN — Etapa 4 · 3 sessões · 6.691 observações com cooldown · descritivo, sem edge declarado",
             fontsize=11.5, y=1.02)
fig.tight_layout()
fig.savefig(OUT, dpi=140, bbox_inches="tight")
print("ok:", OUT)
