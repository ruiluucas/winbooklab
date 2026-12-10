from __future__ import annotations

import math

from . import a9

class ZigZagIncremental:

    __slots__ = ("limiar", "_tend", "_ext", "_pivos", "_n")

    def __init__(self, limiar: int = a9.FILTRO_ZIG) -> None:
        self.limiar = limiar
        self._tend = 1
        self._ext: float | None = None
        self._pivos: list[float] = []
        self._n = 0

    def add(self, v: float) -> None:
        if self._n == 0:
            self._ext = v
            self._n = 1
            return
        self._n += 1
        ext = self._ext
        if self._tend > 0:
            if v > ext:  # type: ignore[operator]
                self._ext = v
            elif ext - v >= self.limiar:  # type: ignore[operator]
                self._pivos.append(ext)  # type: ignore[arg-type]
                self._tend = -1
                self._ext = v
        else:
            if v < ext:  # type: ignore[operator]
                self._ext = v
            elif v - ext >= self.limiar:  # type: ignore[operator]
                self._pivos.append(ext)  # type: ignore[arg-type]
                self._tend = 1
                self._ext = v

    def pernadas(self) -> list[float]:
        p = self._pivos
        return [abs(p[i] - p[i - 1]) for i in range(1, len(p))
                if p[i] != p[i - 1]]

    def __len__(self) -> int:
        return len(self._pivos)

class ZonasIncrementais:

    __slots__ = ("_cont",)

    def __init__(self) -> None:
        self._cont: dict[int, int] = {}

    def add(self, mid: float) -> None:
        p = a9.arredonda_tick(mid)
        self._cont[p] = self._cont.get(p, 0) + 1

    def zonas(self) -> list[list[int]]:
        if not self._cont:
            return []
        vals = list(self._cont.values())
        media = sum(vals) / len(vals)
        fortes = sorted(p for p, n in self._cont.items() if n > media * 1.5)
        zonas: list[list[int]] = []
        atual: list[int] = []
        for p in fortes:
            if atual and p - atual[-1] > a9.TICK * 2:
                zonas.append([min(atual), max(atual)])
                atual = []
            atual.append(p)
        if atual:
            zonas.append([min(atual), max(atual)])
        return [z for z in zonas if z[1] - z[0] >= a9.TICK * 2]

    def __len__(self) -> int:
        return len(self._cont)

class DesvioIncremental:

    __slots__ = ("_n", "_media", "_m2")

    def __init__(self) -> None:
        self._n = 0
        self._media = 0.0
        self._m2 = 0.0

    def add(self, v: float) -> None:
        self._n += 1
        delta = v - self._media
        self._media += delta / self._n
        self._m2 += delta * (v - self._media)

    def sigma(self) -> float:
        if self._n < 2:
            return 0.0
        var = self._m2 / (self._n - 1)
        return round(math.sqrt(var) if var > 0 else 0.0, 1)

    def __len__(self) -> int:
        return self._n
