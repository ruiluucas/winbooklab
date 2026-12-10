from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
COMPOSE = RAIZ / "docker-compose.yml"

def _servico_core() -> str:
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
    bloco = _servico_core()
    if "docker.sock" not in bloco:
        return

    m = re.search(r"^\s+user:\s*(\S+)", bloco, re.M)
    if not m:
        return

    tem_group_add = re.search(r"group_add", bloco) is not None
    tem_comentario = re.search(
        r"group_add|gid", bloco, re.I) is not None

    assert tem_group_add or tem_comentario, (
        "usuário não-root SEM `group_add` do grupo do docker: o core perde o "
        "acesso ao socket e `abrir_mt5` deixa de funcionar. O conserto do "
        "I1 não pode quebrar a abertura do MT5")

def test_i1_lock_de_travamento_nunca_volta():
    bloco = _servico_core()
    assert not re.search(r"^\s+user:\s*(root|0|0:0)\s*$", bloco, re.M), (
        "alguém declarou `user: root` explicitamente no core")
