"""Antes vs Depois das travas de entrada no replay de 08/12.

O QUE COMPARA

    A9 EXATO como era (as três flags desligadas) contra A9 com as travas
    ligadas. Mesmo dia, mesmos dados, mesma latência de 100 ms, mesmo custo.
    A única diferença é `a9.FILTRO_DIRECIONAL`, `a9.FILTRO_INSTANTANEO` e
    `a9.EXIGIR_NIVEL_VP`.

COMO AS FLAGS SÃO DESLIGADAS

    `a9.decisao_entrada` e as funções de trava leem a flag do MÓDULO
    `dominio.a9`, que as importou de `parametros` no import. Trocar em
    `parametros` depois do import não teria efeito — é o mesmo tropo do
    `TETO_ESPERA_S` da ponte, que já custou um bug. Aqui se troca no módulo
    `a9` de fato, que é o que a função lê em tempo de chamada.

    (`sessao._bloqueado_por_travas` também lê `a9.FILTRO_*`, então a troca
    vale para os dois lugares.)

O QUE SE QUER VER

    - quantos trades sobrevivem
    - se #30, #37 e #42 (os citados na auditoria) desaparecem, e o que
      aconteceu com os pontos deles
    - se o resultado líquido melhora ou piora

USO
    DSN='...' python research/ab_travas_a9.py [--data 2026-12-08]
"""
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
#: trades citados na auditoria visual de 08/12
ALVOS = (10, 19, 30, 37, 42)


def roda(data: str, travas: bool):
    """Roda a A9 no dia. Devolve (trades, sessao)."""
    # troca efetiva no módulo que as funções leem em tempo de chamada
    a9.FILTRO_DIRECIONAL = travas
    a9.FILTRO_INSTANTANEO = travas
    a9.EXIGIR_NIVEL_VP = travas

    # `_roda_a9` espera `ticks_cru` (tuplas com o LADO no campo 4) e `snaps`
    # como objetos `Snapshot` — não o pivot do livro. Usar a pivotada como
    # `ticks` faz `_roda_a9` ler a string do nome da coluna como `s.ts`
    # (AttributeError: 'str' object has no attribute 'ts').
    #
    # `_le_banco()` não recebe dia: usa `INI`/`FIM` do módulo. Por isso este
    # script é de UM dia — o mesmo do `gerar_replay_a9`.
    ticks_cru, brutos = R._le_banco()
    snaps = R._snapshots(brutos)
    sessao = R._roda_a9(ticks_cru, snaps)
    return list(sessao.trades), sessao


def linhas(trades):
    """(ts_abertura, direcao, entrada, bruto) por trade, na ordem de execução."""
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

    # ── o que aconteceu com os trades citados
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

    # ── comparação por instante de entrada (não por índice, que muda)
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
