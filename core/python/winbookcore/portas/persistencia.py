"""Portas de persistência — o arquivo morto.

Decisão de arquitetura (ver docs/DECISOES.md, ADR-0002): o banco é ARQUIVO,
não barramento. Nada no caminho de decisão espera por estas portas.

São duas portas, com políticas de falha opostas — e isso é deliberado:

    RepositorioDeBook   perder amostra de arquivo É aceitável (descarta o antigo)
    RepositorioDeTrades perder linha de ordem executada NÃO é aceitável (sem descarte)
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..dominio.mercado import AgregadoSegundo, Snapshot, Tick


@runtime_checkable
class RepositorioDeBook(Protocol):
    """Grava book/tick/agregado em lote. Nunca bloqueia o produtor."""

    def gravar_book(self, snap: Snapshot, symbol: str | None = None) -> None: ...

    def gravar_tick(self, tick: Tick) -> None: ...

    def gravar_agregado(self, agregado: AgregadoSegundo) -> None: ...

    def iniciar(self) -> None: ...

    def parar(self) -> None: ...

    def estatisticas(self) -> dict: ...


@runtime_checkable
class RepositorioDeTrades(Protocol):
    """Grava eventos de decisão. Sem teto: ordem executada não se descarta."""

    def gravar_evento(self, evento: dict) -> None: ...


@runtime_checkable
class LeitorDeHistorico(Protocol):
    """Select único no start, para o zigzag ter base. FORA do loop de decisão."""

    def mids_do_dia(self, symbol: str, limite: int = 200_000) -> list[float]: ...


@runtime_checkable
class PersistenciaDeCobertura(Protocol):
    """Onde a captura PAROU, para sobreviver ao processo (05/12/2026).

    Separado de `RepositorioDeBook` de propósito: gravar a cobertura é uma
    escrita de ponteiro, não de dado de mercado. Numa transação com um lote
    de tick, uma falha no UPSERT derrubaria o lote; aqui, perder a escrita só
    custa pedir de novo ao MT5 no próximo boot.
    """

    def ler_cobertura(self, symbol: str) -> int | None:
        """Epoch S do último segundo coberto. `None` = não há registro."""
        ...

    def gravar_cobertura(self, symbol: str, ultimo_s: int) -> None: ...
