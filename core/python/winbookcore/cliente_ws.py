"""Cliente WebSocket único do winbooklab — picows, e só picows.

DECISÃO DE ARQUITETURA (05/12/2026, exigência do usuário)
    Websocket neste projeto é `picows`. Ponto. O servidor já era
    (`core/python/winbookcore/servidor_ws.py`, picows 2.3.2), mas 8 arquivos
    de teste e diagnóstico carregavam `websockets` em paralelo — inclusive
    `scripts/health_core.py`, que roda DENTRO do container de produção no
    healthcheck do Docker.

    Ter duas pilhas de WebSocket no mesmo projeto é dívida silenciosa: as
    duas versionam o protocolo por conta própria, e um bug de framing
    reproduzido numa imagem mas não na outra faz o diagnóstico mentir.

POR QUE UM MÓDULO, E NÃO UM WRAPPER EM CADA LUGAR
    O picows é orientado a evento (`on_ws_frame`), não a `await ws.recv()`.
    Quem só quer "conectar, mandar uma coisa, ler a resposta e sair" precisa
    de um adaptador — se cada script improvisar o seu, volta a divergência
    que este módulo existe para acabar.

O ADAPTADOR
    `pedir(url, mensagem, timeout_s)` faz uma pergunta e devolve UMA resposta
    textual. É o padrão de todo health/diagnóstico deste repo. Para múltiplas
    respostas, `coletar()`.
"""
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

#: Tempo padrão de uma pergunta/resposta de diagnóstico.
TIMEOUT_PADRAO_S = 5.0


class _Coletor(WSListener):
    """Acumula frames de texto recebidos até o laço decidir parar."""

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
    # picows 2.3.2: `send(msg_type, message)` — NÃO `send(WSFrame(...))`.
    # A assinatura mudou entre 2.x e a primeira versão desta função; o
    # TypeError "send() takes at least 2 positional arguments" foi medido.
    transport.send(WSMsgType.TEXT, texto.encode("utf-8"))


async def tentar_conectar(
    url: str,
    *,
    headers: dict | None = None,
    timeout_s: float = TIMEOUT_PADRAO_S,
) -> BaseException | None:
    """Tenta o handshake. Devolve a EXCEÇÃO se recusado, `None` se aceito.

    Existe para testar a POLÍTICA de recusa (`politica_ws.py`) contra o
    servidor real: o valor está em ver a recusa acontecer, não em ler frames.
    """
    try:
        transport, _ = await _abrir(url, timeout_s, headers)
    except Exception as e:  # noqa: BLE001 — a recusa É o dado
        return e
    transport.disconnect()
    return None


def tentar_conectar_sync(
    url: str,
    *,
    headers: dict | None = None,
    timeout_s: float = TIMEOUT_PADRAO_S,
) -> BaseException | None:
    """`tentar_conectar` para testes síncronos."""
    return asyncio.run(tentar_conectar(url, headers=headers, timeout_s=timeout_s))


async def coletar(
    url: str,
    mensagem: str | None = None,
    *,
    quantos: int = 1,
    timeout_s: float = TIMEOUT_PADRAO_S,
    headers: dict | None = None,
) -> list[str]:
    """Conecta, envia `mensagem` (se houver) e devolve até `quantos` textos.

    Devolve o que chegou antes do timeout — nunca levanta por timeout, porque
    em diagnóstico "chegou pouco" é resposta, não exceção.
    """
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
    """Uma pergunta, uma resposta. `None` se nada chegou no prazo."""
    recebidos = await coletar(url, mensagem, quantos=1, timeout_s=timeout_s)
    return recebidos[0] if recebidos else None


class SessaoCliente:
    """Cliente com `recv`/`send` estilo corrotina, sobre picows.

    O picows entrega frame a frame por callback. Testes e diagnósticos que
    precisam INTERCALAR envio e leitura (`send(ligar)` → `recv(ack)` →
    `send(ping)` → `recv(pong)`) não cabem no `pedir()` de uma pergunta só.

    Aqui o callback enche uma fila `asyncio.Queue` e o `recv` a consome —
    a mesma semântica de antes, sem a segunda pilha de WebSocket.
    """

    def __init__(self, transport: WSTransport, coletor: _Coletor) -> None:
        self._transport = transport
        self._coletor = coletor

    async def recv(self, timeout_s: float = TIMEOUT_PADRAO_S) -> str:
        """Próximo texto. Levanta `asyncio.TimeoutError` se não chegar."""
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
    """Atalho: `async with await sessao(url) as ws:` — mesma forma do antigo."""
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
    """Stream contínuo: chama `ao_texto(texto)` a cada frame recebido.

    Para diagnóstico ao vivo (`diag_entrada.py`), onde o valor está em ver
    TODOS os frames, não em um. `parar()` devolve True para encerrar o laço
    (o chamador controla o relógio; o timeout é o do silêncio entre frames).
    """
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
                # Silêncio: o chamador decide se continua (o core publica
                # mesmo com mercado parado, então silêncio longo é anormal).
                continue
    finally:
        transport.disconnect()


def pedir_sync(
    url: str,
    mensagem: str | None = None,
    *,
    timeout_s: float = TIMEOUT_PADRAO_S,
) -> str | None:
    """`pedir()` para scripts síncronos. NÃO usar dentro de um laço asyncio."""
    return asyncio.run(pedir(url, mensagem, timeout_s=timeout_s))


def pedir_json_sync(
    url: str,
    mensagem: dict | str | None = None,
    *,
    timeout_s: float = TIMEOUT_PADRAO_S,
) -> dict | None:
    """Como `pedir_sync`, mas serializa o pedido e lê a resposta como JSON."""
    if isinstance(mensagem, dict):
        mensagem = json.dumps(mensagem)
    bruto = pedir_sync(url, mensagem, timeout_s=timeout_s)
    if bruto is None:
        return None
    try:
        return json.loads(bruto)
    except ValueError:
        return None
