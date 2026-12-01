"""O provedor de estado não pode travar o event loop do WebSocket.

A DÍVIDA (auditoria 02/12/2026, arquitetura)
    `_push()` chamava `self.provedor()` DIRETO no event loop. O provedor é
    síncrono e toma `estado.lock` — o mesmo lock do coletor. Quando o coletor
    estava dentro do lock, o loop parava, e junto paravam:
        - o envio dos frames;
        - o tratamento de comandos do app (`ligar`, `parar`);
        - o `pong` do keepalive.

    Medido antes da correção: coletor 30 ms no lock -> frame levou 29 ms.

O QUE ESTE TESTE CRAVA
    Com um provedor que demora deliberadamente, o servidor continua
    respondendo a comandos DURANTE a montagem. Um `pong` que chega no prazo
    prova que o loop seguiu livre.
"""
from __future__ import annotations

import asyncio
import json
import os
import socket
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.servidor_ws import ServidorWS  # noqa: E402


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_comando_responde_enquanto_o_provedor_demora():
    """Provedor lento não pode bloquear o `pong` — o loop tem que seguir livre."""
    websockets = pytest.importorskip("websockets")
    DEMORA_S = 0.35
    chamadas = {"n": 0}

    def provedor_lento():
        chamadas["n"] += 1
        time.sleep(DEMORA_S)
        return {"mid": 1.0, "ladder": []}

    def sem_cmd(msg):
        return {"ok": True}

    porta = _porta_livre()

    async def cenario():
        srv = ServidorWS(provedor_lento, sem_cmd, host="127.0.0.1", porta=porta)
        await srv.iniciar()
        try:
            async with websockets.connect(f"ws://127.0.0.1:{porta}") as ws:
                # Espera entrar num ciclo de provedor lento.
                while chamadas["n"] == 0:
                    await asyncio.sleep(0.01)
                await asyncio.sleep(0.05)   # já está dentro do sleep do provedor

                t0 = time.perf_counter()
                await ws.send(json.dumps({"cmd": "ping"}))
                # Lê até achar o pong, ignorando frames de estado que cheguem.
                limite = t0 + DEMORA_S * 0.8
                while time.perf_counter() < limite:
                    m = json.loads(await asyncio.wait_for(
                        ws.recv(), timeout=DEMORA_S * 0.8))
                    if m.get("tipo") == "pong":
                        return time.perf_counter() - t0
                return None
        finally:
            await srv.parar()

    decorrido = asyncio.run(cenario())

    assert decorrido is not None, (
        f"o `pong` não voltou em {DEMORA_S*0.8:.2f}s enquanto o provedor "
        f"dormia {DEMORA_S:.2f}s. O provedor está preso ao event loop: "
        f"qualquer demora dele congela os comandos do app.")
    assert decorrido < DEMORA_S * 0.8, (
        f"pong levou {decorrido*1000:.0f} ms — o loop estava bloqueado pelo "
        f"provedor (que demora {DEMORA_S*1000:.0f} ms).")
