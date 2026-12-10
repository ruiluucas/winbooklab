from __future__ import annotations

import argparse
import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import gerar_replay_a9 as R  # noqa: E402
from winbookcore.dominio import a9  # noqa: E402
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

CUSTO = float(CUSTO_SEM_SPREAD)
ALVOS = (10, 19, 30, 37, 42)

def roda(data: str, travas: bool):
    a9.FILTRO_DIRECIONAL = travas
    a9.FILTRO_INSTANTANEO = travas
    a9.EXIGIR_NIVEL_VP = travas

    ticks_cru, brutos = R._le_banco()
    snaps = R._snapshots(brutos)
    sessao = R._roda_a9(ticks_cru, snaps)
    return list(sessao.trades), sessao

def linhas(trades):
    return [(t["abre"], t["direcao"], t["entrada"], t["bruto"]) for t in trades]

def resumo(trades) -> dict:
    if not trades:
        return {"n": 0, "liq": 0.0, "total": 0.0, "acerto": 0.0,
                "bruto": 0.0}
    br = [t["bruto"] for t in trades]
    liq = [x - CUSTO for x in br]
    return {"n": len(br), "bruto": sum(br) / len(br),
            "liq": sum(liq) / len(liq), "total": sum(liq),
            "acerto": 100.0 * sum(1 for x in liq if x > 0) / len(liq)}

def principal() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="2026-12-08")
    a = ap.parse_args()

    print(f"A9 EM {a.data} — COM vs SEM travas de entrada")
    print(f"custo {CUSTO:.2f} pts/op | latência {R.LATENCIA_MS} ms")
    print()

    print("rodando SEM travas (A9 como era)...", flush=True)
    sem, _ = roda(a.data, False)
    print("rodando COM travas (A9 novo)...", flush=True)
    com, _ = roda(a.data, True)

    for rot, tr in (("SEM", sem), ("COM", com)):
        m = resumo(tr)
        print(f"\n{rot} TRAVAS   n={m['n']:3d}  acerto={m['acerto']:5.1f}%"
              f"  bruto={m['bruto']:+7.2f}/op  líquido={m['liq']:+7.2f}/op"
              f"  total={m['total']:+9.1f}")

    print()
    print("=" * 82)
    print("TRADES CITADOS NA AUDITORIA (índice = ordem de execução, base 1)")
    print("=" * 82)
    ls, lc = linhas(sem), linhas(com)
    print(f"{'#':>4s} | {'SEM: dir / entrada / bruto':>34s}"
          f" | {'COM: dir / entrada / bruto':>30s}")
    print("-" * 82)
    for k in ALVOS:
        i = k - 1
        if 0 <= i < len(ls):
            _ts, d, ent, br = ls[i]
            lado = "LONG " if d > 0 else "SHORT"
            s = f"{lado} {ent:>8.1f} {br:+7.1f}"
        else:
            s = "(não existe)"
        if 0 <= i < len(lc):
            _ts, d, ent, br = lc[i]
            lado = "LONG " if d > 0 else "SHORT"
            c = f"{lado} {ent:>8.1f} {br:+7.1f}"
        else:
            c = "(não existe)"
        print(f"{k:>4d} | {s:>34s} | {c:>30s}")

    print()
    print("MESMOS INSTANTES — a entrada em cada ts sobreviveu?")
    ts_sem = {(ts, d): br for ts, d, _e, br in ls}
    ts_com = {(ts, d): br for ts, d, _e, br in lc}
    removidos = [k for k in ts_sem if k not in ts_com]
    novos = [k for k in ts_com if k not in ts_sem]
    print(f"  removidos pelas travas: {len(removidos)}")
    print(f"  surgidos por mudança de ocupação: {len(novos)}")
    if removidos:
        soma = sum(ts_sem[k] for k in removidos)
        liq = soma - CUSTO * len(removidos)
        print(f"  os removidos somavam {soma:+.1f} bruto / {liq:+.1f} líquido")
        print("  (líquido NEGATIVO dos removidos = as travas cortaram perdas)")

    print()
    print("=" * 82)
    print("LEITURA: número de trades cai é esperado — as travas filtram.")
    print("O que importa é o LÍQUIDO. Filtrar perdedor sobe; filtrar ganhador dói.")
    print("=" * 82)
    return 0

if __name__ == "__main__":
    raise SystemExit(principal())
