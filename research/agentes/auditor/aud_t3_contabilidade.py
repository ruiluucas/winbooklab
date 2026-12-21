import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
from harness import avaliar as H

# Sinal A-007 com escala normalizada (sign, e micro/|micro| = sign) e uma
# quantidade de variacao de escala: micro normalizado por spread/2 -> I.
z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0 = P["alvo"], P["dia"], P["t0"]
micro = P["micro"]; I = P["I"]

# TESTE 3-contabilidade: dupla contagem e sinal invertido. Por lado:
# r = s*a; se s<0 (preve baixa), r>0 quando a<0 -> correto.
neg = micro < 0
print("lado curto: media r_curto", round((micro*a)[neg].mean(),4),
      " vs -s*a", round((-micro*a)[neg].mean(),4))
print("lado longo: media r_longo", round((micro*a)[~neg].mean(),4))
print("invertido (sinal errado) r:", round(((-micro)*a).mean(),4))
for c in (2.5, 7.5):
    r = H.avalia_nucleo(micro, a, 15, c, dias=d, t0=t0)
    print(f"custo {c}: bruto {r['bruto_mean']:.4f} liq {r['liq_passivo_mean']:.4f} "
          f"bruto-liq {r['bruto_mean']-r['liq_passivo_mean']:.4f} (esperado {c})")
# sobreposicao h=15 na grade 1s: 15 eventos compartilham o mesmo retorno
# -> inflacao do t; estimar seu impacto contando trades nao sobrepostos
# (escala ja mostra queda para t~1.17 quando 1 vaga)
# escala: micro (pts, ate 2.5) vs I (0-1) vs sign
for nome, sv in (("micro", micro), ("I", I), ("sign(micro)", np.sign(micro)),
                 ("micro/2.5", micro/2.5)):
    r = H.avalia_nucleo(sv, a, 15, 2.5, dias=d, t0=t0)
    e = r["extremo"]
    print(f"{nome:12s} IC {r['ic_spearman']:.4f} t {r['ic_t']:.2f} bruto {r['bruto_mean']:.3f} "
          f"liq {r['liq_passivo_mean']:.3f} p2 {r['p2']} ext_liq_longo {e.get('liq_2_5_longo',float('nan')):.3f} "
          f"ext_liq_curto {e.get('liq_2_5_curto',float('nan')):.3f}")
