"""OOS multi-dia da Fluxo Estrutural + saida fixa vs estrutural.

POR QUE

    A serie inteira tem 2 dias: 08/12 (lateral, +50) e 09/12 (alta, +610).
    Um filtro que so e testado nesses dois nao distingue edge de regime. Este
    script roda os 4 pregoes de novembro (23-26) e reporta cada dia separado,
    com LONG/SHORT separados e CONTROLE PAREADO.

    O controle e o que decide: entradas aleatorias com a MESMA geometria
    (stop 25, alvo 60, 15 min) na mesma janela do dia. Se a estrategia nao
    bate o aleatorio de forma consistente nos 4 dias, nao ha edge a medir.

SAIDA FIXA vs ESTRUTURAL
    Os dois rodam sobre os MESMOS sinais: a unica diferenca e o alvo.
        estrutural   alvo = distancia a POC/VWAP, clipada 40..120
        fixa         alvo = 60 (o mesmo do controle, para comparar direto)
    `mfe`/`mae` sao gravados em ambos, entao a comparacao nao exige re-rodar
    o motor — e o mesmo trade com duas regras de saida.

CUSTO
    Passivo 2,56 (BTG + RLP, corretagem zero). A mercado 7,56.

USO
    DSN='...' python research/oos_multi_dia.py
    DSN='...' python research/oos_multi_dia.py --dias 2026-11-23 2026-11-24
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import fluxo_estrutural as FE  # noqa: E402
import motor_v2_microestrutura as M  # noqa: E402

DIAS_NOV = ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26"]


def _dias_do_cache(dia: str):
    """Le do parquet se existir; senao do banco. Cache e aceleracao, nao
    dependencia: o script tem de rodar antes do cache existir."""
    try:
        import cache_parquet as CP  # noqa: PLC0415

        ticks, book = CP.carrega_dia(dia)
        return ticks, M.pivot_book(book), True
    except Exception:  # noqa: BLE001
        cur = M.conecta().cursor()
        return (M.carrega_ticks(cur, dia), M.pivot_book(M.carrega_book(cur, dia)),
                False)


def roda_dia(dia: str, fech_d1: float, p: FE.Parametros):
    ticks, pivot, do_cache = _dias_do_cache(dia)
    s = M.monta_sensores(ticks, pivot)
    if s.empty:
        return None
    gaps = FE.gaps_de(s)
    poc, vah, val = FE.estrutura_de_ticks(ticks, s)
    mid0, midf = float(s["mid"].iloc[0]), float(s["mid"].iloc[-1])

    tr = FE.roda(s, poc, vah, val, fech_d1, p, gaps)

    # mesma geometria, alvo fixo 60
    p60 = FE.Parametros(alvo_piso=60.0, alvo_teto=60.0)
    tr60 = FE.roda(s, poc, vah, val, fech_d1, p60, gaps)

    # controle: entradas aleatorias, alvo 60, mesma janela
    rng = np.random.default_rng(abs(hash(dia)) % (2**32))
    idx = list(range(10, len(s) - 2))
    ctrl = {"long": [], "short": []}
    for k in range(400):
        d = 1 if k % 2 == 0 else -1
        i = int(rng.choice(idx))
        r = FE.saida(s, i, d, p.stop_pts, 60.0, 900, gaps)
        if r is not None:
            ctrl["long" if d > 0 else "short"].append(r["bruto"])

    return {
        "dia": dia, "cache": do_cache, "sensores": len(s), "gaps": len(gaps),
        "drift": midf - mid0, "tr": tr, "tr60": tr60, "ctrl": ctrl,
    }


def _m(xs, custo):
    if not xs:
        return None
    liq = [x - custo for x in xs]
    return {"n": len(liq), "bruto": statistics.fmean(xs),
            "liq": statistics.fmean(liq), "total": sum(liq),
            "acerto": 100.0 * sum(1 for v in liq if v > 0) / len(liq)}


def _lin(rot, m, larg=30):
    if m is None:
        return f"  {rot:{larg}s} n=0"
    return (f"  {rot:{larg}s} n={m['n']:4d}  acerto {m['acerto']:5.1f}%  "
            f"bruto {m['bruto']:+7.2f}  liq {m['liq']:+7.2f}  "
            f"total {m['total']:+8.1f}")


def principal() -> int:
    ap = argparse.ArgumentParser(description="OOS multi-dia.")
    ap.add_argument("--dias", nargs="*", default=DIAS_NOV)
    ap.add_argument("--fech-d1", type=float, default=168100.0)
    a = ap.parse_args()

    p = FE.Parametros()
    res = []
    for d in a.dias:
        print(f"carregando {d}…", flush=True)
        r = roda_dia(d, a.fech_d1, p)
        if r is None:
            print(f"  {d}: sem dados")
            continue
        res.append(r)
        print(f"  {r['sensores']:,} sensores | {r['gaps']} gaps | "
              f"drift {r['drift']:+.0f} | {len(r['tr'])} trades "
              f"({'cache' if r['cache'] else 'banco'})", flush=True)

    print()
    for r in res:
        print("=" * 92)
        print(f"{r['dia']}  —  drift do dia {r['drift']:+.0f} pts")
        print("=" * 92)
        tr = r["tr"]
        for d, nome in ((1, "LONG"), (-1, "SHORT")):
            sub = [t["bruto"] for t in tr if t["direcao"] == d]
            ac = r["ctrl"]["long" if d > 0 else "short"]
            print(_lin(f"{nome} estrutural", _m(sub, FE.C_PASSIVO)))
            print(_lin(f"{nome} CONTROLE aleatorio", _m(ac, FE.C_PASSIVO)))
            if sub and ac:
                dif = statistics.fmean(sub) - statistics.fmean(ac)
                print(f"  {'':30s}   -> alpha vs controle {dif:+7.2f} pts/op")
        print(_lin("TODOS estrutural", _m([t["bruto"] for t in tr], FE.C_PASSIVO)))
        print(_lin("TODOS saida fixa 60", _m([t["bruto"] for t in r["tr60"]],
                                             FE.C_PASSIVO)))
        if tr:
            print(f"  {'':30s}   mfe {statistics.median(t['mfe'] for t in tr):+7.1f}"
                  f"  mae {statistics.median(t['mae'] for t in tr):+7.1f}")
            from collections import Counter  # noqa: PLC0415
            c = Counter(t["motivo"] for t in tr)
            print(f"  {'':30s}   saidas: " +
                  " ".join(f"{k}={v}" for k, v in c.most_common()))

    # consolidado
    if res:
        print()
        print("=" * 92)
        print("CONSOLIDADO (todos os dias)")
        print("=" * 92)
        todos = [t["bruto"] for r in res for t in r["tr"]]
        cl = [x for r in res for x in r["ctrl"]["long"]]
        cs = [x for r in res for x in r["ctrl"]["short"]]
        print(_lin("estrategia", _m(todos, FE.C_PASSIVO)))
        print(_lin("controle LONG", _m(cl, FE.C_PASSIVO)))
        print(_lin("controle SHORT", _m(cs, FE.C_PASSIVO)))
        if todos and (cl or cs):
            base = cl + cs
            print(f"  {'':30s}   -> alpha {statistics.fmean(todos) - statistics.fmean(base):+7.2f}")
        pos = sum(1 for r in res
                  if _m([t["bruto"] for t in r["tr"]], FE.C_PASSIVO)
                  and _m([t["bruto"] for t in r["tr"]], FE.C_PASSIVO)["liq"] > 0)
        print(f"  dias com liquido positivo: {pos}/{len(res)}")
    print()
    print("LEITURA: o controle e a mesma geometria com entrada aleatoria.")
    print("Sem alpha positivo consistente nos 4 dias, nao ha edge a medir.")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
