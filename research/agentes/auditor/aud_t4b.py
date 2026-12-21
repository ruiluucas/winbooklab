
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research")
from harness import avaliar as H
z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0 = P["alvo"], P["dia"], P["t0"]
for nome, s in (("A-005 I", P["I"]), ("A-013 micro h5", None)):
    if s is None: continue
    dias = sorted(set(d.tolist()))
    ics = []
    for out in dias:
        m = d != out
        r = H.avalia_nucleo(s[m], a[m], 15, 2.5, dias=d[m], t0=t0[m])
        ics.append((r["ic_spearman"], r["ic_t"], r["p1"], r["p2"], r["liq_passivo_mean"]))
    print(nome, "remove-dia:", [(round(x[0],4), round(x[1],2), x[2], x[3], round(x[4],3)) for x in ics])

# A-009: beta vs |alvo| (magnitude, nao direcao): IC positivo e' so' vol clustering, sem P2.
beta = P["beta"]; ab = np.abs(a)
ok = np.isfinite(beta) & np.isfinite(ab)
r = H.avalia_nucleo(beta[ok], ab[ok], 15, 2.5, dias=d[ok], t0=t0[ok])
print("A-009 (beta vs |alvo|): IC", round(r["ic_spearman"],4), "t", round(r["ic_t"],2),
      "p1", r["p1"], "p2", r["p2"], "liq", round(r["liq_passivo_mean"],3))
# se virar alvo com sinal (direcao) o IC cai?
r2 = H.avalia_nucleo(beta[ok], a[ok], 15, 2.5, dias=d[ok], t0=t0[ok])
print("A-009 (beta vs alvo direcional): IC", round(r2["ic_spearman"],4), "p1", r2["p1"], "p2", r2["p2"])
