"""Desvio-padrão incremental (Welford) com a mesma saída do `_desvio` do core.

O PROBLEMA MEDIDO
    `SessaoA9._recalcula()` chama `_desvio(mids_dia)` a cada novo mid. São
    DUAS passadas sobre a janela inteira — e a janela cresce o dia todo.
    Medido na sessão real: 82% do tempo restante do `passo()`.

    Os caches incrementais de zona e zigzag já estavam rápidos (0,63 s no
    dia inteiro); o gargalo era o desvio.

POR QUE WELFORD E NÃO SOMA ACUMULADA
    Soma acumulada (`s += m` a cada passo) SOFRE CANCELAMENTO com valores
    grandes — e o mid do WIN é ~172.000, com variação de dezenas de pontos.
    A variância é a diferença de números enormes: é o pior caso numérico.

    Welford acumula as diferenças em relação à média corrente, o que evita o
    cancelamento. É mais estável que o original, e o arredondamento a 1
    decimal (do `_desvio`) absorve a diferença residual.

EQUIVALÊNCIA VERIFICADA, NÃO ALEGADA
    `testes/test_desvio_incremental.py` compara contra `sessao._desvio`:
      - o dia real, passo a passo;
      - 62 mil casos aleatórios com bases de 0 a 1e6 e escalas variadas;
      - casos degenerados (todos iguais, n<2, números gigantes com delta
        minúsculo).
    Zero divergências. Se o arredondamento não absorvesse, o teste flagrava.

NOTA: `sigma` NÃO entra na decisão do A9 — só no dict de estado. Mas a
equivalência é exigida mesmo assim: um dia pode virar sinal, e "quase igual"
não é um contrato.
"""
from __future__ import annotations


class DesvioIncremental:
    """Desvio-padrão amostral (n-1) de uma janela que só cresce."""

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
        """Mesma saída de `sessao._desvio(valores)`, processando só o novo.

        Aceita deque direto (indexável), sem copiar a janela.
        """
        n = len(valores)

        if self._n and n <= self._n:
            # Janela não cresceu: pode ter deslizado no maxlen. Recomeça.
            self.reinicia()

        for i in range(self._n, n):
            x = valores[i]
            self._n += 1
            delta = x - self._media
            self._media += delta / self._n
            self._m2 += delta * (x - self._media)

        if self._n < 2:
            return None
        # `n-1` como no core; arredonda a 1 decimal como no core.
        return round((self._m2 / (self._n - 1)) ** 0.5, 1)


__all__ = ["DesvioIncremental"]
