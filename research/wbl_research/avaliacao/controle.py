"""Controle pareado por horário — a alternativa honesta ao sorteio no dia.

O PROBLEMA QUE ELE RESOLVE (medido, FASE 0 de 09/12/2026)
    O controle que "provou" alpha usava `rng.choice(range(10, len(s)-2))`:
    sorteava a entrada em QUALQUER instante do dia. Com isso, a diferença
    entre estratégia e controle mede também a diferença entre "operar em
    horários que a regra escolheu" e "operar em horários quaisquer" — não
    mede a REGRA.

    A correção é parear: para cada entrada real, sortear controles no MESMO
    instante (±2 min) e com a mesma direção. Assim a única diferença que
    sobra é o critério de entrada — que é o que se quer testar.

POR QUE AQUI E NÃO NO SCRIPT
    O código que decide o resultado não era testado (vivia em
    `motor_v2_microestrutura.py:566`, um script de experimento). Regra que
    decide número de pesquisa tem de ser biblioteca com teste.

UNIDADE ESTATÍSTICA
    O pareamento é por HORÁRIO; a inferência é por SESSÃO. As duas coisas
    juntas: `par_por_entrada` devolve pares, e `diferenca_pareada` agrega
    por sessão para não repetir o erro do t por trade.
"""
from __future__ import annotations

import datetime as dt
import random
import statistics
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Par:
    """Uma entrada real e os controles sorteados no mesmo instante."""

    sessao: str
    ts: dt.datetime
    direcao: int
    real: float
    controles: tuple[float, ...]

    @property
    def media_controle(self) -> float:
        return statistics.fmean(self.controles) if self.controles else float("nan")

    @property
    def delta(self) -> float:
        """Excesso da real sobre o controle pareado."""
        return self.real - self.media_controle


def sorteia_instantes(
    ts: dt.datetime, *, n: int, jitter_s: int = 120, rng: random.Random,
) -> list[dt.datetime]:
    """`n` instantes em torno de `ts`, com jitter de até ±`jitter_s`.

    O jitter existe para não medir exatamente o mesmo tick: com o mesmo
    instante, o controle vira uma cópia da entrada e o delta é zero por
    construção, não por ausência de edge.
    """
    return [ts + dt.timedelta(seconds=rng.randint(-jitter_s, jitter_s))
            for _ in range(n)]


def controle_pareado(
    entradas: list[dict],
    avalia: Callable[[dt.datetime, int], float | None],
    *,
    n_por_entrada: int = 5,
    jitter_s: int = 120,
    semente: int = 7,
) -> list[Par]:
    """Constrói os pares. `avalia(ts, direcao)` devolve R ou None.

    `entradas` tem `{"sessao", "ts", "direcao", "r"}`. Instantâneos que
    `avalia` recusa (fora do dia, sem dado) são descartados — e o par fica
    com os controles que sobraram. Par sem controle nenhum é omitido, não
    contado como delta zero: ausência de controle não é evidência de nada.
    """
    rng = random.Random(semente)
    pares: list[Par] = []
    for e in entradas:
        vals = []
        for t in sorteia_instantes(e["ts"], n=n_por_entrada, jitter_s=jitter_s,
                                   rng=rng):
            r = avalia(t, e["direcao"])
            if r is not None:
                vals.append(float(r))
        if not vals:
            continue
        pares.append(Par(
            sessao=str(e.get("sessao", "?")), ts=e["ts"],
            direcao=int(e["direcao"]), real=float(e["r"]),
            controles=tuple(vals)))
    return pares


def diferenca_pareada(pares: list[Par]) -> dict:
    """Estatística do excesso, agregando por SESSÃO.

    Devolve o delta médio por sessão, o desvio ENTRE sessões e o t nessa
    unidade — de novo, não por operação.
    """
    if not pares:
        return {"n_pares": 0, "n_sessoes": 0, "delta": float("nan"),
                "t": 0.0, "sessoes": {}}

    por_sessao: dict[str, list[float]] = {}
    for p in pares:
        por_sessao.setdefault(p.sessao, []).append(p.delta)

    medias = {s: statistics.fmean(v) for s, v in por_sessao.items()}
    vals = list(medias.values())
    n_s = len(vals)
    med = statistics.fmean(vals)
    if n_s >= 2:
        desv = statistics.stdev(vals)
        t = med / (desv / (n_s ** 0.5)) if desv > 0 else 0.0
    else:
        desv, t = 0.0, 0.0

    return {
        "n_pares": len(pares), "n_sessoes": n_s, "delta": med,
        "desvio_entre_sessoes": desv, "t": t, "sessoes": medias,
        "por_operacao": statistics.fmean([p.delta for p in pares]),
    }


__all__ = ["Par", "controle_pareado", "diferenca_pareada", "sorteia_instantes"]
