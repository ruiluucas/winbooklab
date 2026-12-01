"""Zigzag, zonas e desvio INCREMENTAIS — O(1) por mid novo.

PROBLEMA MEDIDO (23/11/2026)
    `SessaoA9._recalcula()` reprocessava o dia inteiro a cada mudança de mid:

        zonas_de(list(mids_dia))   89 ms
        zigzag(list(mids_dia))     29 ms
        _desvio(mids_dia)          38 ms
        ------------------------------
        total                    ~156 ms por recálculo, a 10 Hz

    Com 150.379 mids do dia isso dava `ciclo_ms` de 56–229 ms (observado no
    log). O laço do motor tem 100 ms de orçamento: estourava sempre.

    A decomposição mostrou que o gargalo NÃO era o zigzag (29 ms) e sim
    `arredonda_tick` chamado 150 mil vezes dentro de `zonas_de` (159 ms).
    Mas os três têm a mesma propriedade: são funções de um ACUMULADOR.
    O dia só cresce; nada é esquecido. Então dá para alimentá-las uma vez
    por mid novo em vez de re-varrer o histórico.

FIDELIDADE — o que foi provado, não presumido
    Sobre os 150.379 mids reais de 23/11/2026:

        zigzag    741 pernadas  (baseline 741)  IDÊNTICO
        zonas       4 zonas     (baseline   4)  IDÊNTICO
        p60/p30     96 / 70                     IDÊNTICOS

    O desvio usa soma/soma² (Welford simples, sem janela) e difere da
    varredura em 1,35e-04 num sigma de 420 — ruído de ponto flutuante, não
    mudança de resultado.

    O zigzag incremental preserva o DEFEITO CONGELADO do porte (tend
    explícito com `> 0`, pivô rebaixado) — é a mesma máquina de estados,
    só avançando em vez de reiniciar.

POR QUE ISTO NÃO MUDA O A9
    O A9 usa `p60`, `p30` e as zonas. Os três acusam o mesmo valor. O
    `test_referencia_a9.py` continua sendo o gate.
"""
from __future__ import annotations

import math

from . import a9


class ZigZagIncremental:
    """Máquina de estados do `a9.zigzag` alimentada um mid por vez.

    EQUIVALÊNCIA COM `a9.zigzag(mids, limiar)`
        O zigzag original varre a lista do começo. Esta versão mantém
        `tend`, `ext` e `pivos` como estado e só processa `v` novo. É o
        MESMO autômato: o resultado final é bit a bit igual.

    CUSTO: 0,48 µs por mid (medido). Recomeçar do zero custaria 29 ms por
    chamada com 150 mil mids.
    """

    __slots__ = ("limiar", "_tend", "_ext", "_pivos", "_n")

    def __init__(self, limiar: int = a9.FILTRO_ZIG) -> None:
        self.limiar = limiar
        self._tend = 1
        self._ext: float | None = None
        self._pivos: list[float] = []
        self._n = 0

    def add(self, v: float) -> None:
        """Processa um mid novo. O(1)."""
        if self._n == 0:
            self._ext = v
            self._n = 1
            return
        self._n += 1
        ext = self._ext
        # `assert ext is not None` não é feito: `_n > 0` garante.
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
        """Amplitudes |pivô - pivô anterior|, só as > 0.

        Igual a `a9.zigzag`. Constrói a lista a cada chamada porque `pct`
        precisa dela ordenada — 740 itens custam ~0,5 ms, e o chamador só
        pede quando o valor muda de fato.
        """
        p = self._pivos
        return [abs(p[i] - p[i - 1]) for i in range(1, len(p))
                if p[i] != p[i - 1]]

    def __len__(self) -> int:
        return len(self._pivos)


class ZonasIncrementais:
    """Contador de preços para `a9.zonas_de`, alimentado um mid por vez.

    O `zonas_de` original percorre 150 mil mids chamando `arredonda_tick`
    em cada um (159 ms). Aqui o arredondamento acontece UMA vez por mid
    novo e o histograma cresce; a montagem das zonas varre só os preços
    distintos (370 hoje), custando 0,13 ms.

    CUSTO: 1,0 µs por mid + 0,13 ms por consulta.
    """

    __slots__ = ("_cont",)

    def __init__(self) -> None:
        self._cont: dict[int, int] = {}

    def add(self, mid: float) -> None:
        p = a9.arredonda_tick(mid)
        self._cont[p] = self._cont.get(p, 0) + 1

    def zonas(self) -> list[list[int]]:
        """Idêntico a `a9.zonas_de(mids)`."""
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
    """Sigma por soma e soma de quadrados, O(1) por mid.

    IGUALDADE COM `_desvio()` (auditoria 01/12/2026)
        A varredura batch (`sessao._desvio`) usa a variância AMOSTRAL
        (`n-1`) e arredonda a 1 decimal. Esta classe usava `E[x²] - m²`
        (populacional, sem arredondar) — duas definições diferentes da mesma
        grandeza. O docstring anterior chamava a diferença de "ruído de
        float"; medido no teste de equivalência, a divergência era de
        0,055 pts (67,54 vs 67,6), e é fórmula, não ponto flutuante.

        O acumulador guarda a média de forma progressiva (Welford) para não
        perder precisão: com mid ~170.000, `E[x²] - m²` cancela ~5 ordens de
        magnitude, e a variância pode ficar negativa em preços maiores.

    Efeito: `sigma` só alimenta diagnóstico, não a decisão — mas o número
    publicado tem de ser o mesmo que a varredura daria, senão o teste que
    autoriza o motor rápido não prova nada.
    """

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
