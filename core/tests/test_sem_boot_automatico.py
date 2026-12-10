from __future__ import annotations

import re
from pathlib import Path

import pytest

COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.yml"

NOSSOS = ("wbl-core", "wbl-db", "wbl-mt5")

@pytest.fixture(scope="module")
def compose() -> str:
    assert COMPOSE.exists(), f"compose não encontrado em {COMPOSE}"
    return COMPOSE.read_text(encoding="utf-8")

@pytest.mark.parametrize("servico", NOSSOS)
def test_servico_do_projeto_nao_reinicia_sozinho(compose: str, servico: str):
    m = re.search(
        rf"container_name:\s*{re.escape(servico)}\s*\n(.*?)(?=\n  \w[\w-]*:|\Z)",
        compose, re.S)
    assert m, f"serviço {servico} não encontrado no compose"
    bloco = m.group(1) + compose[m.start():m.end()]

    politica = re.search(r"^\s*restart:\s*(.+)$", bloco, re.M)
    assert politica, (
        f"{servico} não declara `restart:`. Sem a chave o default do Docker "
        f"é `no` — mas então escreva, para ninguém 'consertar' com o valor "
        f"errado depois.")
    valor = politica.group(1).strip().strip('"\'')

    assert valor == "no", (
        f"{servico} tem `restart: {valor}`. `unless-stopped` e `always` "
        f"RELIGAM no boot porque o daemon do Docker é `enabled` — foi "
        f"exatamente o que o dono pediu para parar. Use `\"no\"`.")

def test_nenhum_servico_do_projeto_usa_always(compose: str):
    for servico in NOSSOS:
        m = re.search(
            rf"container_name:\s*{re.escape(servico)}\s*\n(.*?)(?=\n  \w[\w-]*:|\Z)",
            compose, re.S)
        if not m:
            continue
        bloco = compose[m.start():m.end()]
        assert "restart: always" not in bloco, (
            f"{servico} usa `restart: always` — sobe no boot, que é o que "
            f"o dono proibiu")

def test_docker_daemon_esta_enabled_entao_o_restart_importa(compose: str):
    assert 'restart: "no"' in compose
