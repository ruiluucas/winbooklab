"""Zonas incrementais — mesma saída, custo por chamada O(preços distintos).

O PROBLEMA MEDIDO (18/11/2026)
    `zonas_de` era o MAIOR gargalo, não o zigzag:

        zigzag  (20 mil mids, janela crescente):  13,0 s
        zonas_de(idem):                           47,1 s   (+261%)

    `_recalcula()` chama `zonas_de(list(mids_dia))` a cada novo mid,
    remontando o dicionário de contagens da janela inteira. A janela cresce o
    dia todo -> quadrático, e 3,6x mais caro que o zigzag.

POR QUE É EQUIVALENTE POR CONSTRUÇÃO
    `zonas_de` tem duas etapas:
      1. contar quantas vezes cada preço (arredondado ao tick) aparece;
      2. varrer esses preços e agrupar os "fortes".

    A etapa 2 depende SÓ do dicionário de contagens — não da ordem, não da
    lista. E o dicionário pode ser mantido incrementalmente: cada mid novo
    incrementa UMA chave.

    Então: mantendo o contador, a etapa 2 roda sobre exatamente o mesmo
    dicionário que `zonas_de` construiria. Mesmas chaves, mesmos valores,
    mesmo resultado.

    A etapa 2 é O(preços distintos), que no WIN é da ordem de centenas — não
    dezenas de milhares. Por isso o custo por chamada cai de O(n) para quase
    constantes.

A SEMÂNTICA DOCUMENTADA DO ORIGINAL É PRESERVADA
    As duas esquisitices de `zonas_de` (média incluindo todos os preços;
    zona sem teto de largura) continuam idênticas — são o A9 medido.

    Testado em `testes/test_zonas_incremental.py` com igualdade EXATA.
"""
from __future__ import annotations

from .dominio_compat import a9 as a9_core
from .dominio_compat import parametros

TICK = parametros.TICK


class ZonasIncrementais:
    """Cache do dicionário de contagens entre chamadas consecutivas."""

    def __init__(self):
        self.reinicia()

    def reinicia(self) -> None:
        self._n = 0
        self._cont: dict[int, int] = {}

    def amostra(self, valores) -> list[list[float]]:
        """Zonas da janela `valores`. Só processa o sufixo novo.

        `valores` pode ser o deque direto: NÃO convertemos para lista. Copiar
        a janela inteira a cada chamada reintroduzia o custo O(n) por passo
        que este módulo existe para eliminar (medido: 3,25 -> 7,28 ms por
        chamada conforme a janela crescia, mesmo com o cache rápido).
        """
        n = len(valores)

        # Mesma regra do ZigzagIncremental: tamanho não crescendo = a janela
        # pode ter deslizado (maxlen cheio). Recomeça.
        if self._n and n <= self._n:
            self.reinicia()

        for i in range(self._n, n):
            p = a9_core.arredonda_tick(valores[i])
            self._cont[p] = self._cont.get(p, 0) + 1
        self._n = n

        return self._agrupa()

    # A etapa 2 é CÓPIA do `zonas_de` do core, operando sobre o contador.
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
