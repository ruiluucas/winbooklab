
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research")
from harness import avaliar as H
z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0, micro = P["alvo"], P["dia"], P["t0"], P["micro"]
for c in (2.5, 7.5):
    r = H.avalia_nucleo(micro, a, 15, c, dias=d, t0=t0)
    print(c, "bruto", round(r["bruto_mean"],4), "liq", round(r["liq_passivo_mean"],4),
          "liq_ativo", round(r["liq_ativo_mean"],4))
