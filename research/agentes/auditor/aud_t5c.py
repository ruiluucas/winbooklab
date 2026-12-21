
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research")
from harness import avaliar as H
z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0, micro = P["alvo"], P["dia"], P["t0"], P["micro"]
s = micro
# TESTE 5b: placebo embaralhado apenas nos DIAS, nao dentro. Tambem placebo
# "sign-only" e placebo por bloco (preserva autocorrelacao da escala).
# O placebo por dia (T5) ja' deu p=0. Aqui: placebo com alvo embaralhado.
rng = np.random.default_rng(7)
ics=[]; liqs=[]
dias = sorted(set(d.tolist()))
for seed in range(200):
    aa = np.empty_like(a)
    for k in dias:
        m = d==k; v = a[m].copy(); rng.shuffle(v); aa[m]=v
    r = H.avalia_nucleo(s, aa, 15, 2.5, dias=d, t0=t0)
    ics.append(r["ic_spearman"]); liqs.append(r["liq_passivo_mean"])
ics=np.array(ics); liqs=np.array(liqs)
obs = H.avalia_nucleo(s, a, 15, 2.5, dias=d, t0=t0)
print("placebo alvo: IC mean", round(ics.mean(),4), "p(|IC|>=obs)", (np.abs(ics)>=abs(obs['ic_spearman'])).mean(),
      " liq max", round(liqs.max(),3), "p(liq>=obs)", (liqs>=obs['liq_passivo_mean']).mean())
# TESTE 5c: placebo que preserva a distr de |s| e troca apenas o SINAL por dia
rng = np.random.default_rng(11)
ics=[]; liqs=[]; p2s=[]
for seed in range(200):
    sp = np.empty_like(s)
    for k in dias:
        m = d==k; v = np.abs(s[m]).copy(); sg = np.sign(s[m]).copy()
        rng.shuffle(sg); sp[m] = v*sg
    r = H.avalia_nucleo(sp, a, 15, 2.5, dias=d, t0=t0)
    ics.append(r["ic_spearman"]); liqs.append(r["liq_passivo_mean"]); p2s.append(r["p2"])
print("placebo sign:|s| preservado: IC mean", round(np.mean(ics),4),
      "p(|IC|>=obs)", (np.abs(ics)>=abs(obs['ic_spearman'])).mean(),
      " liq max", round(np.max(liqs),3), " P2 true frac", np.mean(p2s))
