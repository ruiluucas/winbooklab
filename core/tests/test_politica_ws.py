"""A política de acesso ao WebSocket: origem e token.

POR QUE (03/12/2026 — achado de segurança)
    `ServidorWS.iniciar()` fazia `def fabrica(_request): return _Cliente(self)`
    — o request era DESCARTADO. Qualquer página aberta no navegador do usuário
    abria um WebSocket em 127.0.0.1:8765, recebia o estado do mercado e podia
    mandar comandos. WebSocket não respeita CORS: o navegador permite a
    conexão e recusar cabe ao SERVIDOR.

A MEDIÇÃO QUE DEFINIU A LISTA
    Sondando o handshake com o Origin que cada caminho do app produz:

        http://localhost:5173   <- dev (main.js: loadURL)
        http://127.0.0.1:5173   <- dev, variante
        file://                 <- build (main.js: loadFile)
        null                    <- build, como o Chromium serializa
        https://evil.example    <- externo
        (ausente)               <- healthcheck/script

O CASO QUE EXIGE TOKEN
    `null` também é o Origin de iframe sandboxed, `data:` e `blob:`. Aceitar
    `null` só pela origem seria "aceita quem se esconde". Por isso origem
    opaca exige o token; origem http confiável não exige, porque o navegador
    não a entrega a página de outro sítio.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.politica_ws import (  # noqa: E402
    ENV_TOKEN,
    HEADER_TOKEN,
    PARAM_TOKEN,
    avalia_handshake,
)


@pytest.fixture(autouse=True)
def _sem_token(monkeypatch):
    """Cada teste começa SEM token configurado: é o default de produção."""
    monkeypatch.delenv(ENV_TOKEN, raising=False)


# --------------------------------------------------- origem externa recusada
def test_origem_externa_http_e_recusada():
    aceito, motivo = avalia_handshake({"Origin": "https://evil.example"})
    assert not aceito, "página externa alcançou o WebSocket do core"
    assert "externa" in motivo


def test_origem_externa_mesmo_parecida_com_a_local():
    """`localhost.evil.com` NÃO é localhost — comparação é por igualdade."""
    aceito, _ = avalia_handshake({"Origin": "http://localhost.evil.com:5173"})
    assert not aceito


def test_origem_externa_com_porta_diferente_e_recusada():
    aceito, _ = avalia_handshake({"Origin": "http://localhost:8080"})
    assert not aceito, "porta fora da lista entrou"


def test_origem_externa_https_na_5173_nao_entra():
    """https:// não é http:// — esquema faz parte da identidade."""
    aceito, _ = avalia_handshake({"Origin": "https://localhost:5173"})
    assert not aceito


# ------------------------------------------------------------- app aceito
def test_app_dev_localhost_5173_aceito():
    aceito, _ = avalia_handshake({"Origin": "http://localhost:5173"})
    assert aceito, "o app em dev não consegue conectar"


def test_app_dev_127_0_0_1_aceito():
    aceito, _ = avalia_handshake({"Origin": "http://127.0.0.1:5173"})
    assert aceito


def test_origem_com_maiscula_ou_barra_final_aceita():
    """Normalização: `Origin` de navegador é minúsculo, mas não custa."""
    aceito, _ = avalia_handshake({"Origin": "HTTP://LOCALHOST:5173/"})
    assert aceito


def test_chave_origin_em_minusculo_aceita():
    """O picows preserva a capitalização; a política normaliza para minúsculas.

    MEDIDO ao depurar: ler `headers.get("origin")` devolvia None e fazia
    TODA conexão parecer "sem Origin" — inclusive a externa.
    """
    aceito, _ = avalia_handshake({"origin": "http://localhost:5173"})
    assert aceito


# ------------------------------------------------------------ sem Origin
def test_sem_origin_aceito_healthcheck():
    aceito, _ = avalia_handshake({})
    assert aceito, "healthcheck/script perdeu acesso"


def test_headers_none_aceito():
    aceito, _ = avalia_handshake(None)
    assert aceito


# ------------------------------------------- origem opaca exige token
def test_file_sem_token_e_recusado():
    aceito, motivo = avalia_handshake({"Origin": "file://"})
    assert not aceito, (
        "`file://` entrou sem token: iframe sandboxed também manda origem "
        "opaca, então a origem não identifica o app")
    assert "token" in motivo.lower() or "opaca" in motivo


def test_null_sem_token_e_recusado():
    aceito, motivo = avalia_handshake({"Origin": "null"})
    assert not aceito, "`null` é o Origin de QUALQUER iframe sandboxed"
    assert "token" in motivo.lower() or "opaca" in motivo


def test_file_com_token_correto_aceito(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo-de-teste")
    aceito, _ = avalia_handshake({"Origin": "file://"}, 
                                 )
    # ainda recusado sem o token na requisição
    assert not aceito
    aceito, _ = avalia_handshake({"Origin": "file://",
                                  HEADER_TOKEN: "segredo-de-teste"})
    assert aceito, "o app em build não consegue conectar nem com token"


def test_null_com_token_na_query_aceito(monkeypatch):
    """A API WebSocket do navegador não aceita header: o token vai na query."""
    monkeypatch.setenv(ENV_TOKEN, "segredo-de-teste")
    aceito, _ = avalia_handshake(
        {"Origin": "null"}, f"/?{PARAM_TOKEN}=segredo-de-teste")
    assert aceito


def test_token_errado_e_recusado(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo-de-teste")
    aceito, motivo = avalia_handshake(
        {"Origin": "file://", HEADER_TOKEN: "segredo-errado"})
    assert not aceito
    assert "token" in motivo.lower()


def test_token_vazio_nao_vale(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo-de-teste")
    aceito, _ = avalia_handshake({"Origin": "file://", HEADER_TOKEN: ""})
    assert not aceito


def test_token_configurado_vazio_e_tratado_como_ausente(monkeypatch):
    """`WBL_WS_TOKEN=""` não pode virar "qualquer token serve"."""
    monkeypatch.setenv(ENV_TOKEN, "   ")
    aceito, _ = avalia_handshake({"Origin": "file://", HEADER_TOKEN: ""})
    assert not aceito


def test_token_nao_destrava_origem_externa(monkeypatch):
    """Token certo NÃO faz origem http externa entrar."""
    monkeypatch.setenv(ENV_TOKEN, "segredo-de-teste")
    aceito, _ = avalia_handshake(
        {"Origin": "https://evil.example", HEADER_TOKEN: "segredo-de-teste"})
    assert not aceito, (
        "com token, uma página externa entrou — o token não pode substituir "
        "a checagem de origem para http/https")


# ---------------------------------------------------------------------------
# O PATH CHEGA EM BYTES (04/12/2026 — defeito medido em produção)
#
#   O picows 2.3.2 entrega `request.path` como BYTES:
#
#       path = b'/?token=abc123'
#
#   `_token_da_query` fazia `urlparse(path)` direto. Com bytes, o urlparse
#   não devolve o que se espera — e o `except ValueError` não cobria o caso.
#   Resultado: `_token_da_query` devolvia None SEMPRE no servidor real, o
#   token da query era ignorado, e o app (que manda `?token=`) era recusado
#   com "origem opaca file:// sem token valido".
#
#   Só o header `x-wbl-token` funcionava — por isso os testes de política e
#   os scripts passavam, e o app build não. O defeito estava no delta entre
#   o que o teste passava (str) e o que o servidor recebia (bytes).
# ---------------------------------------------------------------------------


def test_token_na_query_em_bytes_e_aceito(monkeypatch):
    """O formato REAL do path do picows: bytes."""
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, motivo = avalia_handshake(
        {"origin": "file://"},
        b"/?token=segredo123",
    )
    assert aceito, f"recusou path em bytes: {motivo}"


def test_token_errado_em_bytes_e_recusado(monkeypatch):
    """Converter bytes não pode virar "aceita qualquer coisa"."""
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, _ = avalia_handshake({"origin": "file://"}, b"/?token=errado")
    assert not aceito


def test_path_bytes_sem_query_e_recusado(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, _ = avalia_handshake({"origin": "file://"}, b"/")
    assert not aceito


def test_token_em_str_continua_funcionando(monkeypatch):
    """A correção não pode quebrar o formato que já funcionava."""
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, motivo = avalia_handshake({"origin": "file://"}, "/?token=segredo123")
    assert aceito, f"recusou path em str: {motivo}"


def test_headers_em_bytes_tambem(monkeypatch):
    """picows também entrega chaves/valores de header como bytes."""
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, motivo = avalia_handshake(
        {b"Origin": b"file://", b"x-wbl-token": b"segredo123"},
        b"/",
    )
    assert aceito, f"recusou headers em bytes: {motivo}"
