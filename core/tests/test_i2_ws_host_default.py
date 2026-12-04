"""I2 — o default de `ws_host` no pydantic contamina o bind real do WS.

O DEFEITO (auditoria 03/12/2026, achado I2)
    Dois lugares decidem onde o WebSocket escuta:

      `servidor_ws.py`  -> default `127.0.0.1`, falha FECHADO (auditoria 02/12)
      `infra/config.py` -> default `0.0.0.0`   <- DIVERGENTE

    E `wiring.py:483` monta o servidor com `host=config.ws_host`. Ou seja: o
    bind real não vem do default seguro do `servidor_ws`, vem do `config`.

    Hoje isso não expõe nada porque o `docker-compose.yml` injeta
    `WBL_WS_HOST: ${WBL_WS_HOST:-127.0.0.1}`. Mas quem roda o core FORA do
    compose — `python -m winbookcore.main` no host, um teste de integração,
    o modo dev — recebe `0.0.0.0` e publica um WebSocket que aceita
    `ligar`/`parar` sem autenticação para qualquer aparelho da LAN.

    É o pior tipo de defeito de default: o caminho testado (compose) está
    certo e esconde o caminho errado (fora do compos).

A REGRA QUE ESTES TESTES TRAVAM
    1. Sem `WBL_WS_HOST`, o config escolhe LOOPBACK — nunca `0.0.0.0`.
    2. O default do config e o do servidor CONCORDAM (a divergência é o bug).
    3. Quem quer expor ainda consegue, de forma explícita.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.infra.config import Config  # noqa: E402


def _config_sem_env(monkeypatch) -> Config:
    """Config com o ambiente limpo das variáveis que importam."""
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
    """A divergência entre os dois defaults É o defeito.

    Se um dia mudarem o do `servidor_ws` sem mudar o do `config`, os dois
    caminhos voltam a discordar — e quem manda no bind real é o `config`.
    """
    import inspect

    from winbookcore import servidor_ws

    fonte = inspect.getsource(servidor_ws)
    c = _config_sem_env(monkeypatch)

    # O servidor só conhece o default seguro; se ele diz 127.0.0.1, o config
    # tem de dizer o mesmo.
    if '"127.0.0.1"' in fonte or "'127.0.0.1'" in fonte:
        assert c.ws_host == "127.0.0.1", (
            "servidor_ws usa 127.0.0.1 como padrão seguro e o config diverge")


def test_i2_expor_continua_possivel_de_forma_explicita(monkeypatch):
    """O cadeado é no default, não na possibilidade de expor."""
    monkeypatch.setenv("WBL_WS_HOST", "0.0.0.0")
    c = Config()
    assert c.ws_host == "0.0.0.0", (
        "definir WBL_WS_HOST explicitamente tem de ser respeitado: quem expõe "
        "de propósito precisa poder fazê-lo")


def test_i2_env_explicito_vence(monkeypatch):
    monkeypatch.setenv("WBL_WS_HOST", "192.168.1.50")
    assert Config().ws_host == "192.168.1.50"


def test_i2_o_wiring_usa_o_host_do_config(monkeypatch):
    """Documenta o vetor: o bind real vem do config, não do servidor.

    Se esta linha deixar de existir, o comentário do `config.py` precisa ser
    revisto — e o default passar a ser irrelevante para a exposição.
    """
    fonte = (CORE / "python/winbookcore/infra/wiring.py").read_text()
    assert "config.ws_host" in fonte, (
        "wiring não usa mais config.ws_host: rever o achado I2")
