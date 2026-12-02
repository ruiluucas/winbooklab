"""Portas de execução de ordem e de publicação de estado.

AVISO DE SEGURANÇA — `ExecutorDeOrdem`
    Implementar esta porta NÃO autoriza enviar ordem. O envio real exige
    DOIS cadeados, checados fora do domínio (ver ADR-0004):
        1. modo `real` confirmado com a palavra CONFIRMO (autorização);
        2. `MT5_ALLOW_TRADING=1` no ambiente do container (capacidade).
    O domínio só sabe "deveria entrar em +1 @ preço". Ele não sabe se pode.
"""
from __future__ import annotations

from typing import Callable, Protocol, runtime_checkable

from ..dominio.mercado import ResultadoOrdem


@runtime_checkable
class ExecutorDeOrdem(Protocol):
    """Manda ordem de verdade. Nunca levanta: falha vira `ResultadoOrdem(ok=False)`."""

    def enviar(self, etapa: str, direcao: int, volume: float,
               preco: float, symbol: str,
               ident: str | None = None) -> ResultadoOrdem: ...


@runtime_checkable
class PublicadorDeEstado(Protocol):
    """Empurra o estado para o app. Recebe um dict já pronto para JSON.

    `contrato_estado` é a única coisa que a aplicação entrega; o adaptador só
    serializa e transmite. Assim o formato do WS não vaza para a regra.
    """

    def iniciar(self) -> None: ...

    def parar(self) -> None: ...

    def publicar(self, dados: dict) -> None: ...


# Assinatura do relógio injetável: permite testar janelas de 30 s sem dormir.
Relogio = Callable[[], float]
