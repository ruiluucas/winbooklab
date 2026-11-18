"""Adaptador WebSocket: `ServidorWS` por trás de `PublicadorDeEstado`.

O SERVIDOR WS NÃO FOI REESCRITO. Push a 100 ms, envelope do contrato,
`ping`/`pong` e ack de comando continuam os mesmos (provados por
`test_pipeline.py` e pelo smoke test do app via CDP).

O que muda: ele recebe `provedor_estado` (callable) e `tratar_cmd` como antes,
mas quem os constrói é a `infra`, e o formato do dict vem de
`aplicacao/publicar_estado.montar_estado` — não mais do `main.snapshot_ws`.
"""
from __future__ import annotations


def _servidor_base():
    from ..servidor_ws import ServidorWS
    return ServidorWS


class PublicadorWS:
    """`PublicadorDeEstado` sobre o servidor WS original."""

    def __init__(self, provedor_estado, tratar_cmd, host: str = "0.0.0.0",
                 porta: int = 8765, servidor=None):
        base = _servidor_base()
        self._s = servidor or base(provedor_estado, tratar_cmd,
                                   host=host, porta=porta)
        # `publicar()` é usado pelo orquestrador quando quiser forçar um frame;
        # o push periódico continua sendo responsabilidade do servidor.
        self._ultimo: dict | None = None

    def publicar(self, dados: dict) -> None:
        self._ultimo = dados

    # A porta declara `iniciar`/`parar` síncronos; o servidor real é async.
    # A infra chama `iniciar_async`/`parar_async`; estes existem para satisfazer
    # a porta e falhar alto se alguém tentar usar o caminho errado.
    def iniciar(self) -> None:  # pragma: no cover - guarda de contrato
        raise RuntimeError("PublicadorWS.iniciar(): use iniciar_async()")

    def parar(self) -> None:  # pragma: no cover - guarda de contrato
        raise RuntimeError("PublicadorWS.parar(): use parar_async()")

    async def iniciar_async(self) -> None:
        await self._s.iniciar()

    async def parar_async(self) -> None:
        await self._s.parar()

    def estatisticas(self) -> dict:
        return self._s.stats()


__all__ = ["PublicadorWS"]
