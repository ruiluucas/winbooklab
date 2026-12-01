"""Grafico unico da auditoria: cobertura por bloco e contaminacao por pregao.

FONTE: wbl-db, book+tick WINZ26 · janela 16-19/11/2026 · gerado 20/11/2026
"""
import os
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import psycopg  # psycopg3 (02/12/2026), era psycopg2

TZ = "America/Sao_Paulo"
DSN = os.environ["WBL_RESEARCH_DSN"]
OUT = "/home/rui/Projetos/winbooklab/app/auditoria_cobertura.png"

cn = psycopg.connect(DSN)
cur = cn.cursor()

cur.execute(f"""select (ts at time zone '{TZ}')::date d, ts from book
  where symbol='WINZ26' order by ts""")
book = defaultdict(list)
for d, ts in cur.fetchall():
    book[d].append(ts)

cur.execute(f"""select (ts at time zone '{TZ}')::date d,
  count(*) filter (where extract(hour from (ts at time zone '{TZ}')) between 10 and 16),
  count(*) filter (where extract(hour from (ts at time zone '{TZ}')) not between 10 and 16)
  from tick where symbol='WINZ26' group by 1 order by 1""")
tick = {str(d): (i, o) for d, i, o in cur.fetchall() if str(d) < "2026-11-20"}

dias = sorted(str(d) for d in book)
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5), gridspec_kw={"width_ratios": [1.6, 1]})

# --- painel 1: blocos de captura de book no tempo
for i, d in enumerate(dias):
    ts = book[__import__("datetime").date.fromisoformat(d)]
    blocos, ini, ant = [], ts[0], ts[0]
    for t in ts[1:]:
        if (t - ant).total_seconds() > 60:
            blocos.append((ini, ant)); ini = t
        ant = t
    blocos.append((ini, ant))
    for a, b in blocos:
        x0 = a.hour + a.minute / 60
        x1 = b.hour + b.minute / 60
        if x1 < x0: x1 = 24
        dur = (b - a).total_seconds() / 60
        ax1.barh(i, x1 - x0, left=x0, height=0.55,
                 color="#2e7d32" if dur >= 10 else "#c62828", alpha=0.85,
                 edgecolor="white", linewidth=0.6)
ax1.axvspan(10, 17, color="#1565c0", alpha=0.08, zorder=0)
ax1.axvline(10, color="#1565c0", lw=0.8, ls="--")
ax1.axvline(17, color="#1565c0", lw=0.8, ls="--")
ax1.set_yticks(range(len(dias)))
ax1.set_yticklabels([d[5:] for d in dias])
ax1.set_xlim(8.5, 20)
ax1.set_xticks(range(9, 21, 2))
ax1.set_xlabel("hora local (BRT)")
ax1.set_title("Blocos contínuos de captura do book\nverde ≥10 min (válido) · vermelho <10 min (descartado)", fontsize=10)
ax1.grid(axis="x", alpha=0.3)
ax1.invert_yaxis()

# --- painel 2: % de ticks fora do pregao
xs = [tick.get(d, (0, 0))[1] / max(1, sum(tick.get(d, (0, 0)))) * 100 for d in dias]
cores = ["#c62828" if x > 20 else "#2e7d32" for x in xs]
ax2.barh(range(len(dias)), xs, height=0.55, color=cores, alpha=0.85)
for i, x in enumerate(xs):
    ax2.text(x + 1, i, f"{x:.0f}%", va="center", fontsize=9)
ax2.set_yticks(range(len(dias)))
ax2.set_yticklabels([d[5:] for d in dias])
ax2.set_xlim(0, 100)
ax2.set_xlabel("% dos ticks fora de 10h–17h")
ax2.set_title("Contaminação da amostra\nM1/M2/M3 não filtram pregão", fontsize=10)
ax2.grid(axis="x", alpha=0.3)
ax2.invert_yaxis()

fig.suptitle("WIN Book Lab — auditoria de dados, 16–19/11/2026 (fontes: book 3,37 M linhas · tick 513 mil)",
             fontsize=11, y=1.02)
fig.tight_layout()
fig.savefig(OUT, dpi=140, bbox_inches="tight")
print("ok:", OUT)
