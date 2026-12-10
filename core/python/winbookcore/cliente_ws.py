from __future__ import annotations

import asyncio
import json
from typing import Any, Coroutine

from picows import (
    WSFrame,
    WSListener,
    WSMsgType,
    WSTransport,
    ws_connect,
)

TIMEOUT_PADRAO_S = 5.0

class _Coletor(WSListener):

    def __init__(self) -> None:
        self.recebidos: list[str] = []
        self.fechou = asyncio.Event()
        self.erro: BaseException | None = None

    def on_ws_frame(self, transport: WSTransport, frame: WSFrame) -> None:
        if frame.msg_type == WSMsgType.TEXT:
            self.recebidos.append(frame.get_payload_as_utf8_text())
            return
        if frame.msg_type == WSMsgType.CLOSE:
            self.fechou.set()

    def on_ws_connected(self, transport: WSTransport) -> None:
        self.transport = transport

    def on_ws_disconnected(self, transport: WSTransport) -> None:
        self.fechou.set()

async def _abrir(
    url: str,
    timeout_s: float,
    headers: dict | None = None,
) -> tuple[WSTransport, _Coletor]:
    transport, coletor = await ws_connect(
        lambda req, resp: _Coletor(),
        url,
        websocket_handshake_timeout=timeout_s,
        extra_headers=headers,
    )
    return transport, coletor

def _enviar(transport: WSTransport, texto: str) -> None:
    transport.send(WSMsgType.TEXT, texto.encode("utf-8"))

async def tentar_conectar(
    url: str,
    *,
    headers: dict | None = None,
    timeout_s: float = TIMEOUT_PADRAO_S,
) -> BaseException | None:
    try:
        transport, _ = await _abrir(url, timeout_s, headers)
    except Exception as e:  # noqa: BLE001 — a recusa É o dado
        return e
    transport.disconnect()
    return None

async def coletar(
    url: str,
    mensagem: str | None = None,
    *,
    quantos: int = 1,
    timeout_s: float = TIMEOUT_PADRAO_S,
    headers: dict | None = None,
) -> list[str]:
    transport, coletor = await _abrir(url, timeout_s, headers)
    try:
        if mensagem is not None:
            _enviar(transport, mensagem)
        limite = asyncio.get_running_loop().time() + timeout_s
        while len(coletor.recebidos) < quantos:
            if coletor.fechou.is_set():
                break
            restante = limite - asyncio.get_running_loop().time()
            if restante <= 0:
                break
            try:
                await asyncio.wait_for(coletor.fechou.wait(), timeout=restante)
            except asyncio.TimeoutError:
                break
        return list(coletor.recebidos)
    finally:
        transport.disconnect()

async def pedir(
    url: str,
    mensagem: str | None = None,
    *,
    timeout_s: float = TIMEOUT_PADRAO_S,
) -> str | None:
    recebidos = await coletar(url, mensagem, quantos=1, timeout_s=timeout_s)
    return recebidos[0] if recebidos else None

class SessaoCliente:

    def __init__(self, transport: WSTransport, coletor: _Coletor) -> None:
        self._transport = transport
        self._coletor = coletor

    async def recv(self, timeout_s: float = TIMEOUT_PADRAO_S) -> str:
        visto = getattr(self, "_visto", 0)
        limite = asyncio.get_running_loop().time() + timeout_s
        while len(self._coletor.recebidos) <= visto:
            if self._coletor.fechou.is_set():
                raise ConnectionError("o servidor fechou antes do frame")
            restante = limite - asyncio.get_running_loop().time()
            if restante <= 0:
                raise asyncio.TimeoutError("sem frame no prazo")
            try:
                await asyncio.wait_for(self._coletor.fechou.wait(), timeout=0.02)
            except asyncio.TimeoutError:
                pass
        texto = self._coletor.recebidos[visto]
        self._visto = visto + 1
        return texto

    async def send(self, texto: str) -> None:
        _enviar(self._transport, texto)

    def fechar(self) -> None:
        self._transport.disconnect()

    async def __aenter__(self) -> "SessaoCliente":
        return self

    async def __aexit__(self, *_exc) -> None:
        self.fechar()

def sessao(
    url: str,
    *,
    headers: dict | None = None,
    timeout_s: float = TIMEOUT_PADRAO_S,
) -> "Coroutine[Any, Any, SessaoCliente]":
    async def _abre() -> SessaoCliente:
        transport, coletor = await _abrir(url, timeout_s, headers)
        return SessaoCliente(transport, coletor)

    return _abre()

async def transmitir(
    url: str,
    ao_texto,
    *,
    timeout_s: float = TIMEOUT_PADRAO_S,
    parar=None,
) -> None:
    transport, coletor = await _abrir(url, timeout_s)
    try:
        visto = 0
        while True:
            if parar is not None and parar():
                break
            if coletor.fechou.is_set():
                break
            if len(coletor.recebidos) > visto:
                for texto in coletor.recebidos[visto:]:
                    ao_texto(texto)
                visto = len(coletor.recebidos)
                continue
            try:
                await asyncio.wait_for(coletor.fechou.wait(), timeout=timeout_s)
            except asyncio.TimeoutError:
                continue
    finally:
        transport.disconnect()

def pedir_sync(
    url: str,
    mensagem: str | None = None,
    *,
    timeout_s: float = TIMEOUT_PADRAO_S,
) -> str | None:
    return asyncio.run(pedir(url, mensagem, timeout_s=timeout_s))

def pedir_json_sync(
    url: str,
    mensagem: dict | str | None = None,
    *,
    timeout_s: float = TIMEOUT_PADRAO_S,
) -> dict | None:
    if isinstance(mensagem, dict):
        mensagem = json.dumps(mensagem)
    bruto = pedir_sync(url, mensagem, timeout_s=timeout_s)
    if bruto is None:
        return None
    try:
        return json.loads(bruto)
    except ValueError:
        return None
