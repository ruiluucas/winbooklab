from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..dominio.mercado import Snapshot, Tick

@runtime_checkable
class FonteDeMercado(Protocol):

    def abrir(self) -> None:
        ...

    def fechar(self) -> None:
        ...

    def ler_book(self) -> Snapshot | None:
        ...

class ErroDeFonte(RuntimeError):
    pass
