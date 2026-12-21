
import os, sys, numpy as np
ROOT="/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0,"research"); sys.path.insert(0,"research/agentes/C")
import cache_loader as C
import eventos as E
from sim_fila import Pregao, simula_fila
from harness import avaliar as H

DIAS = C.DIAS
dias = {dd: Pregao(dd) for dd in DIAS}
# grade 30s
grade = {}
for dd in DIAS:
    d = dias[dd]; rows=[]
    for (i, lado) in d.grade:
        fill, te, pe, q0 = simula_fila(d, i, lado, 5.0)
        if fill < 0: continue
        rows.append((i, int(lado), int(fill), float(te), float(pe), float(q0), float(d.mid[i])))
    grade[dd]=rows
for w in (1.0,):
    for h in (30,):
        sinal, alvo, rot, tt = [], [], [], []
        for dd in DIAS:
            d = dias[dd]
            for r in grade[dd]:
                i, lado, fill, te, pe, q0, m0 = r[0],r[1],r[2],r[3],r[4],r[5],r[6]
                if fill != 1: continue
                mf = E.mid_fut(d, te, h)
                if not np.isfinite(mf): continue
                sinal.append(float(lado)); alvo.append(-(mf-m0)*lado)
                rot.append(dd); tt.append(float(d.bts[i]))
        s = np.asarray(sinal); a = np.asarray(alvo)
        r = H.avalia_nucleo(s, a, h, 2.5, dias=np.asarray(rot), t0=np.asarray(tt))
        e = r["extremo"]
        print("C2 w=1 h=30:", "IC", round(r["ic_spearman"],4), "bruto", round(r["bruto_mean"],3),
              "liq", round(r["liq_passivo_mean"],3), "p1", r["p1"], "p2", r["p2"])
        print("   extremo liq_longo", round(e["liq_2_5_longo"],3), "liq_curto", round(e["liq_2_5_curto"],3),
              "n", e["n_alto_abs"], "lado longo n", e["n_longo"], "curto n", e["n_curto"])
        print("   direcoes liq_longo", round(r["direcoes"]["liq_2_5_longo"],3),
              "liq_curto", round(r["direcoes"]["liq_2_5_curto"],3))
