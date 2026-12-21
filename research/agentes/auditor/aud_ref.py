
import os, sys, json
import numpy as np
ROOT = "/home/rui/Projetos/winbooklab"
os.chdir(ROOT)
sys.path.insert(0, "research")
sys.path.insert(0, "research/agentes/A")
import cache_loader as C
import sinais_a as SA
from harness import avaliar as H

def build(dia, h):
    d = C.carrega(dia)
    fig = {
        "ofi1": lambda dd, ii: SA.ofi_h(dd, 1, h)[ii],
        "ofi5": lambda dd, ii: SA.ofi_h(dd, 5, h)[ii],
        "I": lambda dd, ii: SA.deseq_top(dd)[ii],
        "micro": lambda dd, ii: SA.microprice_mid(dd)[ii],
        "beta": lambda dd, ii: SA.beta_cks_60(dd)[ii],
    }
    return SA.eventos(d, fig, h)

CH = ["alvo","t0","dia","ofi1","ofi5","I","micro","beta"]
partes = [build(dd, 15) for dd in C.DIAS]
P = SA.concat_dias(partes, CH)
for k in CH:
    print(k, P[k].shape, P[k][:3])
np.savez(os.path.join(ROOT, "research/agentes/auditor/_cache_a15.npz"),
         **{k: P[k] for k in CH})
