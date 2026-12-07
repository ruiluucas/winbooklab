"""O lançador do app não notifica na abertura normal (07/12/2026).

O PEDIDO
    "não entendo o porquê de aparecer notificações quando o app abre… acho
     inútil"

O QUE EXISTIA
    `app/launch.sh` disparava `notify-send -u low` em dois pontos do caminho
    NORMAL de abertura:

        "Instalando Electron (primeira vez)…"   (primeira abertura, raro)
        "Reconstruindo o renderer…"             (TODA vez que src/ mudou)

    O segundo é o que o dono via todo dia: qualquer edição de .ts/.tsx/.css
    faz o `precisa_build` dar verdadeiro, e aí a abertura notifica. Ele abriu
    o app para operar e recebeu um aviso de build.

    Medido em 07/12: depois de uma sessão de consertos em `app/src/`, cada
    abertura notificava. Após remover os dois `notify-send` informativos,
    a mesma abertura (app sobe, ESTAB em 8765) não gera nenhuma notificação —
    `journalctl --user --since '-60 seconds'` volta vazio.

A REGRA
    Abertura normal: SILÊNCIO. O que acontece fica em
    `logs/app-launch.log`, que é diagnóstico.

    Falha de abertura: notifica. `fora()` é o único `notify-send` que
    sobrou, e é o caso em que ele tem função — se a janela não abre, a
    notificação do sistema é a única coisa que o operador vê (o terminal do
    launcher pode estar invisível).

POR QUE TESTE DE TEXTO E NÃO DE EXECUÇÃO
    Disparar `launch.sh` num teste abriria uma janela Electron e dependeria
    de display. O contrato que interessa é verificável lendo o script: quais
    chamadas a `notify-send` existem e em que função estão.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

LAUNCH = Path(__file__).resolve().parents[1] / "launch.sh"


@pytest.fixture(scope="module")
def texto() -> str:
    assert LAUNCH.exists(), f"launch.sh não encontrado em {LAUNCH}"
    return LAUNCH.read_text(encoding="utf-8")


def _chamadas(texto: str) -> list[str]:
    """Todas as linhas que CHAMAM notify-send (ignora `command -v` e comentário)."""
    out = []
    for linha in texto.splitlines():
        crua = linha.strip()
        if crua.startswith("#"):
            continue
        # `command -v notify-send` é teste de existência, não chamada.
        if re.search(r"^\s*[^#\n]*notify-send\s+-", linha):
            out.append(crua)
    return out


def test_nao_notifica_reconstrucao_do_renderer(texto: str):
    """A que o dono via todo dia: build do renderer não é assunto do operador."""
    for linha in texto.splitlines():
        crua = linha.strip()
        if crua.startswith("#"):
            continue          # o comentário cita a string removida de propósito
        assert "Reconstruindo o renderer" not in linha, (
            "a notificação de build voltou: qualquer edição em src/ faz a "
            "abertura avisar o operador, que pediu para não avisar")


def test_nao_notifica_instalacao_do_electron(texto: str):
    for linha in texto.splitlines():
        crua = linha.strip()
        if crua.startswith("#"):
            continue
        assert "Instalando Electron" not in linha, (
            "a notificação de instalação voltou — é diagnóstico, vai para o log")


def test_so_resta_a_notificacao_de_falha(texto: str):
    """Exatamente uma chamada, dentro de `fora()` (o caminho de erro)."""
    chamadas = _chamadas(texto)
    assert len(chamadas) == 1, (
        f"esperava 1 notificação (a de falha), achei {len(chamadas)}:\n"
        + "\n".join(chamadas))

    # A única chamada tem que estar dentro de `fora()`.
    m = re.search(r"^fora\(\)\s*\{(.*?)^\}", texto, re.M | re.S)
    assert m, "função `fora()` não encontrada"
    assert "notify-send" in m.group(1), (
        "a notificação de falha saiu de `fora()` — sem ela, uma janela que não "
        "abre fica invisível para o operador")


def test_falha_continua_saindo_com_codigo_de_erro(texto: str):
    """A notificação de falha não pode ter engolido o `exit 1`."""
    m = re.search(r"^fora\(\)\s*\{(.*?)^\}", texto, re.M | re.S)
    bloco = m.group(1) if m else ""
    assert "exit 1" in bloco, "`fora()` precisa terminar com `exit 1`"
