from __future__ import annotations

from .dominio_compat import a9 as a9_core
from .dominio_compat import parametros

TICK = parametros.TICK

class ZonasIncrementais:

    def __init__(self):
        self.reinicia()

    def reinicia(self) -> None:
        self._n = 0
        self._cont: dict[int, int] = {}

    def amostra(self, valores) -> list[list[float]]:
        n = len(valores)

        if self._n and n <= self._n:
            self.reinicia()

        for i in range(self._n, n):
            p = a9_core.arredonda_tick(valores[i])
            self._cont[p] = self._cont.get(p, 0) + 1
        self._n = n

        return self._agrupa()

    def _agrupa(self) -> list[list[float]]:
        cont = self._cont
        if not cont:
            return []
        vals = list(cont.values())
        media = sum(vals) / len(vals)
        fortes = sorted(p for p, n in cont.items() if n > media * 1.5)
        zonas: list[list[float]] = []
        atual: list[int] = []
        for p in fortes:
            if atual and p - atual[-1] > TICK * 2:
                zonas.append([min(atual), max(atual)])
                atual = []
            atual.append(p)
        if atual:
            zonas.append([min(atual), max(atual)])
        return [z for z in zonas if z[1] - z[0] >= TICK * 2]

__all__ = ["ZonasIncrementais"]
