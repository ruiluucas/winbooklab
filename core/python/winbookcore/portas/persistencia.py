from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..dominio.mercado import AgregadoSegundo, Snapshot, Tick

@runtime_checkable
class RepositorioDeBook(Protocol):

    def gravar_book(self, snap: Snapshot, symbol: str | None = None) -> None: ...

    def gravar_tick(self, tick: Tick) -> None: ...

    def gravar_agregado(self, agregado: AgregadoSegundo) -> None: ...

    def iniciar(self) -> None: ...

    def parar(self) -> None: ...

    def estatisticas(self) -> dict: ...

@runtime_checkable
class RepositorioDeTrades(Protocol):

    def gravar_evento(self, evento: dict) -> None: ...

@runtime_checkable
class LeitorDeHistorico(Protocol):

    def mids_do_dia(self, symbol: str, limite: int = 200_000) -> list[float]: ...

@runtime_checkable
class PersistenciaDeCobertura(Protocol):

    def ler_cobertura(self, symbol: str) -> int | None:
        ...

    def gravar_cobertura(self, symbol: str, ultimo_s: int) -> None: ...
