
import os, sys
import numpy as np
ROOT = "/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0, "research")
from harness import avaliar as H, util

z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0 = P["alvo"], P["dia"], P["t0"]
s = P["micro"]

# --- TESTE 4: instabilidade - remove cada dia ---
print("=== T4 instabilidade (remove cada dia) ===")
dias = sorted(set(d.tolist()))
for out in dias:
    m = d != out
    r = H.avalia_nucleo(s[m], a[m], 15, 2.5, dias=d[m], t0=t0[m])
    print(f"  remove {out}: IC {r['ic_spearman']:.4f} t {r['ic_t']:.2f} dias {r['dias_positivos']} "
          f"liq {r['liq_passivo_mean']:.3f} p1 {r['p1']} p2 {r['p2']}")

# --- TESTE 5: placebo embaralhado por dia (200 sementes) ---
print("=== T5 placebo (embaralha sinal dentro do dia) ===")
rng = np.random.default_rng(12345)
ic_n, liq_n = [], []
for seed in range(200):
    sp = np.empty_like(s)
    for k in dias:
        mk = d == k
        v = s[mk].copy(); rng.shuffle(v); sp[mk] = v
    r = H.avalia_nucleo(sp, a, 15, 2.5, dias=d, t0=t0)
    ic_n.append(r["ic_spearman"]); liq_n.append(r["liq_passivo_mean"])
ic_n = np.array(ic_n); liq_n = np.array(liq_n)
obs = H.avalia_nucleo(s, a, 15, 2.5, dias=d, t0=t0)
print(f"  obs IC {obs['ic_spearman']:.4f} liq {obs['liq_passivo_mean']:.3f}")
print(f"  placebo IC mean {ic_n.mean():.4f} sd {ic_n.std():.4f} p(|IC|>=obs) {(np.abs(ic_n)>=abs(obs['ic_spearman'])).mean():.4f}")
print(f"  placebo liq mean {liq_n.mean():.3f} sd {liq_n.std():.3f} max {liq_n.max():.3f} p(liq>=obs) {(liq_n>=obs['liq_passivo_mean']).mean():.4f}")

# placebo da BINARIA (o que devia importar para P2 economico)
print("=== T5b placebo com sinal binario sign(s) ===")
sb = np.sign(s); rng = np.random.default_rng(999)
ic_b, liq_b = [], []
for seed in range(200):
    sp = np.empty_like(sb)
    for k in dias:
        mk = d == k
        v = sb[mk].copy(); rng.shuffle(v); sp[mk] = v
    r = H.avalia_nucleo(sp, a, 15, 2.5, dias=d, t0=t0)
    ic_b.append(r["ic_spearman"]); liq_b.append(r["liq_passivo_mean"])
ic_b = np.array(ic_b); liq_b = np.array(liq_b)
ob = H.avalia_nucleo(sb, a, 15, 2.5, dias=d, t0=t0)
print(f"  obs bin IC {ob['ic_spearman']:.4f} liq {ob['liq_passivo_mean']:.3f} p2 {ob['p2']}")
print(f"  placebo bin IC mean {ic_b.mean():.4f} p(|IC|>=obs) {(np.abs(ic_b)>=abs(ob['ic_spearman'])).mean():.4f}")
print(f"  placebo bin liq max {liq_b.max():.3f} p(liq>=obs) {(liq_b>=ob['liq_passivo_mean']).mean():.4f}")
