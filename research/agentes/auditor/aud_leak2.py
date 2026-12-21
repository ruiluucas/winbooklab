
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
from harness import avaliar as H

d = C.carrega("2026-12-08")
h=15
fig = {"micro": lambda dd, ii: SA.microprice_mid(dd)[ii]}
ev = SA.eventos(d, fig, h)
s = ev["micro"]; a = ev["alvo"]; dd = ev["dia"]; tt = ev["t0"]
# TESTE 2b: vazamento de rotulo: sinal_t correlacionado com alvo passado
# (alvo_{t-1} = mid[t-1+h]-mid[t-1] na grade) -> comparar spearman(s[t], a[t-1])
# e alvo "futuro" future leak: spearman(s[t], a[t+1])
def spear(x,y): 
    from harness import util
    return util.spearman(x,y)
print("IC(s_t, alvo_t) =", round(spear(s, a),4))
print("IC(s_t, alvo_{t+1}) =", round(spear(s[:-1], a[1:]),4), " (leak se ~ igual ao IC)")
print("IC(s_t, alvo_{t-1}) =", round(spear(s[1:], a[:-1]),4))
# tempo: alvo = mid[t+h]-mid[t] (h=15 s). s = microprice-mid (snapshot).
# testar se s computado no snapshot k (indice do snapshot) usa mid[k] que e'
# contemporaneo; a entrada no mid[t] e' executavel; a execucao paga spread.
# medir: microprice = (qa*pb+qb*pa)/(qb+qa) - mid; se micro>0, compra?
# sinal de micro +: preve ALTA do mid. o microprice ja eh melhor estimativa
# do preco justo; a correlacao com o proximo mid e' estrutural (bid-ask bounce)
# -> ver o decaimento com h:
for hh in (5,15,30,60):
    ev2 = SA.eventos(d, fig, hh)
    r = H.avalia_nucleo(ev2["micro"], ev2["alvo"], hh, 2.5, dias=ev2["dia"], t0=ev2["t0"])
    e = r["extremo"]
    print(f"h={hh}: IC {r['ic_spearman']:.4f} t {r['ic_t']:.2f} bruto {r['bruto_mean']:.3f} "
          f"liq {r['liq_passivo_mean']:.3f} p1 {r['p1']} p2 {r['p2']} ext_l {e.get('liq_2_5_longo',float('nan')):.3f} "
          f"ext_c {e.get('liq_2_5_curto',float('nan')):.3f}")
# t por cluster: 5 ICs diarias; t grande porque IC estavel; mas a sobreposicao
# dos eventos (1 a cada 1s, h=15) infla o t de forma nao capturada. Testar
# eventos nao sobrepostos (espacados 15 s) -> t 'efetivo'
idx = np.arange(0, len(s), 15)
r = H.avalia_nucleo(s[idx], a[idx], h, 2.5, dias=dd[idx], t0=tt[idx])
print("nao sobrepostos (passo 15s):", r["n_eventos"], "IC", round(r["ic_spearman"],4),
      "t", round(r["ic_t"],2), "liq", round(r["liq_passivo_mean"],3), "p1", r["p1"], "p2", r["p2"])
