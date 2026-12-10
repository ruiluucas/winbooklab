from __future__ import annotations

from .dominio_compat import a9 as a9_core
from .dominio_compat import parametros

class ZigzagIncremental:

    def __init__(self, limiar: int | None = None):
        self.limiar = parametros.FILTRO_ZIG if limiar is None else limiar
        self.reinicia()

    def reinicia(self) -> None:
        self._n = 0
        self._tend = 1
        self._ext: float | None = None
        self._pivos: list[float] = []
        self._primeiro: float | None = None

    def amostra(self, valores) -> list[float]:
        valores = list(valores)

        if self._n and len(valores) <= self._n:
            self.reinicia()

        if self._ext is None:
            return self._do_zero(valores)

        return self._continua(valores)

    def _do_zero(self, valores: list[float]) -> list[float]:
        self.reinicia()
        self._primeiro = valores[0] if valores else None
        self._processa(valores, i0=0)
        return self._amplitudes()

    def _continua(self, valores: list[float]) -> list[float]:
        self._processa(valores, i0=self._n)
        return self._amplitudes()

    def _processa(self, valores: list[float], i0: int) -> None:
        n = len(valores)
        if n < 3:
            self._n = n
            return

        if self._ext is None or i0 == 0:
            self._tend = 1
            self._ext = valores[0]
            self._pivos = []
            i0 = 1

        tend, ext, pivos = self._tend, self._ext, self._pivos
        limiar = self.limiar
        for i in range(i0, n):
            v = valores[i]
            if tend > 0:
                if v > ext:
                    ext = v
                elif ext - v >= limiar:
                    pivos.append(ext)
                    tend = -1
                    ext = v
            else:
                if v < ext:
                    ext = v
                elif v - ext >= limiar:
                    pivos.append(ext)
                    tend = 1
                    ext = v
        self._tend, self._ext, self._pivos = tend, ext, pivos
        self._n = n

    def _amplitudes(self) -> list[float]:
        amps = []
        for i in range(1, len(self._pivos)):
            d = abs(self._pivos[i] - self._pivos[i - 1])
            if d > 0:
                amps.append(d)
        return amps

def pernadas(valores, cache: ZigzagIncremental | None = None) -> list[float]:
    if cache is None:
        return a9_core.zigzag(list(valores), parametros.FILTRO_ZIG)
    return cache.amostra(valores)

__all__ = ["ZigzagIncremental", "pernadas"]
