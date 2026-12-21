import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
from harness import avaliar as H, util

# --- TESTE 2: causalidade estrita: recomputa em pontos aleatorios com o book
# truncado em t (so snapshots <= k). Compara com o vetor completo.
rng = np.random.default_rng(0)
d = C.carrega("2026-12-10")
h = 15
idx = SA.grade(d.bts); av = SA.alvo(d, idx, h)
okm = np.isfinite(av) & SA.mascara_sem_gap(d, idx, h)
idxf = idx[okm]
sel = rng.choice(len(idxf), 300, replace=False)

mf = SA.microprice_mid(d); If = SA.deseq_top(d); bf = SA.beta_cks_60(d)
dm = np.zeros(d.n); dm[1:] = np.diff(d.mid)
of = SA.ofi_series(d, 5)

bad_m = bad_i = bad_b = 0.0; nb = 0
for j in sel:
    k = int(idxf[j])
    qb, qa = d.qb[k,0], d.qa[k,0]
    mi = (qa*d.pb[k,0] + qb*d.pa[k,0])/max(qb+qa,1.0) - d.mid[k]
    ii = (qb-qa)/max(qb+qa,1.0)
    bad_m = max(bad_m, abs(mi-mf[k])); bad_i = max(bad_i, abs(ii-If[k]))
    i0 = int(np.searchsorted(d.bts, d.bts[k]-60.0, side="right"))
    if k - i0 >= 2:
        x = dm[i0:k+1]; y = of[i0:k+1]
        vx = np.var(x)
        if vx > 0 and np.isfinite(bf[k]):
            nb += 1
            bad_b = max(bad_b, abs(np.mean((x-x.mean())*(y-y.mean()))/vx - bf[k]))
print(f"T2 causal: micro maxdiff {bad_m:.2e} I maxdiff {bad_i:.2e} beta maxdiff {bad_b:.2e} (nbeta={nb}, de {len(sel)})")

# alvo usa so t+h
k = int(idxf[10]); jj = int(np.searchsorted(d.bts, d.bts[k]+h))
print("T2 alvo: |mid[t+h]-mid[t] - alvo| =", abs((d.mid[jj]-d.mid[k]) - av[10]))
# purga/embargo 300s na mascara de treino limpa
print("T2 purge:", util.mascara_treino_limpa(np.array([0.,1000.,5000.]),
      np.array(["d","d","d"]), "d", 0.0, 2000.0))
# LODO: um fold por dia; treino = outros dias; teste = dia; treino nao ve teste
tt = d.bts[idxf]; dd = np.full(len(idxf), d.dia)
fold = H._lodo_blocos(dd, tt, np.ones(len(dd), bool))
print("T2 lodo folds:", len(fold), "te", [len(f[1]) for f in fold], "tr", [len(f[2]) for f in fold])
# sobreposicao rotulo: eventos t e t+1 tem alvo [t,t+h] e [t+1,t+1+h] -> overlap
# mas o sinal micro depende so do snapshot de t (nao do alvo), entao nao ha
# vazamento de rotulo; a sobreposicao e' tratada por cluster de dia (G=5)
# normalizacao/limiares refit: A nao tem threshold ajustado no treino; a
# mediana de quantil e' so descritiva (P2 usa quantil dentro do teste). Verifica:
r = H.avalia_nucleo(mf[idxf], av[okm], 15, 2.5, dias=dd, t0=tt)
print("T2 dia10 so: IC", round(r["ic_spearman"],4), "liq2.5", round(r["liq_passivo_mean"],3),
      "p1", r["p1"], "p2", r["p2"])
