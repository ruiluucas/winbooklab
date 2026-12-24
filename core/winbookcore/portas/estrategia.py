from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

@runtime_checkable
class PortaDaEstrategia(Protocol):

    nome: str

    capacidade_execucao: bool | None

    def on_tick(self, ts: float, preco: float, volume: float,
                lado: int) -> None:
        ...

    def on_snapshot(self, snap: Any) -> None:
        ...

    def passo(self) -> dict | None:
        ...

    def estado(self) -> dict:
        ...

    def zera_dia(self) -> None:
        ...

def satisfaz(objeto: Any) -> tuple[bool, list[str]]:
    problemas: list[str] = []

    for nome in ("nome",):
        if not hasattr(objeto, nome):
            problemas.append(f"atributo ausente: {nome}")
    if not hasattr(objeto, "capacidade_execucao"):
        problemas.append("atributo ausente: capacidade_execucao")

    for nome in ("on_tick", "on_snapshot", "passo", "estado", "zera_dia"):
        if not callable(getattr(objeto, nome, None)):
            encontrado = type(getattr(objeto, nome, None)).__name__ \
                if hasattr(objeto, nome) else "ausente"
            problemas.append(
                f"método ausente ou não-chamável: {nome} (é {encontrado})")

    return (not problemas, problemas)

__all__ = ["PortaDaEstrategia", "satisfaz"]
