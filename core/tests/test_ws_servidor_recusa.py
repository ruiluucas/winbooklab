"""O servidor WS realmente USA a política? Origem externa é recusada?

POR QUE (03/12/2026)
    `test_politica_ws.py` testa a DECISÃO isolada. Se a fábrica do servidor
    continuar fazendo `def fabrica(_request): return _Cliente(self)` — que é
    exatamente o defeito — todos aqueles testes passam e nada muda em
    produção. Foi o erro que cometi outras vezes neste projeto: testar a
    peça e não a ligação.

    Aqui o servidor sobe de verdade numa porta efêmera e a conexão é tentada
    com os Origins do app, externo e sem Origin.

SOBRE O `asyncio.run` (erro que cometi aqui)
    A primeira versão chamava `asyncio.run(srv.iniciar())` e depois, em outro
    `asyncio.run`, o cliente. O servidor ficava preso num loop que já tinha
    TERMINADO — o cliente dava timeout, e os testes de "aceito" falhavam
    enquanto os de "recusado" passavam por acidente (recusa é imediata).
    Um teste mal montado pode "provar" a coisa errada.
"""
from __future__ import annotations

import asyncio
import os
import socket
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.politica_ws import ENV_TOKEN  # noqa: E402
from winbookcore.servidor_ws import ServidorWS  # noqa: E402


@pytest.fixture(autouse=True)
def _sem_token(monkeypatch):
    monkeypatch.delenv(ENV_TOKEN, raising=False)


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _roda(origem: str | None, token: str | None = None):
    """Sobe o servidor E conecta no MESMO event loop. Devolve (ok, erro)."""
    import websockets

    porta = _porta_livre()
    resultado: dict = {}

    async def _tenta():
        srv = ServidorWS(provedor_estado=lambda: {"ok": True},
                         tratar_cmd=lambda m: {"ok": True},
                         host="127.0.0.1", porta=porta)
        await srv.iniciar()
        try:
            hdrs = {}
            if origem is not None:
                hdrs["Origin"] = origem
            if token is not None:
                hdrs["x-wbl-token"] = token
            try:
                async with websockets.connect(
                        f"ws://127.0.0.1:{porta}",
                        additional_headers=hdrs, open_timeout=4):
                    resultado["ok"] = True
                    resultado["erro"] = None
            except Exception as e:  # noqa: BLE001
                resultado["ok"] = False
                resultado["erro"] = e
        finally:
            await srv.parar()

    asyncio.run(_tenta())
    return resultado["ok"], resultado.get("erro")


# -------------------------------------------------------------- recusados
def test_origem_externa_e_recusada_pelo_servidor():
    """Página http externa não entra. É o defeito original, no servidor real."""
    ok, erro = _roda("https://evil.example")
    assert not ok, (
        "página externa conectou ao WebSocket do core — a fábrica ainda "
        "ignora o request")
    assert erro is not None


def test_file_sem_token_recusado_pelo_servidor():
    ok, _ = _roda("file://")
    assert not ok, "`file://` entrou sem token"


def test_null_sem_token_recusado_pelo_servidor():
    ok, _ = _roda("null")
    assert not ok, "`null` entrou sem token"


# ---------------------------------------------------------------- aceitos
def test_app_dev_e_aceito_pelo_servidor():
    ok, erro = _roda("http://localhost:5173")
    assert ok, f"o app em dev foi recusado: {erro}"


def test_sem_origin_e_aceito_pelo_servidor():
    """Healthcheck e scripts não mandam Origin."""
    ok, erro = _roda(None)
    assert ok, f"cliente sem Origin foi recusado: {erro}"


def test_file_com_token_aceito_pelo_servidor(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo-do-teste")
    ok, erro = _roda("file://", token="segredo-do-teste")
    assert ok, f"app em build recusado com token válido: {erro}"


def test_file_com_token_errado_recusado_pelo_servidor(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo-do-teste")
    ok, _ = _roda("file://", token="errado")
    assert not ok
