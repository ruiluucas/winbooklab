
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
from harness import avaliar as H

# TESTE 6 variante "fila": bloqueia trade que JA esta aberto (mesmo trade
# continua aberto ate t+h). Um trade bloqueado libera vaga? Nao: a vaga
# e' liberada no fim do trade aberto (t+h). Media/IC sobre trades aceitos.
# Repetir para A-005 (I) e A-013 (micro h=5) e B-001 (B1) se barato.
def escada(s, a, dd, tt, h):
    keep = np.zeros(len(s), bool)
    for dia in set(dd.tolist()):
        m = np.where(dd == dia)[0]; t = tt[m]; fim = -np.inf
        for j, i in enumerate(m):
            if t[j] >= fim - 1e-9:
                keep[i] = True; fim = t[j] + h
    return keep

z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0 = P["alvo"], P["dia"], P["t0"]
for nome, s in (("micro h15 (A-007)", P["micro"]), ("I h15 (A-005)", P["I"])):
    k = escada(s, a, d, t0, 15)
    r = H.avalia_nucleo(s[k], a[k], 15, 2.5, dias=d[k], t0=t0[k])
    print(f"{nome}: n {int(k.sum())} ({100*k.mean():.1f}%) IC {r['ic_spearman']:.4f} "
          f"t {r['ic_t']:.2f} bruto {r['bruto_mean']:.4f} liq {r['liq_passivo_mean']:.4f} "
          f"p1 {r['p1']} p2 {r['p2']} dias {r['dias_positivos']}")
# variante: vaga unica mas o sinal e' "aguardar" -> trade entra no instante
# em que a vaga abriu, sem espera (mesmo resultado).
# variante: restringir a 1 trade por 60 s (mais conservador)
for jan in (5, 15, 30, 60):
    s = P["micro"]; k = escada(s, a, d, t0, jan)
    r = H.avalia_nucleo(s[k], a[k], 15, 2.5, dias=d[k], t0=t0[k])
    print(f"  janela {jan}s: n {int(k.sum())} IC {r['ic_spearman']:.4f} t {r['ic_t']:.2f} liq {r['liq_passivo_mean']:.3f} p1 {r['p1']} p2 {r['p2']}")
