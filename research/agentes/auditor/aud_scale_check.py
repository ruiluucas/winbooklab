
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/A")
import cache_loader as C, sinais_a as SA
d = C.carrega("2026-12-10")
# quanto custa 1 tick? spread mediano
sp = d.pa[:,0]-d.pb[:,0]
print("spread mediano", np.median(sp), "p05", np.quantile(sp,.05), "p95", np.quantile(sp,.95))
# micro-mid = I*spread/2 => micro em pts e' limitado a spread/2
m = SA.microprice_mid(d); I = SA.deseq_top(d)
print("max |micro|", np.nanmax(np.abs(m)), "max|I|", np.nanmax(np.abs(I)))
# custo passivo 2.5 = metade do spread (5 pts) -> para trade no mid o custo
# correto e' o spread inteiro (5) na entrada+sina? A tabela de custo e' do pre-registro.
# Se micro-mid (pontos de "edge" estimado) for ~ I*2.5 max, um edge de 2.65 pts
# no extremo == maximizar a selecao do lado com |micro| grande (lado do book),
# nao um alpha: o microprice e' o proprio estimador de preco justo no snapshot.
# A questao: micro-mid NO snapshot t e' um bom preditor do mid em t+h?
# Se sim seria arbitragem de 1 snapshot (meio spread) em h>=5s — possivel
# somente se o book "revelar" direcao antes; o custo de cruzar o spread e' 5.
print("frac |micro|>=p80", (np.abs(m) >= np.quantile(np.abs(m), .8)).mean())
