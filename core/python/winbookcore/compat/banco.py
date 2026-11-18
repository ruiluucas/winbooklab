"""`winbookcore.banco` — fachada para o Gravador e o leitor de histórico.

O `Gravador` original é preservado tal como está (é comportamento provado com
duas filas, teto de buffer e DDL em savepoints). O que muda é que ele passa a
ser alcançado pela porta `RepositorioDeBook`/`RepositorioDeTrades` via
`adaptadores.postgres.GravadorPostgres`.

Este módulo existe para quem ainda importa `from winbookcore.banco import
Gravador` — inclusive `test_pipeline.py` e `test_integracao.py`.
"""
from __future__ import annotations

from ..adaptadores.postgres import GravadorPostgres, LeitorPostgres


def _banco():
    """Importa o módulo de implementação real (ainda em `winbookcore/banco.py`)."""
    from .. import banco as _b
    return _b


def __getattr__(nome):
    """Resolve `Gravador`, `dsn`, `ler_mids_do_dia`, `DDL`... no módulo real."""
    return getattr(_banco(), nome)


__all__ = ["GravadorPostgres", "LeitorPostgres"]
