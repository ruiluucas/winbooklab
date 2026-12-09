"""Compara a Fluxo Estrutural ANTES x DEPOIS dos 4 ajustes de 09/12.

Le do cache parquet (segundos). Mede quantos trades o filtro novo remove,
quais são os #9/#13/#14 do dia 08/12, e se o #14 seguia em 'sem nível'.

USO
    PYTHONPATH=core/python:research python research/ab_filtros_0912.py
"""
from __future__ import annotations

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


def _s(dia):
    ticks, book = CP.carrega_dia(dia)
    s = M.monta_sensores(ticks, M.pivot_book(book))
    poc, vah, val = FE.estrutura_de_ticks(ticks, s)
    return s, poc, vah, val, FE.gaps_de(s), FE.parede_l2(book, 1)


def _m(tr, custo=FE.C_PASSIVO):
    if not tr:
        return {"n": 0, "liq": 0.0, "total": 0.0, "acerto": 0.0,
                "bruto": 0.0}
    br = [t["bruto"] for t in tr]
    liq = [x - custo for x in br]
    return {"n": len(br), "bruto": statistics.fmean(br),
            "liq": statistics.fmean(liq), "total": sum(liq),
            "acerto": 100.0 * sum(1 for x in liq if x > 0) / len(liq)}


def principal() -> int:
    # ANTES: tolerância 25, sem parede, sem absorção (como estava em 08/12)
    antes_p = FE.Parametros(tolerancia_nivel=25.0, usar_parede=False,
                            usar_absorcao=False)
    depois_p = FE.Parametros()   # tolerância 15 + parede 2x + absorção

    for dia in DIAS:
        s, poc, vah, val, gaps, par = _s(dia)
        pd = 168100.0
        a = FE.roda(s, poc, vah, val, pd, antes_p, gaps, parede=par)
        d = FE.roda(s, poc, vah, val, pd, depois_p, gaps, parede=par)

        print("=" * 88)
        print(f"{dia}   (cache)  —  custo passivo {FE.C_PASSIVO}")
        print("=" * 88)
        for rot, tr in (("ANTES (tol 25, sem parede)", a),
                        ("DEPOIS (tol 15, parede 2x, absorcao)", d)):
            m = _m(tr)
            print(f"  {rot:38s} n={m['n']:3d}  acerto {m['acerto']:5.1f}%  "
                  f"bruto {m['bruto']:+7.2f}  liq {m['liq']:+7.2f}  "
                  f"total {m['total']:+8.1f}")

        # o que sobrou / o que saiu
        ts_a = {t["ts_sinal"] for t in a}
        ts_d = {t["ts_sinal"] for t in d}
        print(f"  removidos {len(ts_a - ts_d):3d} | mantidos {len(ts_a & ts_d):3d}"
              f" | novos {len(ts_d - ts_a):3d}")

        # os trades apontados pelo usuário em 08/12
        if dia == "2026-12-08":
            alvo = {"10:57:12": "#9", "11:22:38": "#13", "11:25:06": "#14"}
            print("  trades apontados na inspecao visual:")
            for hhmm, nome in alvo.items():
                h = int(hhmm[:2])
                mnt = int(hhmm[3:5])
                cards = [t for t in a if t["ts_sinal"].hour == h
                         and t["ts_sinal"].minute == mnt]
                ficou = any((t["ts_sinal"].hour, t["ts_sinal"].minute)
                            == (h, mnt) for t in d)
                orig = (f"nivel {cards[0]['nivel']:.0f} "
                        f"dist {abs(cards[0]['preco_fill'] - cards[0]['nivel']):.0f} pts"
                        if cards else "nao reproduzido")
                print(f"    {nome:4s} {hhmm}  {orig:32s} -> "
                      f"{'AINDA ENTRA' if ficou else 'BLOQUEADO'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
