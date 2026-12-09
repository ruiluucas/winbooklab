"""Grade de sensibilidade dos 2 limiares novos — decide se há sinal.

CONTEXTO (09/12/2026)
    Com `tolerancia=15` e `razao_parede=2,0`, a Fluxo Estrutural caiu de 40
    para 4 trades em 08/12, todos stop. Os filtros removem exatamente o que a
    inspeção visual apontou (#9, #13, #14), mas também não sobra nada que
    ganhe. Duas leituras possíveis:

        (a) o limiar está apertado demais -> afrouxar e ver se volta
        (b) não há estrutura nesse mercado -> nenhuma célula presta

    Esta grade distingue as duas SEM mudar lógica: só dois números variam.

CRITÉRIO DE DECISÃO (fixado ANTES de rodar, para não racionalizar depois)
    Uma célula é candidata se, nos DOIS dias:
        n >= 15   (amostra mínima para 25% de acerto ter significado)
        liq > 0   (paga 2,56 passivo)
    Se NENHUMA célula passar, o veredito é [PASS] e a série sobre estrutura
    está encerrada com 2 dias.

USO
    PYTHONPATH=core/python:research python research/grade_parede_0912.py
"""
from __future__ import annotations

import itertools
import os
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import cache_parquet as CP  # noqa: E402
import fluxo_estrutural as FE  # noqa: E402
import motor_v2_microestrutura as M  # noqa: E402

DIAS = ["2026-12-08", "2026-12-09"]
TOLERANCIAS = [10.0, 15.0, 20.0, 25.0]
PAREDES = [1.2, 1.5, 2.0]

#: critério fixado antes de rodar
N_MIN = 15


def _carrega(dia):
    ticks, book = CP.carrega_dia(dia)
    s = M.monta_sensores(ticks, M.pivot_book(book))
    poc, vah, val = FE.estrutura_de_ticks(ticks, s)
    return s, poc, vah, val, FE.gaps_de(s), FE.parede_l2(book, 1)


def _m(tr):
    if not tr:
        return {"n": 0, "liq": 0.0, "total": 0.0, "acerto": 0.0}
    liq = [t["bruto"] - FE.C_PASSIVO for t in tr]
    return {"n": len(liq), "liq": statistics.fmean(liq), "total": sum(liq),
            "acerto": 100.0 * sum(1 for x in liq if x > 0) / len(liq)}


def principal() -> int:
    dados = {d: _carrega(d) for d in DIAS}
    print(f"{'tol':>5s} {'parede':>7s} | "
          + " | ".join(f"{d[5:]} n / liq" for d in DIAS) + " | veredito")
    print("-" * 88)

    candidatas = []
    for tol, par in itertools.product(TOLERANCIAS, PAREDES):
        p = FE.Parametros(tolerancia_nivel=tol, razao_parede=par)
        cel, ok = [], True
        for d in DIAS:
            s, poc, vah, val, gaps, pdd = dados[d]
            tr = FE.roda(s, poc, vah, val, 168100.0, p, gaps, parede=pdd)
            m = _m(tr)
            cel.append(m)
            if m["n"] < N_MIN or m["liq"] <= 0:
                ok = False
        linha = " | ".join(f"{m['n']:3d} / {m['liq']:+7.2f}" for m in cel)
        ver = "CANDIDATA" if ok else ""
        if ok:
            candidatas.append((tol, par, cel))
        print(f"{tol:5.0f} {par:7.1f} | {linha} | {ver}")

    print()
    print("=" * 88)
    if not candidatas:
        print(f"NENHUMA célula com n>={N_MIN} e líquido>0 nos dois dias.")
        print("VEREDITO: [PASS] — não há estrutura explorável nesses 2 dias")
        print("com parede passiva real. Mais dias, não mais limiar.")
    else:
        print(f"{len(candidatas)} candidata(s):")
        for tol, par, cel in candidatas:
            print(f"  tol={tol:.0f} parede={par:.1f} -> "
                  + "  ".join(f"n={m['n']} liq={m['liq']:+.2f}" for m in cel))
        print()
        print("ATENÇÃO: escolher a melhor célula depois de ver o resultado É")
        print("overfitting. O teste honesto é ela sobreviver num dia novo.")
    print("=" * 88)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
