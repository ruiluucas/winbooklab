"""Grafico do Volume at Price — 3 dias elegiveis.

FONTE: /tmp/volume_profile.json (gerado por etapa2_volume_profile.py)
USO:   ~/Projetos/quant-lab/.venv/bin/python research/grafico_volume_profile.py
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("/tmp/volume_profile.json"))
dias = [d for d in ("2026-11-16", "2026-11-17", "2026-11-18") if "zonas" in D.get(d, {})]
OUT = "/home/rui/Projetos/winbooklab/app/volume_profile.png"

fig, axes = plt.subplots(1, len(dias), figsize=(5 * len(dias), 7), sharey=False)
if len(dias) == 1:
    axes = [axes]

for ax, dia in zip(axes, dias):
    d = D[dia]
    z = d["zonas"]
    vol = {float(k): v for k, v in d["vol_por_preco"].items()}
    dl = {float(k): v for k, v in d["delta_por_preco"].items()}
    precos = sorted(vol)
    vols = [vol[p] for p in precos]

    # barra de volume em cinza, delta como cor
    cores = ["#2e7d32" if dl.get(p, 0) > 0 else "#c62828" if dl.get(p, 0) < 0 else "#888"
             for p in precos]
    ax.barh(precos, vols, height=4.2, color=cores, alpha=0.75, linewidth=0)

    # zonas
    ax.axhline(z["poc"], color="#1565c0", lw=1.6, label=f"POC {z['poc']:.0f}")
    ax.axhline(z["vah"], color="#6a1b9a", lw=1.1, ls="--", label=f"VAH {z['vah']:.0f}")
    ax.axhline(z["val"], color="#6a1b9a", lw=1.1, ls="--", label=f"VAL {z['val']:.0f}")

    for h in z["hvn"]:
        ax.axhline(h, color="#f9a825", lw=0.7, alpha=0.5)
    for l in z["lvn"]:
        ax.axhline(l, color="#90a4ae", lw=0.7, alpha=0.35, ls=":")

    ax.set_title(f"{dia[8:]}/{dia[5:7]}\n{z['n_precos']} preços · {d['volume']/1000:.0f}k contratos",
                 fontsize=10)
    ax.set_xlabel("volume (contratos)", fontsize=9)
    ax.tick_params(labelsize=7)
    ax.grid(axis="x", alpha=0.25)
    ax.legend(fontsize=7, loc="lower right")
    # so mostrar cada 5o tick no eixo y
    ax.set_yticks(precos[::40])
    ax.set_yticklabels([f"{p:.0f}" for p in precos[::40]])

axes[0].set_ylabel("preço (pontos)", fontsize=9)
fig.suptitle("WIN — Volume at Price por sessão · verde=delta comprador, vermelho=delta vendedor\n"
             "HVN (amarelo) · LVN (cinza pontilhado) · Value Area 70% (roxo) · POC (azul)",
             fontsize=10, y=1.02)
fig.tight_layout()
fig.savefig(OUT, dpi=130, bbox_inches="tight")
print("ok:", OUT)
