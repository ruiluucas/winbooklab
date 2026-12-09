"""Adaptador: qualquer implementação da porta vira algo que o coletor chama.

POR QUE UM ADAPTADOR E NÃO UMA REESCRITA (FASE 0, 09/12/2026)
    `ColetarSnapshot` chama a interface LEGADA (`empurra_tick`,
    `empurra_snapshot`, `repoe_agressao`) em 4 pontos. Reescrever esses
    pontos de uma vez, com a `SessaoA9` em produção, é trocar a fiação
    inteira num passo — exatamente o que a `EstrategiaNula` mostrou ser
    perigoso (3 quedas de boot).

    O adaptador inverte a dependência SEM tocar no caminho existente:
    a captura ganha um objeto que fala a interface legada e delega para a
    PORTA. As duas convivem, e a migração pode ser incremental.

O QUE ELE NÃO FAZ
    Não traduz estado. `empurra_tick(ts, lado, volume)` → `on_tick(...)` é
    uma tradução de ASSINATURA, não de semântica. Quem quiser os campos
    internos da `SessaoA9` continua acessando a `SessaoA9`.

REGRA QUE ELE TORNA VERDADEIRA
    O host nunca lê nem escreve campo da estratégia. Ele chama
    `on_tick`/`on_snapshot` (dado) e `passo()` (decisão) — e nada mais.
"""
from __future__ import annotations

from typing import Any

from winbookcore.portas.estrategia import PortaDaEstrategia, satisfaz


class AdaptadorParaColetor:
    """Fala a interface legada do coletor delegando para uma porta."""

    def __init__(self, porta: PortaDaEstrategia) -> None:
        ok, problemas = satisfaz(porta)
        if not ok:
            # Falhar no boot com a LISTA do que falta. Um `isinstance` seco
            # manda o operador adivinhar; aqui ele lê o nome e o tipo.
            raise TypeError(
                "objeto não satisfaz PortaDaEstrategia:\n  - "
                + "\n  - ".join(problemas))
        self._porta = porta
        self.nome = porta.nome
        self.capacidade_execucao = porta.capacidade_execucao

    # ---------------------------------------------------- interface legada
    def empurra_tick(self, ts: float, lado: int, volume: float = 0.0) -> None:
        """Legado: `(ts, lado, volume)`. A porta usa `(ts, preco, volume, lado)`.

        O `preco` vem do próprio estado da estratégia quando ela o mantém;
        aqui passa 0.0 de propósito — inventar preço seria pior que dizer
        que este caminho não o carrega.
        """
        self._porta.on_tick(ts, 0.0, volume, lado)

    def empurra_snapshot(self, snap: Any, ts: float | None = None) -> None:
        self._porta.on_snapshot(snap)

    def zera_dia(self) -> None:
        self._porta.zera_dia()

    def repoe_agressao(self) -> None:
        """Legado: sem equivalente na porta. Método existe para não quebrar
        o chamador; a decisão de repor pertence à estratégia."""
        return None

    # ------------------------------------------------------------- decisão
    def passo(self) -> dict | None:
        return self._porta.passo()

    def estado(self) -> dict:
        return self._porta.estado()


__all__ = ["AdaptadorParaColetor"]
