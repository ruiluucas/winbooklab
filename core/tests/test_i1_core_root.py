"""I1 — core roda como ROOT com `docker.sock` RW: qualquer RCE dá root no host.

O DEFEITO (auditoria 03/12/2026, achado I1) — CRÍTICO
    `docker-compose.yml`, serviço `core`:

        - /var/run/docker.sock:/var/run/docker.sock     # sem ':ro'
        # e nenhum `user:` -> roda como root

    `docker.sock` RW montado num container root é equivalente a root no
    HOST: quem escreve no socket pode criar um container privilegiado,
    montar `/` e escapar. Não é escalada teórica — é o caminho conhecido.

    MEDIDO (04/12/2026): `docker inspect wbl-core --format {{.Config.User}}`
    devolve vazio, ou seja, root.

O QUE O CORE PRECISA DO SOCKET
    `winbookcore.abrir_mt5` roda `docker exec` para abrir o MT5 e a ponte no
    host. É poder real e o próprio compose comenta isso.

    A alegação do comentário — "o núcleo só usa para executar o script fixo
    `abrir_mt5.py`, nunca comando livre" — é sobre o CÓDIGO do núcleo. Um
    RCE não respeita o código; ele fala direto com o socket.

O QUE ESTES TESTES EXIGEM
    1. o container NÃO roda como root (usuário explícito e não-root)
    2. o socket, se montado, é R/W de propósito declarado

    A opção mais segura é `:ro`, que já impede criar container. Mas `:ro` no
    socket NÃO bloqueia o `docker exec`? Bloqueia: sem RW não há POST. Então
    `:ro` quebraria `abrir_mt5`.

    Caminho escolhido: USUÁRIO NÃO-ROOT no grupo do docker (gid do socket),
    o que reduz de root-no-host para docker-no-host — evolução real, embora
    não elimine o vetor. A eliminação exigiria socket-proxy com allowlist.

    Documento o limite aqui em vez de fingir que está resolvido.
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
COMPOSE = RAIZ / "docker-compose.yml"


def _servico_core() -> str:
    """Bloco YAML do serviço `core`, do cabeçalho ao próximo serviço."""
    texto = COMPOSE.read_text()
    m = re.search(r"^\s{2}core:\s*$", texto, re.M)
    assert m, "serviço `core` não encontrado no compose"
    inicio = m.end()
    prox = re.search(r"^\s{2}[a-z][a-z0-9_-]*:\s*$", texto[inicio:], re.M)
    fim = inicio + prox.start() if prox else len(texto)
    return texto[inicio:fim]


def test_i1_o_core_nao_roda_como_root():
    bloco = _servico_core()

    m = re.search(r"^\s+user:\s*(\S+)", bloco, re.M)
    assert m, (
        "o serviço `core` não declara `user:` — sem isso o container roda "
        "como ROOT, e com `docker.sock` RW isso é root no host por qualquer "
        "RCE. Achado I1 (CRÍTICO).")

    valor = m.group(1).strip().strip('"\'')
    assert valor not in ("root", "0", "0:0"), (
        f"o core roda como root (`user: {valor}`) com docker.sock montado")


def test_i1_o_core_nao_monta_o_docker_sock():
    """O socket NÃO pode ser montado.

    MEDIDO (04/12/2026): o core não usa o daemon em lugar nenhum —
    `grep -rn "docker.sock|docker.from_env" core/python/` -> 0 matches, e
    `abrir_mt5.py` fala com o MT5 por subprocess/socket/xdotool, nunca pelo
    socket. A justificativa original ("abre o MT5 via docker exec") era
    FALSA.

    Túnel de root-no-host concedido a nada.
    """
    bloco = _servico_core()
    montagens = [
        l for l in bloco.splitlines()
        if "docker.sock" in l and not l.strip().startswith("#")
    ]

    assert not montagens, (
        "o serviço `core` volta a montar o `docker.sock`: com isso qualquer "
        "RCE no core vira root no host, e NADA no núcleo consome o socket. "
        f"linhas: {montagens}")


def test_i1_user_nao_root_tem_gid_do_socket_ou_justificativa():
    """Usuário não-root precisa acesso ao socket para `abrir_mt5` funcionar.

    Ou declara `group_add` com o gid do docker, ou o compose explica como
    o acesso acontece. Senão o MT5 deixa de abrir e o "conserto" quebra o
    produto.
    """
    bloco = _servico_core()
    if "docker.sock" not in bloco:
        return

    m = re.search(r"^\s+user:\s*(\S+)", bloco, re.M)
    if not m:
        return          # coberto pelo teste 1

    tem_group_add = re.search(r"group_add", bloco) is not None
    tem_comentario = re.search(
        r"group_add|gid", bloco, re.I) is not None

    assert tem_group_add or tem_comentario, (
        "usuário não-root SEM `group_add` do grupo do docker: o core perde o "
        "acesso ao socket e `abrir_mt5` deixa de funcionar. O conserto do "
        "I1 não pode quebrar a abertura do MT5")


def test_i1_lock_de_travamento_nunca_volta():
    """Guarda de regressão: `user: root` explícito reprova.

    O default do Docker JÁ é root quando `user:` está ausente; declarar
    `root` deixa claro que alguém pensou e escolheu errado.
    """
    bloco = _servico_core()
    assert not re.search(r"^\s+user:\s*(root|0|0:0)\s*$", bloco, re.M), (
        "alguém declarou `user: root` explicitamente no core")
