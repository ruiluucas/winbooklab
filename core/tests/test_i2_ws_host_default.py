from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.infra.config import Config  # noqa: E402

def _config_sem_env(monkeypatch) -> Config:
    for var in ("WBL_WS_HOST", "WBL_WS_PORT_CONTAINER", "MT5_ALLOW_TRADING",
                "WBL_BOOT_MODO", "DSN"):
        monkeypatch.delenv(var, raising=False)
    return Config()

def test_i2_sem_env_o_host_e_loopback(monkeypatch):
    c = _config_sem_env(monkeypatch)
    assert c.ws_host == "127.0.0.1", (
        f"ws_host sem WBL_WS_HOST é {c.ws_host!r}. Fora do compose (network_mode "
        "host) isso é bind real: o WS fica acessível na LAN e aceita "
        "ligar/parar sem autenticação.")

def test_i2_nao_e_zero_zero_zero_zero(monkeypatch):
    c = _config_sem_env(monkeypatch)
    assert c.ws_host != "0.0.0.0", (
        "o default voltou a ser 0.0.0.0 — é o achado I2 de volta")

def test_i2_default_do_config_concorda_com_o_servidor(monkeypatch):
    import inspect

    from winbookcore import servidor_ws

    fonte = inspect.getsource(servidor_ws)
    c = _config_sem_env(monkeypatch)

    if '"127.0.0.1"' in fonte or "'127.0.0.1'" in fonte:
        assert c.ws_host == "127.0.0.1", (
            "servidor_ws usa 127.0.0.1 como padrão seguro e o config diverge")

def test_i2_expor_continua_possivel_de_forma_explicita(monkeypatch):
    monkeypatch.setenv("WBL_WS_HOST", "0.0.0.0")
    c = Config()
    assert c.ws_host == "0.0.0.0", (
        "definir WBL_WS_HOST explicitamente tem de ser respeitado: quem expõe "
        "de propósito precisa poder fazê-lo")

def test_i2_env_explicito_vence(monkeypatch):
    monkeypatch.setenv("WBL_WS_HOST", "192.168.1.50")
    assert Config().ws_host == "192.168.1.50"

def test_i2_o_wiring_usa_o_host_do_config(monkeypatch):
    fonte = (CORE / "python/winbookcore/infra/wiring.py").read_text()
    assert "config.ws_host" in fonte, (
        "wiring não usa mais config.ws_host: rever o achado I2")
