from __future__ import annotations

class DesvioIncremental:

    def __init__(self):
        self.reinicia()

    def reinicia(self) -> None:
        self._n = 0
        self._media = 0.0
        self._m2 = 0.0

    @property
    def n(self) -> int:
        return self._n

    def amostra(self, valores) -> float | None:
        n = len(valores)

        if self._n and n <= self._n:
            self.reinicia()

        for i in range(self._n, n):
            x = valores[i]
            self._n += 1
            delta = x - self._media
            self._media += delta / self._n
            self._m2 += delta * (x - self._media)

        if self._n < 2:
            return None
        return round((self._m2 / (self._n - 1)) ** 0.5, 1)

__all__ = ["DesvioIncremental"]
