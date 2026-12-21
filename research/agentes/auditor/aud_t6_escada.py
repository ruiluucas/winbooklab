
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
from harness import avaliar as H

# Escada de posicao unica: so pode haver 1 trade aberto por vez; um sinal
# enquanto outro esta aberto e' bloqueado (nao libera vaga); quando o trade
# fecha em t+h (ou o sinal some), a proxima vaga abre.
# Implementacao: percorrer eventos ordenados por t0 dentro do dia; se t0 <
# fim_do_trade_aberto -> bloqueado; senao, aceita e marca fim = t0+h (para h
# em segundos; o alvo e' o mid em t+h). Tambem testar a variante "fila":
# em vez de bloquear, o sinal e' retido ate a vaga abrir.

dias = C.DIAS
h = 15
s_ev, a_ev, d_ev, t_ev = [], [], [], []
for dia in dias:
    d = C.carrega(dia)
    fig = {"micro": lambda dd, ii: SA.microprice_mid(dd)[ii]}
    ev = SA.eventos(d, fig, h)
    s_ev.append(ev["micro"]); a_ev.append(ev["alvo"])
    d_ev.append(ev["dia"]); t_ev.append(ev["t0"])
s = np.concatenate(s_ev); a = np.concatenate(a_ev)
dd = np.concatenate(d_ev); tt = np.concatenate(t_ev)

# baseline
base = H.avalia_nucleo(s, a, h, 2.5, dias=dd, t0=tt)
print("base: n", base["n_eventos"], "IC", round(base["ic_spearman"],4),
      "bruto", round(base["bruto_mean"],4), "liq", round(base["liq_passivo_mean"],4),
      "p1", base["p1"], "p2", base["p2"])

# escada: por dia, ordenar por t0 (ja ordenado), bloquear enquanto aberto
keep = np.zeros(len(s), dtype=bool)
for dia in set(dd.tolist()):
    m = np.where(dd == dia)[0]
    t = tt[m]
    fim = -np.inf
    for j, i in enumerate(m):
        if t[j] >= fim:
            keep[i] = True
            fim = t[j] + h
n_after = int(keep.sum())
r = H.avalia_nucleo(s[keep], a[keep], h, 2.5, dias=dd[keep], t0=tt[keep])
print(f"escada(1 vaga): n {n_after} ({100*n_after/len(s):.1f}%) IC {r['ic_spearman']:.4f} "
      f"t {r['ic_t']:.2f} bruto {r['bruto_mean']:.4f} liq {r['liq_passivo_mean']:.4f} "
      f"p1 {r['p1']} p2 {r['p2']} dias {r['dias_positivos']}")

# variante: bloquear trade que libera vaga -> proximo sinal aceito quando vaga
# aberta (mesmo acima). Alternativa: fila (espera abre vaga) = sinal retido
# ate o fim do trade aberto; se o sinal ainda vale em t_fim? Nao ha como
# re-prever; testar "trade na vaga ficou ocupado por h e o sinal bloqueado
# e' descartado" (acima). Variante "orcamento de tempo": sinal bloqueado
# nao pode ser executado -> a taxa cai para ~1 trade/15s.

# Escada com h=5 tambem (A-013 e' h=5)
s5, a5, d5, t5 = [], [], [], []
for dia in dias:
    d = C.carrega(dia)
    fig = {"micro": lambda dd_, ii: SA.microprice_mid(dd_)[ii]}
    ev = SA.eventos(d, fig, 5)
    s5.append(ev["micro"]); a5.append(ev["alvo"])
    d5.append(ev["dia"]); t5.append(ev["t0"])
s5 = np.concatenate(s5); a5 = np.concatenate(a5)
d5 = np.concatenate(d5); t5 = np.concatenate(t5)
keep5 = np.zeros(len(s5), dtype=bool)
for dia in set(d5.tolist()):
    m = np.where(d5 == dia)[0]; t = t5[m]; fim = -np.inf
    for j, i in enumerate(m):
        if t[j] >= fim:
            keep5[i] = True; fim = t[j] + 5
r5 = H.avalia_nucleo(s5[keep5], a5[keep5], 5, 2.5, dias=d5[keep5], t0=t5[keep5])
print(f"escada h=5: n {int(keep5.sum())} IC {r5['ic_spearman']:.4f} t {r5['ic_t']:.2f} "
      f"bruto {r5['bruto_mean']:.4f} liq {r5['liq_passivo_mean']:.4f} p1 {r5['p1']} p2 {r5['p2']}")
