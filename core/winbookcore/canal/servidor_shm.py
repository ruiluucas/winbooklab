from __future__ import annotations

import asyncio
import logging
import os
import time

from .comando import CanalComando
from .shm import CanalSHM

log = logging.getLogger("core.canal")

INTERVALO_PUSH = 0.1
INTERVALO_COMANDO = 0.1

class ServidorSHM:
    ""

    def __init__(self, provedor_estado, tratar_cmd, host=None, porta=None,
                 token=""):
        self.provedor = provedor_estado
        self.tratar_cmd = tratar_cmd
        self.host = host
        self.porta = porta
        self.token = (token or "").strip()
        self.nome = os.getenv("WBL_SHM", "winbooklab")
        self.shm: CanalSHM | None = None
        self.comando: CanalComando | None = None
        self.enviados = 0
        self.erros_envio = 0
        self.ultimo_frame = 0.0
        self._tarefa_push = None
        self._tarefa_comando = None
        self._parar = asyncio.Event()

    async def iniciar(self):
        self.shm = CanalSHM(self.nome).abrir()
        self.comando = CanalComando(nome=self.nome).iniciar()
        self._tarefa_push = asyncio.create_task(self._push(), name="shm-push")
        self._tarefa_comando = asyncio.create_task(
            self._loop_comando(), name="shm-comando")
        log.info("canal SHM em /dev/shm/%s (estado) + %s.cmd (comando)",
                 self.nome, self.nome)
        return self

    async def _push(self) -> None:
        ""
        while not self._parar.is_set():
            ini = time.monotonic()
            try:
                dado = await asyncio.to_thread(self.provedor)
            except Exception:
                log.exception("provedor falhou")
                dado = None
            if dado is not None:
                self._publica(dado)
            gasto = time.monotonic() - ini
            try:
                await asyncio.wait_for(self._parar.wait(),
                                       timeout=max(0.0, INTERVALO_PUSH - gasto))
            except asyncio.TimeoutError:
                pass

    def _publica(self, dado: dict) -> None:
        try:
            from winbookcore.servidor_ws import _bytes_proto
            buf = _bytes_proto(dado)
        except Exception:
            log.exception("serializacao protobuf falhou")
            self.erros_envio += 1
            return
        self.ultimo_frame = time.time()
        if self.shm is not None and self.shm.publicar(buf):
            self.enviados += 1
        else:
            self.erros_envio += 1

    async def _loop_comando(self) -> None:
        while not self._parar.is_set():
            if self.comando is not None:
                try:
                    rsp = await asyncio.to_thread(
                        self.comando.despachar, self.tratar_cmd)
                    if rsp is not None:
                        log.info("comando %r -> ok=%s",
                                 rsp.get("cmd"), rsp.get("ok"))
                except Exception:
                    log.exception("canal de comando falhou")
            try:
                await asyncio.wait_for(self._parar.wait(),
                                       timeout=INTERVALO_COMANDO)
            except asyncio.TimeoutError:
                pass

    async def parar(self) -> None:
        self._parar.set()
        for tarefa in (self._tarefa_push, self._tarefa_comando):
            if tarefa is not None:
                tarefa.cancel()
                try:
                    await tarefa
                except (asyncio.CancelledError, Exception):
                    pass
        self._tarefa_push = self._tarefa_comando = None
        if self.comando is not None:
            self.comando.parar()
            self.comando = None
        if self.shm is not None:
            self.shm.fechar()
            self.shm = None
        log.info("canal SHM parado (enviados=%d erros=%d)",
                 self.enviados, self.erros_envio)

    def stats(self) -> dict:
        s = {"canal": "shm", "enviados": self.enviados,
             "erros_envio": self.erros_envio,
             "ultimo_frame": self.ultimo_frame}
        if self.shm is not None:
            s["shm"] = self.shm.stats()
        if self.comando is not None:
            s["comando"] = self.comando.stats()
        return s

__all__ = ["ServidorSHM"]
