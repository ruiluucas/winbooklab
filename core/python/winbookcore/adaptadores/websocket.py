from __future__ import annotations

def _servidor_base():
    from ..servidor_ws import ServidorWS
    return ServidorWS

class PublicadorWS:

    def __init__(self, provedor_estado, tratar_cmd, host: str = "0.0.0.0",
                 porta: int = 8765, servidor=None):
        base = _servidor_base()
        self._s = servidor or base(provedor_estado, tratar_cmd,
                                   host=host, porta=porta)
        self._ultimo: dict | None = None

    def publicar(self, dados: dict) -> None:
        self._ultimo = dados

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
