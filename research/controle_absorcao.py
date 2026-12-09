"""Controle aleatório para a contagem de absorção/exaustão de 08/12.

POR QUE ISTO EXISTE
    Contar 157 absorções e 34 exaustões não responde nada. A pergunta que o
    método do projeto obriga (`docs/estrategia/METODO-E-BECOS.md`): **o evento
    é distinguível do acaso?** Sem controle, 157 é só um número.

    O controle é o mesmo detector rodado sobre horários SORTEADOS do mesmo dia,
    com a mesma densidade de ticks. Se a taxa de eventos sorteados for parecida
    com a real, o detector está medindo "mercado mexendo", não absorção.

    Controle negativo, portanto — não prova que absorção funciona. Prova se
    ela é ESPECÍFICA no tempo, que é o pré-requisito de qualquer EV.

COMO
    1. Roda o detector no dado real -> N_real.
    2. Embaralha os instantes dos ticks (mantendo os preços na ordem em que
       apareceram) e roda de novo, K vezes -> distribuição de N_sorteado.
    3. Reporta o percentil de N_real nessa distribuição.

    Se N_real está no meio da distribuição, o detector não distingue nada.

USO
    DSN='...' python research/controle_absorcao.py
"""
from __future__ import annotations

import os
import random
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "research"))

import conta_absorcao_exaustao as base  # noqa: E402

K_EMBARALHADAS = 20


def _instantes_sorteados(instantes: list[float], seed: int) -> list[float]:
    """Instantes NOVOS dentro da sessão, preservando a distribuição de deltas.

    Embaixar dos INSTANTES, não dos valores: preço, volume e lado ficam na
    ordem original. Assim a "história de fluxo" some (o que o controle precisa
    isolar), mas a distribuição marginal de preço/volume permanece.

    BUG QUE ISTO CORRIGE (07/12/2026 — medido)
        A primeira versão fazia `shuffle(instantes)` e depois `sort()` para
        manter a monotonicidade. Sort depois de shuffle RESTAURA a sequência
        original: os 20 controles deram todos exatamente 157 e 34, idênticos
        ao dado real, e o script reportou "percentil 0%".

        Agora os deltas são sorteados e os instantes reconstruídos a partir
        deles. A distribuição dos intervalos é preservada; a posição no dia é
        que muda.
    """
    t0, t1 = instantes[0], instantes[-1]
    rnd = random.Random(seed)
    deltas = [instantes[i + 1] - instantes[i] for i in range(len(instantes) - 1)]
    rnd.shuffle(deltas)
    novo = [t0]
    for d in deltas:
        novo.append(novo[-1] + d)
    # Reancora para caber na sessão: se a soma desviar, escala de volta.
    span_novo, span_real = novo[-1] - novo[0], t1 - t0
    if span_novo > 0:
        f = span_real / span_novo
        novo = [t0 + (x - t0) * f for x in novo]
    return novo


def _conta(ticks, snaps, zonas, instantes: list[float]) -> tuple[int, int]:
    """Roda o detector do `base` com os instantes dados -> (abs, exa)."""
    import bisect
    from collections import deque

    from winbookcore.dominio import microestrutura as micro

    snap_ts = [s.ts.timestamp() for s in snaps]
    ofi_hist: deque = deque()

    def ofi_em(t: float) -> float:
        while ofi_hist and t - ofi_hist[0][0] > base.OFFI_S:
            ofi_hist.popleft()
        return sum(x[1] for x in ofi_hist)

    jan: deque = deque()
    n_abs = n_exa = 0
    ultima_abs = ultima_exa = 0.0
    agressao_antes = 0.0
    i_snap = 0
    snap_antes = None

    for idx, (_, last, _vol, vc, vv) in enumerate(ticks):
        agora = instantes[idx]
        while i_snap < len(snaps) and snap_ts[i_snap] <= agora:
            atual = snaps[i_snap]
            ofi_hist.append((snap_ts[i_snap], micro.ofi(snap_antes, atual)))
            snap_antes = atual
            i_snap += 1

        jan.append((agora, float(last), float(vc), float(vv)))
        while jan and agora - jan[0][0] > base.JANELA_S:
            jan.popleft()
        if agora - jan[0][0] < base.JANELA_S - 0.01:
            continue
        if agora - ultima_abs < base.JANELA_S and agora - ultima_exa < base.JANELA_S:
            continue

        v_compra = sum(x[2] for x in jan)
        v_venda = sum(x[3] for x in jan)
        p_ini, p_fim = jan[0][1], jan[-1][1]
        atual = snaps[min(i_snap, len(snaps) - 1)]
        j = bisect.bisect_right(snap_ts, agora - base.JANELA_S) - 1
        antes = snaps[max(j, 0)]
        _, qb, _, qa = micro._topo(atual)
        _, qb0, _, qa0 = micro._topo(antes)

        leitura = micro.LeituraFluxo(
            vol_compra=v_compra, vol_venda=v_venda,
            preco_ini=p_ini, preco_fim=p_fim,
            q_bid=qb, q_bid_antes=qb0, q_ask=qa, q_ask_antes=qa0,
            ofi_1s=ofi_em(agora))
        d = base._dist_zona(p_fim, zonas)

        if micro.absorcao(leitura, d) and agora - ultima_abs >= base.JANELA_S:
            n_abs += 1
            ultima_abs = agora
        if (micro.exaustao(leitura, d, agressao_antes)
                and agora - ultima_exa >= base.JANELA_S):
            n_exa += 1
            ultima_exa = agora
        agressao_antes = v_compra + v_venda
    return n_abs, n_exa


def _roda(embaralhar: bool, seed: int) -> tuple[int, int]:
    """Devolve (absorções, exaustões). `embaralhar` sorteia os instantes.

    A leitura do banco e a montagem dos snapshots vêm de `base` — mesma
    implementação do relatório principal, para o controle medir exatamente o
    mesmo detector.
    """
    ticks, brutos = base._le_banco()
    snaps = base._monta_snaps(brutos)
    zonas = base._zonas([(s.bid + s.ask) / 2.0 for s in snaps])
    instantes = [r[0].timestamp() for r in ticks]
    if embaralhar:
        instantes = _instantes_sorteados(instantes, seed)
    return _conta(ticks, snaps, zonas, instantes)


def principal() -> int:
    print("rodando o dado REAL...", flush=True)
    real_abs, real_exa = _roda(False, 0)
    print(f"  absorção={real_abs}  exaustão={real_exa}\n", flush=True)

    print(f"rodando {K_EMBARALHADAS} controles com instantes sorteados...",
          flush=True)
    abs_s: list[int] = []
    exa_s: list[int] = []
    for k in range(K_EMBARALHADAS):
        a, e = _roda(True, seed=1000 + k)
        abs_s.append(a)
        exa_s.append(e)
        print(f"  sorteio {k + 1:2d}: abs={a:4d} exa={e:3d}", flush=True)

    def resumo(nome: str, real: int, dist: list[int]) -> None:
        ordenado = sorted(dist)
        menores = sum(1 for x in ordenado if x < real)
        pct = 100.0 * menores / len(ordenado)
        print()
        print(f"{nome}")
        print(f"  real        = {real}")
        print(f"  sorteado    = min {ordenado[0]}  mediana {ordenado[len(ordenado) // 2]}"
              f"  max {ordenado[-1]}  (n={len(ordenado)})")
        print(f"  percentil   = {pct:.0f}%", end="")
        if pct >= 90 or pct <= 10:
            print("   <- DISTINGUÍVEL do acaso")
        else:
            print("   <- INDISTINGUÍVEL do acaso")

    resumo("ABSORÇÃO", real_abs, abs_s)
    resumo("EXAUSTÃO", real_exa, exa_s)
    print()
    print("LEITURA: percentil alto = o detector dispara MAIS no dado real que em")
    print("horários sorteados. Isso é especificidade temporal, não EV — ainda")
    print("falta saber se o preço anda a favor depois (5+ sessões, custo 10,06).")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
