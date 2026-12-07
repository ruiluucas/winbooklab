"""Os containers do projeto NÃO sobem sozinhos no boot (07/12/2026).

O PEDIDO
    "não quero containers ligando ao ligar o notebook. devem ser abertos
     apenas quando eu apertar pra ligar, tanto via docker como via app"

O QUE ESTAVA ACONTECENDO
    O `docker-compose.yml` declara `restart: unless-stopped` em `wbl-core`,
    `wbl-db` e no perfil `mt5`. `unless-stopped` PARECE "não reinicia", mas
    faz o contrário do que se espera num boot:

        systemctl is-enabled docker  ->  enabled
        # o daemon sobe no boot, e ele religa todo `unless-stopped`

    Medido: ao ligar a máquina, `wbl-core` (6 min de uptime) e `wbl-db`
    (2 h) estavam de pé sem ninguém pedir.

    O único valor de `restart:` que não religa em boot NEM após crash é
    `"no"`. Quem sobe o stack é o operador: `scripts/start.sh` ou o app.

ESTE TESTE
    Lê o compose e exige `restart: "no"` nos três serviços do projeto.
    Não olha a máquina — olha a INTENÇÃO declarada no arquivo, que é o que
    volta a valer no próximo `docker compose up`.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.yml"

#: Serviços do projeto. Os outros containers da máquina (mem0, ollama,
#: gowa, camofox, firecrawl, qdrant) são infra do usuário e NÃO entram aqui:
#: mexer neles seria decidir por ele o que sobe no boot.
NOSSOS = ("wbl-core", "wbl-db", "wbl-mt5")


@pytest.fixture(scope="module")
def compose() -> str:
    assert COMPOSE.exists(), f"compose não encontrado em {COMPOSE}"
    return COMPOSE.read_text(encoding="utf-8")


@pytest.mark.parametrize("servico", NOSSOS)
def test_servico_do_projeto_nao_reinicia_sozinho(compose: str, servico: str):
    """`restart:` tem que ser `"no"` — qualquer outro valor religa no boot."""
    # Acha o bloco do serviço: da linha `container_name: <servico>` até a
    # próxima chave de serviço (linha de 2 espaços terminando em `:`).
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
    """Guarda contra o atalho `always`, que ninguém relê."""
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
    """Por que a política importa: o daemon sobe no boot nesta máquina.

    Não é asserção sobre o sistema (mudaria entre hosts); é a NOTA que
    explica o risco a quem ler. Se algum dia o daemon for desabilitado, a
    política vira irrelevante — e este teste documenta por que ela foi
    fixada em `"no"` mesmo assim.
    """
    assert 'restart: "no"' in compose
