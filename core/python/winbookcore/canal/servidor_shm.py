"""Canal core -> app por memória compartilhada. SUBSTITUI o TCP.

O QUE MUDOU (10/12/2026)

    Antes o core publicava em DUAS rotas (`WBL_CANAL` default `tcp`):
    o socket 8766 e o arquivo em /dev/shm. O app tentava SHM, caía no TCP
    quando o arquivo não existia, e o usuário via `connection refused` no
    log de um canal que nunca era a resposta — o core estava parado.

    Agora há UMA rota de estado: o arquivo em /dev/shm. E uma de comando:
    `canal/comando.py`. Nenhum socket abre, nenhum aceita conexão, e
    "core parado" ficou legível no log do app (`shm indisponivel: arquivo
    ausente`), que é o que de fato aconteceu.

O QUE NÃO EXISTE MAIS AQUI

    `_aceitar`, `_autenticar`, `_ler`, `_comando`, `Conexao`, `enfileirar`,
    handshake `b"T"` e o token. Não são código morto mantido por preguiça:
    o app não abre socket, então nada os chamaria. Quem precisa deles se
    o WebSocket antigo voltar (`WBL_CANAL=ws`) — e aí ele é o
    `servidor_ws.py`, que continua existindo e NÃO tem nada a ver com este.

CONTRATO COM O APP

    1. O core escreve `Envelope` protobuf (tipo ESTADO) no anel de slots.
    2. O app faz polling de 5 ms no cabeçalho e lê o último `seq`.
    3. Comando: o app publica JSON em `<nome>.cmd`; o core lê no mesmo laço
       assíncrono do push e responde em `<nome>.rsp`.
    4. Sem histórico: se o core reinicia, o arquivo é recriado e a `seq`
       volta a 1. O app detecta `seq < ultimaSeq` e recomeça — ver
       `cliente-shm.ts`.

CUSTO DE UM PUSH

    Serializar o protobuf UMA vez (é o que já se fazia) + 3 `pwrite` em
    /dev/shm. Medido no próprio `CanalSHM`: o arquivo fica em RAM, então
    `pwrite` é cópia de memória. Nenhum `await` de socket, nenhuma
    backpressure de cliente lento — o que mais custava no caminho antigo.

NOME DO ARQUIVO

    `WBL_SHM`, default `winbooklab`. O app lê a MESMA variável
    (`leitor-shm.js`). Mudar num lado só faz o app ver "arquivo ausente" —
    e é o modo de falha correto, não um silêncio.
"""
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
    """Publica o estado em /dev/shm e consome o canal de comando."""

    def __init__(self, provedor_estado, tratar_cmd, host=None, porta=None,
                 token=""):
        self.provedor = provedor_estado
        self.tratar_cmd = tratar_cmd
        #: aceitos e IGNORADOS: a assinatura é herdada do `PublicadorWS`, e
        #: host/porta não significam nada quando não há socket. Mantidos para
        #: o wiring não precisar saber qual canal está ligado.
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
        """Serializa uma vez e publica. Sem cliente nenhum no caminho."""
        while not self._parar.is_set():
            ini = time.monotonic()
            try:
                dado = await asyncio.to_thread(self.provedor)
            except Exception:  # noqa: BLE001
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
        except Exception:  # noqa: BLE001
            log.exception("serializacao protobuf falhou")
            self.erros_envio += 1
            return
        self.ultimo_frame = time.time()
        if self.shm is not None and self.shm.publicar(buf):
            self.enviados += 1
        else:
            self.erros_envio += 1

    async def _loop_comando(self) -> None:
        """Polling do canal de comando, no MESMO laço do push.

        `to_thread` porque `tratar_cmd` é bloqueante (RPC com o executor,
        leitura do banco). Um comando lento atrasa o próximo, não o push.
        """
        while not self._parar.is_set():
            if self.comando is not None:
                try:
                    rsp = await asyncio.to_thread(
                        self.comando.despachar, self.tratar_cmd)
                    if rsp is not None:
                        log.info("comando %r -> ok=%s",
                                 rsp.get("cmd"), rsp.get("ok"))
                except Exception:  # noqa: BLE001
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
                except (asyncio.CancelledError, Exception):  # noqa: BLE001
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
