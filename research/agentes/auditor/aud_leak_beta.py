import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
d = C.carrega("2026-12-10")
dm = np.zeros(d.n); dm[1:] = np.diff(d.mid)
of = SA.ofi_series(d, 5)
k=10000; i0=9426
# A formula usa cum['x'][i1] - cum['x'][lo] com i1=k, lo=i0; e c['x'] = [0]+cumsum(dm),
# entao c['x'][i] = sum_{j<i} dm[j]. sx = sum dm[i0..k-1]. Manual x=dm[i0:k] = mesmo!
# Entao porque 135 vs 0.004? -> calcular passo-a-passo:
c_x = np.concatenate([[0.], np.cumsum(dm)])
c_y = np.concatenate([[0.], np.cumsum(of)])
c_xx = np.concatenate([[0.], np.cumsum(dm*dm)])
c_yy = np.concatenate([[0.], np.cumsum(of*of)])
c_xy = np.concatenate([[0.], np.cumsum(dm*of)])
sx = c_x[k] - c_x[i0]; sy = c_y[k]-c_y[i0]
sxx = c_xx[k]-c_xx[i0]; syy=c_yy[k]-c_yy[i0]; sxy=c_xy[k]-c_xy[i0]
m = max(k-i0, 1)
print("m", m, "sx", sx, "sy", sy, "sxx", sxx, "syy", syy, "sxy", sxy)
cov = sxy/m - (sx/m)*(sy/m); var = syy/m - (sy/m)**2
print("cov", cov, "var", var, "ratio", cov/var)
x = dm[i0:k]; y = of[i0:k]
print("numpy mean cov", np.mean((x-x.mean())*(y-y.mean())), "var", np.var(x))
print("sum xy", (x*y).sum(), "sxy", sxy, "diff", sxy-(x*y).sum())
# ah: cum[i] com prepend 0 -> c_x[k] = sum_{j<k} dm[j]. Sim.
# e c_x[i0] = sum_{j<i0}. sx ok.
# Mas olha: of tem of[0]=0 e demais; dm[t] = mid[t]-mid[t-1].
# Checa se x*y soma bate: (x*y).sum() vs sxy:
print("(x*y).sum", (x*y).sum(), "sxy=sum dm*of [i0..k-1]", sxy)
# E o var: (x*x).sum - sx^2/m /m
print("sxx", sxx, (x*x).sum())
# Diferenca? nao. Entao 135 vs 0.004: bf computado com bts diferentes? bf usa
# d.bts do mesmo objeto. Conferir bf[k] mesmo:
print("bf[k]", SA.beta_cks_60(d)[k])
