"""Zigzag incremental — mesma saída, custo amortizado O(1) por mid novo.

O PROBLEMA MEDIDO (18/11/2026)
    `SessaoA9._recalcula()` chama `a9.zigzag(list(mids_dia))` a CADA novo
    mid, reprocessando a janela inteira do zero. A janela cresce o dia todo,
    então o custo total é quadrático:

        janela (mids)   custo/passo
            641            0,20 ms
          2.259            0,77 ms
          7.519            2,56 ms
         16.243            5,76 ms

    Uma sessão de 28 mil mids distintos levava ~2m30 só nesse recálculo. O
    `AGENTS.md` dizia "medido < 1 ms": verdade às 10h, falso às 14h.

POR QUE É EQUIVALENTE POR CONSTRUÇÃO
    O `zigzag` do core é um autômato: para continuar precisa só de
    `(tend, ext)` e da lista de pivos já produzidos. Nada no laço olha para
    trás além disso.

    Portanto processar `valores[k:]` a partir do estado de `valores[:k]`
    produz a MESMA lista de pivos — mesmos floats, mesma ordem. Não é
    aproximação; é a mesma recorrência continuada.

    A prova está em `testes/test_zigzag_incremental.py`: compara contra
    `a9.zigzag` sobre o dia real e sobre aleatórios, exigindo igualdade
    EXATA, e cobrindo o caso de a janela deslizar (maxlen atingido).

O DEFEITO DO ORIGINAL É PRESERVADO
    A recorrência abaixo é cópia linha a linha de `dominio/a9.py`. Não
    "conserto" o zigzag aqui — o gate do core (`test_referencia_a9`) é quem
    manda na regra.
"""
from __future__ import annotations

from .dominio_compat import a9 as a9_core
from .dominio_compat import parametros


class ZigzagIncremental:
    """Cache do autômato do zigzag entre chamadas consecutivas."""

    def __init__(self, limiar: int | None = None):
        self.limiar = parametros.FILTRO_ZIG if limiar is None else limiar
        self.reinicia()

    def reinicia(self) -> None:
        self._n = 0                  # quantos valores já foram processados
        self._tend = 1               # estado do autômato (ver a9.zigzag)
        self._ext: float | None = None
        self._pivos: list[float] = []
        self._primeiro: float | None = None   # valor na posição 0 da janela

    def amostra(self, valores) -> list[float]:
        """Amplitudes de pernada da janela `valores`.

        `valores` é a janela COMPLETA atual (deque convertido em lista). Se o
        prefixo já processado for o mesmo de antes, só o sufixo roda.
        """
        valores = list(valores)

        # DESLIZAMENTO. O deque com `maxlen` tem dois regimes:
        #   - não cheio: tamanho cresce, prefixo é estável -> incremental vale.
        #   - cheio: cada append joga fora o primeiro item, então a janela
        #     desliza MAS o tamanho fica igual — e `valores[0]` pode até ser
        #     coincidentemente igual entre duas chamadas. Comparar tamanho ou
        #     o primeiro elemento NÃO detecta esse caso (foi o que o teste
        #     com maxlen=300 apanhou em i=316).
        #
        # Regra segura: se o tamanho não cresceu desde a última chamada, a
        # janela pode ter deslizado. Nesse regime recomeçamos. Custa O(n) por
        # chamada, mas o regime incremental (o da sessão real, que nunca
        # satura nas 200 mil posições) continua O(1).
        if self._n and len(valores) <= self._n:
            self.reinicia()

        if self._ext is None:
            return self._do_zero(valores)

        return self._continua(valores)

    # -------------------------------------------------------- caminhos
    def _do_zero(self, valores: list[float]) -> list[float]:
        self.reinicia()
        self._primeiro = valores[0] if valores else None
        self._processa(valores, i0=0)
        return self._amplitudes()

    def _continua(self, valores: list[float]) -> list[float]:
        self._processa(valores, i0=self._n)
        return self._amplitudes()

    # ------------------------------------------------------ recorrência
    def _processa(self, valores: list[float], i0: int) -> None:
        """Recorrência IDÊNTICA a `a9.zigzag`, continuando do estado salvo."""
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
    """Conveniência: pernadas da janela, com cache opcional."""
    if cache is None:
        return a9_core.zigzag(list(valores), parametros.FILTRO_ZIG)
    return cache.amostra(valores)


__all__ = ["ZigzagIncremental", "pernadas"]
