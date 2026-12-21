
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
from harness import avaliar as H

z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0 = P["alvo"], P["dia"], P["t0"]; micro = P["micro"]; I = P["I"]

# C-004-ish: sinal binario +-1. P2 do harness usa max(liq_longo, liq_curto) no
# quantil extremo. Lado previsto deve ser liq = sign(s)*alvo - c, nao
# s*alvo - c (que e' |s|*alvo com sinal).
# Para sinal binario, quantil extremo = TODOS (|s|=1), e o P2 olha lado.
for nome, s in (("sign(micro)", np.sign(micro)),):
    r = H.avalia_nucleo(s, a, 15, 2.5, dias=d, t0=t0)
    e = r["extremo"]
    print(nome, "ic", round(r["ic_spearman"],4), "bruto", round(r["bruto_mean"],3),
          "liq", round(r["liq_passivo_mean"],3), "p2", r["p2"],
          "ext liq_longo", round(e["liq_2_5_longo"],3), "ext liq_curto", round(e["liq_2_5_curto"],3))
    # a leitura ECONOMICA certa = lado previsto binario = sign(s)*alvo - 2.5
    econ = (np.sign(s)*a).mean() - 2.5
    print("  leitura economica sign(s)*a - 2.5 =", round(econ,3),
          " (harness liq = s*a - 2.5 =", round(r['liq_passivo_mean'],3), ")")

# Reproduz o falso positivo de P2: qualquer sinal cujo |s| medio seja grande
# (ex. micro em pts, <=2.5) tem s*a = |s| * sign(s)*a; no extremo |s|~2.1,
# liq_longo = 2.1*E[sign*a | s>0, |s|>=p80] - 2.5 > 2.5 facil.
# Demonstrar: sinal = 10*micro -> P2=True com liq ~ 13*bruto
for k in (0.1, 1.0, 2.5, 10.0):
    s = k*micro
    r = H.avalia_nucleo(s, a, 15, 2.5, dias=d, t0=t0)
    print(f"escala k={k}: liq {r['liq_passivo_mean']:.3f} p2 {r['p2']} ext_longo {r['extremo']['liq_2_5_longo']:.3f} ext_curto {r['extremo']['liq_2_5_curto']:.3f}")
