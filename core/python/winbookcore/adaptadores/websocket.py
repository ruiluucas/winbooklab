from __future__ import annotations

import os


def _servidor_base():
    """Servidor do canal core -> app.

    DOIS canais, e a escolha é de ambiente (`WBL_CANAL`):

        `shm` (DEFAULT)  arquivo em /dev/shm, sem socket. O app lê por
                         polling e manda comando por `<nome>.cmd`.
        `ws`             WebSocket antigo (picows), útil só no vite
                         dev/preview, onde não existe a ponte do preload.

    O `tcp` SAIU em 10/12/2026: o app nunca precisou de socket — o renderer
    lê pelo preload, e a SHM já entregava o mesmo frame. Manter o socket
    ligado por default fazia o log do app mostrar `connection refused` de um
    canal que não era a resposta.
    """
    canais = {c.strip().lower() for c in os.getenv("WBL_CANAL", "shm").split(",")}
    if canais & {"ws", "websocket"}:
        from ..servidor_ws import ServidorWS
        return ServidorWS
    from ..canal.servidor_shm import ServidorSHM
    return ServidorSHM


class PublicadorWS:
    """Fachada do canal. O nome vem do tempo do WebSocket e fica: o wiring
    e os testes o procuram por ele, e renomear não muda comportamento."""

    def __init__(self, provedor_estado, tratar_cmd, host: str = "0.0.0.0",
                 porta: int = 8765, servidor=None):
        base = _servidor_base()
        self.canal = "ws" if base.__name__ == "ServidorWS" else "shm"
        if self.canal == "ws":
            porta = int(os.getenv("WBL_TCP_PORT", "8765"))
            self._s = servidor or base(provedor_estado, tratar_cmd,
                                       host=host, porta=porta)
        else:
            # sem host/porta: a assinatura só existe para não obrigar o
            # wiring a saber qual canal está ligado
            self._s = servidor or base(provedor_estado, tratar_cmd)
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
