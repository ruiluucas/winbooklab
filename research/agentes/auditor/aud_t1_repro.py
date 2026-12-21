
import os, sys, json, time
import numpy as np
ROOT = "/home/rui/Projetos/winbooklab"; os.chdir(ROOT)
sys.path.insert(0, "research")
from harness import avaliar as H
from harness import util

z = np.load("research/agentes/auditor/_cache_a15.npz", allow_pickle=True)
P = {k: z[k] for k in z.files}
a, d, t0 = P["alvo"], P["dia"], P["t0"]
s = P["micro"]
res = H.avaliar(s, a, 15, 2.5, dias=d, t0=t0, gravar=False)
print("REPRO A-007: ic", round(res["ic_spearman"],5), "t", round(res["ic_t"],4),
      "dias", res["dias_positivos"], "bruto", round(res["bruto_mean"],4),
      "liq25", round(res["liq_passivo_mean"],4), "p1", res["p1"], "p2", res["p2"],
      "passou", res["passou"])
print("extremo:", {k: round(v,4) if isinstance(v,float) else v for k,v in res["extremo"].items()})
print("direcoes:", {k: (round(v,4) if isinstance(v,float) else v) for k,v in res["direcoes"].items()})
print("por_dia:", {k: {kk: round(vv,4) if isinstance(vv,float) else vv for kk,vv in v.items()} for k,v in res["por_dia"].items()})
print("qtabela:")
for row in res["quantil_tabela"]:
    print("  ", {k: (round(v,4) if isinstance(v,float) else v) for k,v in row.items()})
print("BINARIO sign(s)*a:")
sb = np.sign(s)
p2b = H.avalia_nucleo(sb, a, 15, 2.5, dias=d, t0=t0)
print("   liq25", round(p2b["liq_passivo_mean"],4), "p1", p2b["p1"], "p2", p2b["p2"],
      "extremo liq25_longo", round(p2b["extremo"].get("liq_2_5_longo", float("nan")),4),
      "liq25_curto", round(p2b["extremo"].get("liq_2_5_curto", float("nan")),4),
      "n_alto", p2b["extremo"].get("n_alto_abs"))
print("   extremo:", {k: round(v,4) if isinstance(v,float) else v for k,v in p2b["extremo"].items()})
