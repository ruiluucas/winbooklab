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
    monkeypatch.delenv(ENV_TOKEN, raising=False)

def test_origem_externa_http_e_recusada():
    aceito, motivo = avalia_handshake({"Origin": "https://evil.example"})
    assert not aceito, "página externa alcançou o WebSocket do core"
    assert "externa" in motivo

def test_origem_externa_mesmo_parecida_com_a_local():
    aceito, _ = avalia_handshake({"Origin": "http://localhost.evil.com:5173"})
    assert not aceito

def test_origem_externa_com_porta_diferente_e_recusada():
    aceito, _ = avalia_handshake({"Origin": "http://localhost:8080"})
    assert not aceito, "porta fora da lista entrou"

def test_origem_externa_https_na_5173_nao_entra():
    aceito, _ = avalia_handshake({"Origin": "https://localhost:5173"})
    assert not aceito

def test_app_dev_localhost_5173_aceito():
    aceito, _ = avalia_handshake({"Origin": "http://localhost:5173"})
    assert aceito, "o app em dev não consegue conectar"

def test_app_dev_127_0_0_1_aceito():
    aceito, _ = avalia_handshake({"Origin": "http://127.0.0.1:5173"})
    assert aceito

def test_origem_com_maiscula_ou_barra_final_aceita():
    aceito, _ = avalia_handshake({"Origin": "HTTP://LOCALHOST:5173/"})
    assert aceito

def test_chave_origin_em_minusculo_aceita():
    aceito, _ = avalia_handshake({"origin": "http://localhost:5173"})
    assert aceito

def test_sem_origin_aceito_healthcheck():
    aceito, _ = avalia_handshake({})
    assert aceito, "healthcheck/script perdeu acesso"

def test_headers_none_aceito():
    aceito, _ = avalia_handshake(None)
    assert aceito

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
    assert not aceito
    aceito, _ = avalia_handshake({"Origin": "file://",
                                  HEADER_TOKEN: "segredo-de-teste"})
    assert aceito, "o app em build não consegue conectar nem com token"

def test_null_com_token_na_query_aceito(monkeypatch):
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
    monkeypatch.setenv(ENV_TOKEN, "   ")
    aceito, _ = avalia_handshake({"Origin": "file://", HEADER_TOKEN: ""})
    assert not aceito

def test_token_nao_destrava_origem_externa(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo-de-teste")
    aceito, _ = avalia_handshake(
        {"Origin": "https://evil.example", HEADER_TOKEN: "segredo-de-teste"})
    assert not aceito, (
        "com token, uma página externa entrou — o token não pode substituir "
        "a checagem de origem para http/https")

def test_token_na_query_em_bytes_e_aceito(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, motivo = avalia_handshake(
        {"origin": "file://"},
        b"/?token=segredo123",
    )
    assert aceito, f"recusou path em bytes: {motivo}"

def test_token_errado_em_bytes_e_recusado(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, _ = avalia_handshake({"origin": "file://"}, b"/?token=errado")
    assert not aceito

def test_path_bytes_sem_query_e_recusado(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, _ = avalia_handshake({"origin": "file://"}, b"/")
    assert not aceito

def test_token_em_str_continua_funcionando(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, motivo = avalia_handshake({"origin": "file://"}, "/?token=segredo123")
    assert aceito, f"recusou path em str: {motivo}"

def test_headers_em_bytes_tambem(monkeypatch):
    monkeypatch.setenv(ENV_TOKEN, "segredo123")
    aceito, motivo = avalia_handshake(
        {b"Origin": b"file://", b"x-wbl-token": b"segredo123"},
        b"/",
    )
    assert aceito, f"recusou headers em bytes: {motivo}"
