"""Ablaçãa das travas: qual delas, isolada, melhora o líquido?

O PROBLEMA

    As três juntas deram -17,60/op contra -13,33 sem trava. Piorou.
    Mas "as três juntas" mistura efeitos: uma pode ajudar e outra atrapalhar.
    E com 1 posição por vez há EFEITO CASCATA: barrar uma entrada muda quais
    entradas acontecem depois, então o resultado nunca é a simples soma.

    Este script roda cada trava SOZINHA, e depois pares, para separar:

        base       nenhuma
        d          direcional (EMA)
        i          instantâneo (2 s)
        n          nível VP
        d+i, d+n, i+n, d+i+n

    Se NENHUMA isolada melhora, a conclusão é que as travas não pagam — e é
    isso que se reporta. Não se escolhe a melhor combinação para justificar.

USO
    DSN='...' python research/ablacao_travas_a9.py
"""
from __future__ import annotations

import itertools
import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import gerar_replay_a9 as R  # noqa: E402
from winbookcore.dominio import a9  # noqa: E402
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

CUSTO = float(CUSTO_SEM_SPREAD)


def roda(flags: dict) -> list[dict]:
    """Roda a A9 com as flags dadas. Troca no MÓDULO `a9`, que é o lido."""
    a9.FILTRO_DIRECIONAL = bool(flags.get("d"))
    a9.FILTRO_INSTANTANEO = bool(flags.get("i"))
    a9.EXIGIR_NIVEL_VP = bool(flags.get("n"))
    ticks_cru, brutos = R._le_banco()
    snaps = R._snapshots(brutos)
    return list(R._roda_a9(ticks_cru, snaps).trades)


def metr(tr: list[dict]) -> dict:
    if not tr:
        return {"n": 0, "liq": 0.0, "total": 0.0, "acerto": 0.0}
    br = [t["bruto"] for t in tr]
    liq = [x - CUSTO for x in br]
    return {"n": len(br), "liq": sum(liq) / len(liq), "total": sum(liq),
            "acerto": 100.0 * sum(1 for x in liq if x > 0) / len(liq)}


def principal() -> int:
    # carrega os dados UMA vez: `_le_banco` é o custo dominante
    print("lendo do banco (uma vez)…", flush=True)

    combos = []
    for k in (0, 1, 2, 3):
        for c in itertools.combinations(("d", "i", "n"), k):
            combos.append(c)

    rot = {"d": "direcional", "i": "instant.", "n": "nivelVP"}

    # patch: `roda` relê o banco a cada chamada; aqui reaproveitamos
    ticks_cru, brutos = R._le_banco()
    snaps = R._snapshots(brutos)

    print(f"A9 EM 08/12 | custo {CUSTO:.2f} | latência {R.LATENCIA_MS} ms")
    print()
    print(f"{'travas':22s} {'n':>4s} {'acerto':>7s} {'líquido/op':>11s}"
          f" {'total':>10s} {'vs base':>10s}")
    print("-" * 70)

    base_total = None
    saidas = []
    for c in combos:
        a9.FILTRO_DIRECIONAL = "d" in c
        a9.FILTRO_INSTANTANEO = "i" in c
        a9.EXIGIR_NIVEL_VP = "n" in c
        tr = list(R._roda_a9(ticks_cru, snaps).trades)
        m = metr(tr)
        if not c:
            base_total = m["total"]
        delta = m["total"] - (base_total or 0.0)
        nome = "+".join(rot[x] for x in c) if c else "(nenhuma)"
        marca = "" if not c else ("  ← melhor" if False else "")
        print(f"{nome:22s} {m['n']:4d} {m['acerto']:6.1f}%"
              f" {m['liq']:+11.2f} {m['total']:+10.1f} {delta:+10.1f}{marca}")
        if c:
            saidas.append((delta, nome, m))

    print()
    print("=" * 70)
    positivas = [s for s in saidas if s[0] > 0]
    print(f"COMBINAÇÕES QUE MELHORARAM O TOTAL: {len(positivas)} de {len(saidas)}")
    if positivas:
        positivas.sort(reverse=True)
        d, nome, m = positivas[0]
        print(f"  melhor: {nome} ({d:+.1f} pts, {m['liq']:+.2f}/op)")
    else:
        print("  NENHUMA. As travas, isoladas ou em par, pioram ou empatam.")
    print()
    print("CUIDADO COM O EFEITO CASCATA: com 1 posição por vez, barrar uma")
    print("entrada muda quais acontecem depois. A diferença NÃO é a soma dos")
    print("trades barrados — é o resultado de uma sequência diferente.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
