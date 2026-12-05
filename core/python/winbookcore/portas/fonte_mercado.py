"""Porta `FonteDeMercado` — de onde vem book e fita.

Quem implementa: `adaptadores/mt5/` (RPyC). Quem consome: `aplicacao/coletar`.
Quem usa em teste: um dublê que devolve um `Snapshot` fixo.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..dominio.mercado import Snapshot, Tick


@runtime_checkable
class FonteDeMercado(Protocol):
    """Leitura de book e tick. Erros de transporte são `ErroDeFonte`."""

    def abrir(self) -> None:
        """Conecta e prepara a assinatura do book do símbolo."""
        ...

    def fechar(self) -> None:
        """Fecha recursos. Não levanta."""
        ...

    def ler_book(self) -> Snapshot | None:
        """Snapshot normalizado, ou None quando o book ainda não tem os 2 lados."""
        ...

    # `ler_tick()` REMOVIDO DA PORTA em 05/12/2026.
    #
    #   A porta declarava um método que só o caminho de polling usava, e esse
    #   caminho perde negócio por desenho (lê o último tick, sem buffer; o que
    #   veio entre duas chamadas some). Manter na porta é convidar uma
    #   implementação nova a ser escrita contra o modelo errado.
    #
    #   O que a porta exige agora é `ler_ticks_janela`, que devolve a JANELA e
    #   deixa a deduplicação para o `CursorFita`.


class ErroDeFonte(RuntimeError):
    """Falha de transporte/IPC com a fonte. Quem chama decide reconectar."""
