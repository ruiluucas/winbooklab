from __future__ import annotations

from typing import Protocol

from .intencao import Intencao

class PortaDiarioIntencoes(Protocol):

    def registrar(self, it: Intencao) -> None:
        ...

    def atualizar(self, it: Intencao) -> None:
        ...

    def pendentes(self) -> list[Intencao]:
        ...
