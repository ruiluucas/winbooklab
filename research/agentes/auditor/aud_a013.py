
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research")
from harness import avaliar as H
z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0, micro = P["alvo"], P["dia"], P["t0"], P["micro"]
# teste 4/5 para A-013 h5: reconstruir micro h5
sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
partes=[]
for dia in C.DIAS:
    d0 = C.carrega(dia)
    fig = {"micro": lambda dd, ii: SA.microprice_mid(dd)[ii]}
    partes.append(SA.eventos(d0, fig, 5))
P5 = {k: np.concatenate([p[k] for p in partes]) for k in ["alvo","t0","dia","micro"]}
s5, a5, d5, t5 = P5["micro"], P5["alvo"], P5["dia"], P5["t0"]
dias = sorted(set(d5.tolist()))
print("A-013 remove-dia:")
for out in dias:
    m = d5 != out
    r = H.avalia_nucleo(s5[m], a5[m], 5, 2.5, dias=d5[m], t0=t5[m])
    print(" ", out, round(r["ic_spearman"],4), round(r["ic_t"],2), r["p1"], r["p2"], round(r["liq_passivo_mean"],3))
# placebo sign-preserve
rng = np.random.default_rng(5); ics=[]; p2s=[]
for seed in range(200):
    sp=np.empty_like(s5)
    for k in dias:
        m=d5==k; v=np.abs(s5[m]).copy(); sg=np.sign(s5[m]).copy(); rng.shuffle(sg); sp[m]=v*sg
    r=H.avalia_nucleo(sp,a5,5,2.5,dias=d5,t0=t5); ics.append(r["ic_spearman"]); p2s.append(r["p2"])
obs=H.avalia_nucleo(s5,a5,5,2.5,dias=d5,t0=t5)
print("A-013 placebo: IC obs", round(obs["ic_spearman"],4), "p", (np.abs(np.array(ics))>=abs(obs["ic_spearman"])).mean(),
      "obsp2", obs["p2"], "placebo p2 frac", np.mean(p2s))
# escada h5
keep=np.zeros(len(s5),bool)
for k in dias:
    m=np.where(d5==k)[0]; t=t5[m]; fim=-np.inf
    for j,i in enumerate(m):
        if t[j]>=fim: keep[i]=True; fim=t[j]+5
r=H.avalia_nucleo(s5[keep],a5[keep],5,2.5,dias=d5[keep],t0=t5[keep])
print("A-013 escada h5:", int(keep.sum()), round(r["ic_spearman"],4), round(r["ic_t"],2), r["p1"], r["p2"], round(r["liq_passivo_mean"],3))
