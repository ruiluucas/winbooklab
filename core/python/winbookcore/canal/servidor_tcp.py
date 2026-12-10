"""Servidor TCP: substitui o WebSocket no canal core -> app."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time

from .formato import (TIPO_ACK, TIPO_ERRO, TIPO_ESTADO, TIPO_HELLO, TIPO_PONG,
                      empacotar)

log = logging.getLogger("core.tcp")

VERSAO_MIN = 1
VERSAO_MAX = 1
INTERVALO_PUSH = 0.1


class Conexao:
    """Um cliente TCP. Escreve sempre pela queue, nunca direto no writer."""

    __slots__ = ("reader", "writer", "fila", "viva", "peer")

    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self.fila: asyncio.Queue[bytes] = asyncio.Queue(maxsize=64)
        self.viva = True
        try:
            self.peer = writer.get_extra_info("peername")
        except Exception:  # noqa: BLE001
            self.peer = None

    def enfileirar(self, tipo: int, corpo: bytes) -> bool:
        """Enfileira sem bloquear. Devolve False se a fila estourou."""
        if not self.viva:
            return False
        try:
            self.fila.put_nowait(empacotar(tipo, corpo))
            return True
        except asyncio.QueueFull:
            return False

    async def escritor(self) -> None:
        try:
            while self.viva:
                frame = await self.fila.get()
                if not self.viva or not frame:
                    break
                self.writer.write(frame)
                await self.writer.drain()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            self.viva = False

    def fechar(self) -> None:
        self.viva = False
        # Acorda o escritor que está esperando na fila; sem isto ele fica
        # pendente no gather do asyncio e segura o shutdown do loop.
        try:
            self.fila.put_nowait(b"")
        except Exception:  # noqa: BLE001
            pass
        try:
            self.writer.close()
        except Exception:  # noqa: BLE001
            pass


class ServidorTCP:
    def __init__(self, provedor_estado, tratar_cmd, host="127.0.0.1",
                 porta=8766, token=""):
        self.provedor = provedor_estado
        self.tratar_cmd = tratar_cmd
        self.host = host
        self.porta = porta
        self.token = (token or "").strip()
        self.clientes: set[Conexao] = set()
        self.shm = None          # CanalSHM, ligado quando WBL_CANAL inclui shm
        self.canais = {c.strip() for c in
                       os.getenv("WBL_CANAL", "tcp").split(",") if c.strip()}
        self.enviados = 0
        self.erros_envio = 0
        self.ultimo_frame = 0.0
        self._servidor = None
        self._tarefa_push = None
        self._tarefa_aceita_tarefa = None
        self._parar = asyncio.Event()

    async def iniciar(self):
        if "shm" in self.canais:
            from .shm import CanalSHM
            self.shm = CanalSHM(os.getenv("WBL_SHM", "winbooklab")).abrir()
        self._servidor = await asyncio.start_server(
            self._aceitar, self.host, self.porta)
        self._tarefa_push = asyncio.create_task(self._push(), name="tcp-push")
        log.info("TCP em tcp://%s:%d", self.host, self.porta)
        return self

    async def _aceitar(self, reader, writer) -> None:
        conn = Conexao(reader, writer)
        try:
            if not await self._autenticar(conn):
                conn.fechar()
                return
            self.clientes.add(conn)
            log.info("cliente tcp conectado %s (%d total)",
                     conn.peer, len(self.clientes))
            conn.enfileirar(TIPO_HELLO, json.dumps({
                "versao_min": VERSAO_MIN, "versao_max": VERSAO_MAX,
                "encoding": "protobuf",
            }).encode())

            tarefa_escrita = asyncio.create_task(conn.escritor())
            # primeiro frame de estado ja com o codec certo
            dado = self.provedor()
            if dado is not None:
                self._manda_estado(conn, dado)

            await self._ler(conn)
            tarefa_escrita.cancel()
        except (ConnectionError, asyncio.CancelledError):
            pass
        except Exception:  # noqa: BLE001
            log.exception("falha na conexao tcp")
        finally:
            self.clientes.discard(conn)
            conn.fechar()
            log.info("cliente tcp saiu (%d total)", len(self.clientes))

    async def _autenticar(self, conn: Conexao) -> bool:
        """O cliente manda b'T' e depois o token, linha a linha."""
        if not self.token:
            return True
        try:
            pedido = await asyncio.wait_for(conn.reader.readexactly(1), timeout=5)
            if pedido != b"T":
                log.warning("tcp: primeiro byte inesperado %r de %s", pedido, conn.peer)
                return False
            enviado = await asyncio.wait_for(conn.reader.readline(), timeout=5)
            if enviado.strip().decode() != self.token:
                log.warning("tcp: token invalido de %s", conn.peer)
                return False
            return True
        except (asyncio.TimeoutError, asyncio.IncompleteReadError):
            log.warning("tcp: handshake incompleto de %s", conn.peer)
            return False

    async def _ler(self, conn: Conexao) -> None:
        from .formato import desempacotar
        buf = bytearray()
        while conn.viva:
            dado = await asyncio.wait_for(conn.reader.read(65536), timeout=60)
            if not dado:
                return
            buf.extend(dado)
            frames, buf = desempacotar(buf)
            for tipo, corpo in frames:
                if tipo != TIPO_ESTADO:      # app -> core e JSON de comando
                    await self._comando(conn, corpo)

    def _manda_estado(self, conn: Conexao, dado: dict) -> None:
        try:
            from winbookcore.servidor_ws import _bytes_proto
            buf = _bytes_proto(dado)
        except Exception:  # noqa: BLE001
            log.exception("serializacao protobuf falhou")
            self._manda_json(conn, TIPO_ERRO, {"tipo": "erro", "msg": "serializacao"})
            return
        if conn.enfileirar(TIPO_ESTADO, buf):
            self.enviados += 1
        else:
            self.erros_envio += 1

    def _manda_json(self, conn: Conexao, tipo: int, obj) -> None:
        if conn.enfileirar(tipo, json.dumps(obj, default=str).encode()):
            self.enviados += 1
        else:
            self.erros_envio += 1

    async def _comando(self, conn: Conexao, corpo: bytes) -> None:
        try:
            msg = json.loads(corpo)
        except (ValueError, TypeError):
            self._manda_json(conn, TIPO_ERRO, {"tipo": "erro", "msg": "json invalido"})
            return
        if not isinstance(msg, dict):
            self._manda_json(conn, TIPO_ERRO, {"tipo": "erro", "msg": "comando invalido"})
            return
        cmd = str(msg.get("cmd", "")).lower()
        if cmd == "ping":
            self._manda_json(conn, TIPO_PONG, {"tipo": "pong", "ts": time.time()})
            return
        try:
            r = await asyncio.to_thread(self.tratar_cmd, msg)
        except Exception as e:  # noqa: BLE001
            log.exception("comando falhou: %s", msg)
            r = {"ok": False, "msg": f"erro: {str(e)[:120]}"}
        self._manda_json(conn, TIPO_ACK, {"tipo": "ack", "cmd": cmd, **(r or {})})

    async def _push(self) -> None:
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
        """Serializa uma vez e entrega a todos os canais ligados.

        A SHM nao depende de ter cliente TCP: antes o push so rodava com
        cliente conectado, entao um app que so lesse a SHM nunca receberia
        nada.
        """
        try:
            from winbookcore.servidor_ws import _bytes_proto
            buf = _bytes_proto(dado)
        except Exception:  # noqa: BLE001
            log.exception("serializacao protobuf falhou")
            for conn in list(self.clientes):
                self._manda_json(conn, TIPO_ERRO, {"tipo": "erro", "msg": "serializacao"})
            return

        self.ultimo_frame = time.time()

        if self.shm is not None:
            self.shm.publicar(buf)

        for conn in list(self.clientes):
            if conn.enfileirar(TIPO_ESTADO, buf):
                self.enviados += 1
            else:
                self.erros_envio += 1

    async def parar(self) -> None:
        self._parar.set()
        if self._tarefa_push is not None:
            self._tarefa_push.cancel()
            try:
                await self._tarefa_push
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._tarefa_push = None
        for conn in list(self.clientes):
            conn.fechar()
        self.clientes.clear()
        if self._servidor is not None:
            self._servidor.close()
            try:
                await self._servidor.wait_closed()
            except Exception:  # noqa: BLE001
                pass
            self._servidor = None
        if self.shm is not None:
            self.shm.fechar()
            self.shm = None
        log.info("canal parado (enviados=%d erros=%d)", self.enviados, self.erros_envio)

    def stats(self) -> dict:
        s = {"clientes": len(self.clientes), "enviados": self.enviados,
             "erros_envio": self.erros_envio, "ultimo_frame": self.ultimo_frame}
        if self.shm is not None:
            s["shm"] = self.shm.stats()
        return s
