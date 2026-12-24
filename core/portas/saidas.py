from __future__ import annotations

from typing import Callable, Protocol, runtime_checkable

from ..dominio.mercado import ResultadoOrdem

@runtime_checkable
class ExecutorDeOrdem(Protocol):

    def enviar(self, etapa: str, direcao: int, volume: float,
               preco: float, symbol: str,
               ident: str | None = None) -> ResultadoOrdem: ...

@runtime_checkable
class PublicadorDeEstado(Protocol):

    def iniciar(self) -> None: ...

    def parar(self) -> None: ...

    def publicar(self, dados: dict) -> None: ...

Relogio = Callable[[], float]
