from __future__ import annotations

import datetime as dt
import random
import statistics
from collections.abc import Callable
from dataclasses import dataclass

@dataclass(frozen=True)
class Par:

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
        return self.real - self.media_controle

def sorteia_instantes(
    ts: dt.datetime, *, n: int, jitter_s: int = 120, rng: random.Random,
) -> list[dt.datetime]:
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
