from __future__ import annotations

import os


def _servidor_base():
    """Servidor do canal core -> app.

    `WBL_CANAL=tcp` (padrao) usa raw TCP; `ws` mantem o WebSocket antigo,
    util no vite dev/preview onde nao existe a ponte `window.tcp` do preload.
    """
    if os.getenv("WBL_CANAL", "tcp").strip().lower() == "ws":
        from ..servidor_ws import ServidorWS
        return ServidorWS
    from ..canal.servidor_tcp import ServidorTCP
    return ServidorTCP

class PublicadorWS:

    def __init__(self, provedor_estado, tratar_cmd, host: str = "0.0.0.0",
                 porta: int = 8765, servidor=None):
        base = _servidor_base()
        if base.__name__ == "ServidorTCP":
            porta = int(os.getenv("WBL_TCP_PORT", "8766"))
        self._s = servidor or base(provedor_estado, tratar_cmd,
                                   host=host, porta=porta)
        self._ultimo: dict | None = None
        self.token = os.getenv("WBL_WS_TOKEN", "")
        if hasattr(self._s, "token"):
            self._s.token = self.token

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
