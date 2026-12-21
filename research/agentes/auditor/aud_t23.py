
import os, sys
import numpy as np
ROOT = "/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0, "research"); sys.path.insert(0, "research/agentes/A")
import cache_loader as C, sinais_a as SA
from harness import avaliar as H, util

# --- TESTE 2: causalidade estrita (recomputa com a serie truncada em t) ---
def build(dia, h, ntrunc=None):
    d = C.carrega(dia)
    fig = {"I": lambda dd, ii: SA.deseq_top(dd)[ii],
           "micro": lambda dd, ii: SA.microprice_mid(dd)[ii],
           "beta": lambda dd, ii: SA.beta_cks_60(dd)[ii]}
    return SA.eventos(d, fig, h)

for dia in C.DIAS:
    d = C.carrega(dia)
    ev = build(dia, 15)
    idx = SA.grade(d.bts)
    # recompute signals using only data <= t by truncating the object
    micro_full = SA.microprice_mid(d)
    I_full = SA.deseq_top(d)
    beta_full = SA.beta_cks_60(d)
    ok = np.isfinite(ev["alvo"])
    # reconstruct which indices survived gap mask
    av = SA.alvo(d, idx, 15)
    okm = np.isfinite(av) & SA.mascara_sem_gap(d, idx, 15)
    idxf = idx[okm]
    # check: micro/I depend only on current snapshot (s<=t by construction)
    print(dia, "n", len(idxf), "micro==I-scaled", np.corrcoef(micro_full[idxf], I_full[idxf])[0,1].round(4),
          "max|micro - I*spread/2|", np.nanmax(np.abs(micro_full[idxf] - I_full[idxf]*(d.pa[idxf,0]-d.pb[idxf,0])/2)).round(6))
    # beta causality: recompute beta at idxf with truncation window
    bf = beta_full[idxf]
    # manual: cov(dmid,ofi5)/var(ofi5) on (t-60,t] using only <=t
    dm = np.zeros(d.n); dm[1:] = np.diff(d.mid)
    of = SA.ofi_series(d, 5)
    i1 = np.arange(d.n); i0 = np.searchsorted(d.bts, d.bts-60.0, side="right")
    man = np.full(d.n, np.nan)
    for k in range(d.n):
        lo = i0[k]; hi = k
        if hi - lo < 2: continue
        x = dm[lo:hi+1]; y = of[lo:hi+1]
        vx = np.var(x)
        if vx <= 0: continue
        man[k] = np.mean((x-x.mean())*(y-y.mean()))/vx
    print("   beta manual vs code maxabsdiff", np.nanmax(np.abs(man[idxf]-bf)).round(8), "(nan slots:", int(np.isnan(bf).sum()), ")")

# --- TESTE 3: contabilidade de custo ---
z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0, s = P["alvo"], P["dia"], P["t0"], P["micro"]
for c in (2.5, 7.5):
    r = H.avalia_nucleo(s, a, 15, c, dias=d, t0=t0)
    print("custo", c, "bruto", round(r["bruto_mean"],5), "liq", round(r["liq_passivo_mean"],5),
          "diff", round(r["bruto_mean"]-r["liq_passivo_mean"],6),
          "liq_ativo_ok", round(r["liq_ativo_mean"],5),
          "expl:", round(r["bruto_mean"]-c,5))
# alvo unidade: pts; sinal: pts (micro-mid). r = s*a > 0 quando lado previsto
# custo por evento: 2.5 pts eh o spread+?
