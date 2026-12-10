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
    print("lendo do banco (uma vez)…", flush=True)

    combos = []
    for k in (0, 1, 2, 3):
        for c in itertools.combinations(("d", "i", "n"), k):
            combos.append(c)

    rot = {"d": "direcional", "i": "instant.", "n": "nivelVP"}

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
