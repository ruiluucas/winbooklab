"""Grafico da Etapa 5: reconciliacao e teste de bounce.

FONTE: recomputado de wbl-db (tick, WINZ26)
"""
import os
from collections import defaultdict

import numpy as np
import psycopg  # psycopg3 (02/12/2026), era psycopg2
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DSN = os.environ["WBL_RESEARCH_DSN"]
TZ = "America/Sao_Paulo"; SYM = "WINZ26"
DIAS = ("2026-11-16", "2026-11-17", "2026-11-18")
PREGAO = (10, 17)
BAD_INI = "2026-11-18 14:45:00-03"; BAD_FIM = "2026-11-18 14:46:15-03"
OUT = "/home/rui/Projetos/winbooklab/app/etapa5_sintese.png"

cn = psycopg.connect(DSN, connect_timeout=5)
cur = cn.cursor()
cur.execute(f"""
  select (ts at time zone '{TZ}')::date d, ts, last, bid, ask, volume, lado_inferido
  from tick where symbol=%s and volume>0 and last>0 and (last::bigint %% 5)=0
    and not (ts between %s and %s)
    and (ts at time zone '{TZ}')::date = any(%s::date[])
  order by ts""", (SYM, BAD_INI, BAD_FIM, list(DIAS)))
por_dia = defaultdict(list)
for d, ts, last, bid, ask, vol, lado in cur.fetchall():
    last, bid, ask, vol = float(last), float(bid), float(ask), float(vol)
    if ask <= bid:
        continue
    por_dia[str(d)].append({"ts": ts, "last": last, "bid": bid, "ask": ask,
                            "mid": (bid + ask) / 2.0, "vol": vol, "lado": int(lado),
                            "hora": ts.hour})
cn.close()

H = 20; CD = 60


def serie(campo, filtrar=True):
    out = []
    for d in DIAS:
        s = [t for t in por_dia[d] if (not filtrar or PREGAO[0] <= t["hora"] < PREGAO[1])]
        sel, ult = [], -10**9
        for i in range(len(s)):
            if i + 300 >= len(s) or i - ult < CD:
                continue
            ult = i
            sel.append(i)
        for i in sel:
            t = s[i]
            sg = 1 if t["lado"] > 0 else -1 if t["lado"] < 0 else 0
            r = s[i + H][campo] - s[i][campo]
            out.append((sg, r, t["ask"] - t["bid"], d))
    return out


fig, axes = plt.subplots(1, 3, figsize=(15.5, 5))

# ── painel 1: rho por preco de referencia
ax = axes[0]
var = []
for campo, nome in (("last", "last → last\n(Etapa 4)"), ("mid", "mid → mid\n(bounce removido)")):
    a = np.array([x[0] for x in serie(campo) if x[0] != 0], dtype=float)
    # recomputa alinhado
    obs = [x for x in serie(campo) if x[0] != 0]
    s = np.array([x[0] for x in obs], dtype=float)
    r = np.array([x[1] for x in obs], dtype=float)
    rho = stats.spearmanr(s, r)[0]
    var.append((nome, rho))

for i, (nome, rho) in enumerate(var):
    c = "#c62828" if rho < 0 else "#2e7d32"
    ax.bar(i, rho, color=c, alpha=0.85, width=0.55)
    ax.text(i, rho + (0.008 if rho >= 0 else -0.008), f"{rho:+.4f}",
            ha="center", va="bottom" if rho >= 0 else "top", fontsize=10, weight="bold")
ax.axhline(0, color="black", lw=1.2)
ax.set_xticks(range(len(var)))
ax.set_xticklabels([v[0] for v in var], fontsize=9)
ax.set_ylabel("correlação delta × retorno (h=20)")
ax.set_title("O sinal inverte quando o bounce é removido\nmesmo conjunto de eventos, só muda o preço", fontsize=10)
ax.grid(axis="y", alpha=0.3)
ax.text(0.5, 0.04, "reversão →\n← continuação", transform=ax.transAxes,
        ha="center", fontsize=8, style="italic", color="#666")

# ── painel 2: last - mid por lado
ax2 = axes[1]
data = [[], []]
for d in DIAS:
    for t in por_dia[d]:
        if not (PREGAO[0] <= t["hora"] < PREGAO[1]):
            continue
        if t["lado"] > 0:
            data[0].append(t["last"] - t["mid"])
        elif t["lado"] < 0:
            data[1].append(t["last"] - t["mid"])
bp = ax2.boxplot(data, tick_labels=["compra\n(last no ask)", "venda\n(last no bid)"],
                 patch_artist=True, widths=0.5, showfliers=False)
for patch, c in zip(bp["boxes"], ["#2e7d32", "#c62828"]):
    patch.set_facecolor(c); patch.set_alpha(0.7)
ax2.axhline(0, color="black", lw=1.2, ls="--")
ax2.set_ylabel("last − mid (pontos)")
ax2.set_title("O last carrega o lado da agressão\ncompra fica +3,1 acima do centro · venda −3,2 abaixo",
              fontsize=10)
ax2.grid(axis="y", alpha=0.3)

# ── painel 3: retorno na direcao do sinal, por dia
ax3 = axes[2]
obs = [x for x in serie("mid") if x[0] != 0]
vals = []
for d in DIAS:
    sub = [x for x in obs if x[3] == d]
    s = np.array([x[0] for x in sub], dtype=float)
    r = np.array([x[1] for x in sub], dtype=float)
    vals.append((d[5:], (s * r).mean(), len(sub)))
cores = ["#c62828" if v[1] < 0 else "#2e7d32" for v in vals]
ax3.bar(range(len(vals)), [v[1] for v in vals], color=cores, alpha=0.85, width=0.5)
for i, (d, v, n) in enumerate(vals):
    ax3.text(i, v + (-0.08 if v < 0 else 0.08), f"{v:+.2f}", ha="center",
             va="top" if v < 0 else "bottom", fontsize=9, weight="bold")
ax3.axhline(0, color="black", lw=1.2)
ax3.axhline(7.6, color="#1565c0", lw=1.5, ls="--")
ax3.axhline(-7.6, color="#1565c0", lw=1.5, ls="--")
ax3.text(len(vals) - 0.4, 7.6, "custo otimista\n7,6 pts", fontsize=7.5, va="bottom", ha="right", color="#1565c0")
ax3.set_xticks(range(len(vals)))
ax3.set_xticklabels([v[0] for v in vals])
ax3.set_ylabel("retorno médio na direção do sinal (pts, h=20)")
ax3.set_title("Positivo nos 3 dias, mas 16% do custo\n(e some na execução realista)", fontsize=10)
ax3.grid(axis="y", alpha=0.3)

fig.suptitle("WIN — Etapa 5 · o 'sinal de reversão' da Etapa 4 é bid-ask bounce · mid→mid inverte para +0,091",
             fontsize=11, y=1.03)
fig.tight_layout()
fig.savefig(OUT, dpi=140, bbox_inches="tight")
print("ok:", OUT)
print("var:", var)
print("por dia:", vals)
