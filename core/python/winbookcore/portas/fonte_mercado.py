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

    def ler_tick(self) -> Tick | None:
        """Último negócio, ou None quando não há tick novo."""
        ...


class ErroDeFonte(RuntimeError):
    """Falha de transporte/IPC com a fonte. Quem chama decide reconectar."""
