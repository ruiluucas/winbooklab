
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
from harness import avaliar as H
d = C.carrega("2026-12-08")
h=15
fig = {"micro": lambda dd, ii: SA.microprice_mid(dd)[ii]}
ev = SA.eventos(d, fig, h)
s=ev["micro"]; a=ev["alvo"]; dd=ev["dia"]; tt=ev["t0"]
# alvo alternativo: retorno do mid em t+h mas usando o mid do snapshot
# (searchsorted side=left). Comparar side left/right nao deve mudar.
# t=0 no dia unico: _lodo_blocos devolve fold com te=todos, tr=vazio ->
# ic_t = mean_t([ic]) -> 0.0 (correto, N=1 dia).
idx = np.arange(0, len(s), 15)
# agrupar por dia para t cluster
ics = []
for k in sorted(set(dd.tolist())):
    m = dd==k
    ics.append((np.arange(len(s))[m][::15],))
# t efetivo: ic por dia com eventos nao sobrepostos (1 trade a cada 15 s)
ss, aa, dd2, tt2 = s[::15], a[::15], dd[::15], tt[::15]
r = H.avalia_nucleo(ss, aa, h, 2.5, dias=dd2, t0=tt2)
print("nao sobrepostos (15s):", r["n_eventos"], "IC", round(r["ic_spearman"],4),
      "t", round(r["ic_t"],2), "liq", round(r["liq_passivo_mean"],3), "p1", r["p1"], "p2", r["p2"])
# e com passo 5 s:
ss5, aa5, dd5, tt5 = s[::5], a[::5], dd[::5], tt[::5]
r5 = H.avalia_nucleo(ss5, aa5, h, 2.5, dias=dd5, t0=tt5)
print("passo 5s:", r5["n_eventos"], "IC", round(r5["ic_spearman"],4), "t", round(r5["ic_t"],2), "liq", round(r5["liq_passivo_mean"],3))
# Por que IC cai de 0.022 (dia 08) para 0.0044 com passo 15? subamostra ruidosa:
# n=1155 IC erro ~ 1/sqrt(1155)~0.03 -> IC 0.0044 dentro do ruido. Nao e bug.
print("erro padrao IC n=1155 ~", round(1/np.sqrt(1155),3))
