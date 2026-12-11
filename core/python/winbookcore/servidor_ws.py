from __future__ import annotations

import asyncio
import json
import logging
import itertools
import os
import time

from picows import (
    WSCloseCode,
    WSFrame,
    WSListener,
    WSMsgType,
    ws_create_server,
)

from .dominio.parametros import CONFIRMACAO_REAL
from .politica_ws import avalia_handshake

log = logging.getLogger("core.ws")
logging.getLogger("asyncio").setLevel(logging.WARNING)
logging.getLogger("picows").setLevel(logging.WARNING)

HOST = os.getenv("WBL_WS_HOST", "127.0.0.1")
PORTA = int(os.getenv("WBL_WS_PORT_CONTAINER", "8765"))
INTERVALO_PUSH = 0.1
MAX_CLIENTE_MB = int(os.getenv("WBL_WS_MAX_MSG", "4"))

def envelope_estado(dados):
    return json.dumps({"tipo": "estado", "dados": dados},
                      separators=(",", ":"), default=_json_default)

def _json_default(o):
    if hasattr(o, "isoformat"):
        return o.isoformat()
    return float(o)

_SEQ = itertools.count(1)
CODECS = ("json", "protobuf")

def _codec_do_caminho(caminho) -> str:
    if not caminho or "codec=protobuf" not in str(caminho):
        return "json"
    return "protobuf"

def _bytes_proto(dados: dict) -> bytes:
    from winbookcore.proto_gerado.ponte_proto import bytes_de_estado
    return bytes_de_estado(dados, next(_SEQ), time.time_ns())

def _para_bytes(obj) -> bytes:
    if isinstance(obj, bytes):
        return obj
    if isinstance(obj, str):
        return obj.encode("utf-8")
    return json.dumps(obj, separators=(",", ":"),
                      default=_json_default).encode("utf-8")

class _Cliente(WSListener):

    def __init__(self, servidor: "ServidorWS"):
        self.servidor = servidor
        self.peer = None
        self.codec = "json"

    def on_ws_connected(self, transport):
        try:
            self.peer = transport.underlying_transport.get_extra_info("peername")
        except Exception:  # noqa: BLE001 — log nunca derruba conexão
            self.peer = None
        self.servidor.clientes.add(transport)
        if self.codec == "protobuf":
            self.servidor._proto.add(transport)
        log.info("cliente conectado %s codec=%s (%d total)",
                 self.peer, self.codec, len(self.servidor.clientes))
        self.servidor._manda_estado(transport)

    def on_ws_frame(self, transport, frame: WSFrame):
        if frame.msg_type == WSMsgType.CLOSE:
            transport.disconnect()
            return
        if frame.msg_type == WSMsgType.PING:
            return
        if frame.msg_type != WSMsgType.TEXT:
            return
        bruto = frame.get_payload_as_utf8_text()
        asyncio.create_task(self.servidor._comando(transport, bruto))

    def on_ws_disconnected(self, transport):
        self.servidor.clientes.discard(transport)
        self.servidor._proto.discard(transport)
        log.info("cliente saiu %s (%d total)",
                 self.peer, len(self.servidor.clientes))

class ServidorWS:

    def __init__(self, provedor_estado, tratar_cmd, host=HOST, porta=PORTA):
        self.provedor = provedor_estado
        self.tratar_cmd = tratar_cmd
        self.host = host
        self.porta = porta
        self.clientes: set = set()
        self._proto: set = set()
        self.enviados = 0
        self.erros_envio = 0
        self.ultimo_frame = 0
        self._servidor = None
        self._tarefa_push = None
        self._parar = asyncio.Event()

    def _manda_estado(self, transport) -> None:
        try:
            dado = self.provedor()
        except Exception:  # noqa: BLE001
            log.exception("provedor de estado falhou")
            return
        # O PRIMEIRO frame tem de respeitar o codec pedido. Antes mandava
        # sempre TEXT+JSON: o cliente protobuf recebia um JSON, e a partir
        # do 2o frame recebia binario -- o app fazia JSON.parse em bytes e
        # registrava "frame ilegivel do core" a cada push.
        if transport in self._proto:
            self._manda_frame_proto(dado, [transport])
            return
        self._manda_raw(transport, {"tipo": "estado", "dados": dado})

    def _manda_raw(self, transport, obj) -> None:
        try:
            transport.send(WSMsgType.TEXT, _para_bytes(obj))
        except Exception:  # noqa: BLE001
            self.erros_envio += 1

    def _distribui(self, dados: dict) -> None:
        json_ts = [t for t in self.clientes if t not in self._proto]
        proto_ts = [t for t in self.clientes if t in self._proto]
        if json_ts:
            self._manda_frame(envelope_estado(dados), json_ts)
        if proto_ts:
            self._manda_frame_proto(dados, proto_ts)

    def _manda_frame_proto(self, dados: dict, destinos=None) -> None:
        if destinos is None:
            destinos = list(self._proto)
        if not destinos:
            return
        try:
            buf = _bytes_proto(dados)
        except Exception:  # noqa: BLE001 — nunca derrubar o push inteiro
            log.exception("serializacao protobuf falhou; caindo para JSON")
            self._manda_frame(envelope_estado(dados), destinos)
            return
        mortos = []
        for transport in list(destinos):
            try:
                transport.send(WSMsgType.BINARY, buf)
                self.enviados += 1
            except Exception:  # noqa: BLE001
                self.erros_envio += 1
                mortos.append(transport)
        for transport in mortos:
            self.clientes.discard(transport)
            self._proto.discard(transport)

    def _manda_frame(self, frame: str, destinos=None) -> None:
        dado = frame.encode("utf-8")
        mortos = []
        for transport in list(self.clientes if destinos is None else destinos):
            try:
                transport.send(WSMsgType.TEXT, dado)
                self.enviados += 1
            except Exception:  # noqa: BLE001
                self.erros_envio += 1
                mortos.append(transport)
        for transport in mortos:
            self.clientes.discard(transport)
            self._proto.discard(transport)

    async def _comando(self, transport, bruto: str) -> None:
        try:
            msg = json.loads(bruto) if isinstance(bruto, (str, bytes)) else bruto
        except (ValueError, TypeError):
            self._manda_raw(transport, {"tipo": "erro", "msg": "json invalido"})
            return
        if not isinstance(msg, dict):
            self._manda_raw(transport, {"tipo": "erro", "msg": "comando invalido"})
            return
        cmd = str(msg.get("cmd", "")).lower()
        if cmd == "ping":
            self._manda_raw(transport, {"tipo": "pong", "ts": time.time()})
            return
        try:
            r = await asyncio.to_thread(self.tratar_cmd, msg)
        except Exception as e:  # noqa: BLE001
            log.exception("comando falhou: %s", msg)
            r = {"ok": False, "msg": f"erro: {str(e)[:120]}"}
        self._manda_raw(transport, {"tipo": "ack", "cmd": cmd, **(r or {})})

    async def _push(self):
        while not self._parar.is_set():
            ini = time.monotonic()
            if self.clientes:
                try:
                    dados = await asyncio.to_thread(self.provedor)
                except Exception:  # noqa: BLE001
                    log.exception("provedor de estado falhou")
                    dados = None
                if dados is not None:
                    self._distribui(dados)
                    self.ultimo_frame = time.time()
            gasto = time.monotonic() - ini
            try:
                await asyncio.wait_for(self._parar.wait(),
                                       timeout=max(0.0, INTERVALO_PUSH - gasto))
            except asyncio.TimeoutError:
                pass

    async def iniciar(self):
        def fabrica(request):
            headers = getattr(request, "headers", None)
            caminho = getattr(request, "path", None)
            aceito, motivo = avalia_handshake(
                dict(headers) if headers else {}, caminho)
            if not aceito:
                log.warning("WebSocket recusado: %s", motivo)
                raise PermissionError(motivo)
            codec = _codec_do_caminho(caminho)
            log.info("handshake path=%r -> codec=%s", caminho, codec)
            cliente = _Cliente(self)
            cliente.codec = codec
            return cliente

        self._servidor = await ws_create_server(
            fabrica, self.host, self.porta,
            max_frame_size=MAX_CLIENTE_MB * 1024 * 1024,
            enable_auto_ping=True,
            auto_ping_idle_timeout=20,
            auto_ping_reply_timeout=20,
        )
        self._tarefa_push = asyncio.create_task(self._push(), name="ws-push")
        log.info("WebSocket (picows) em ws://%s:%d", self.host, self.porta)
        return self

    async def parar(self):
        self._parar.set()
        if self._tarefa_push is not None:
            self._tarefa_push.cancel()
            try:
                await self._tarefa_push
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._tarefa_push = None
        for transport in list(self.clientes):
            try:
                transport.disconnect(graceful=False)
            except Exception:  # noqa: BLE001
                pass
        self.clientes.clear()
        if self._servidor is not None:
            self._servidor.close()
            try:
                await self._servidor.wait_closed()
            except Exception:  # noqa: BLE001
                pass
            self._servidor = None
        log.info("WebSocket parado (enviados=%d erros=%d)",
                 self.enviados, self.erros_envio)

    def stats(self):
        return {"clientes": len(self.clientes), "enviados": self.enviados,
                "erros_envio": self.erros_envio, "ultimo_frame": self.ultimo_frame}

def valida_modo(msg):
    modo = str(msg.get("modo", "paper")).lower()
    if modo not in ("paper", "real"):
        return False, None, f"modo desconhecido: {modo}"
    if modo == "real" and msg.get("confirmacao") != CONFIRMACAO_REAL:
        return False, None, "modo real exige confirmacao == CONFIRMO"
    return True, modo, None
