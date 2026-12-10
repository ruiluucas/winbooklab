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
    out = []
    for linha in texto.splitlines():
        crua = linha.strip()
        if crua.startswith("#"):
            continue
        if re.search(r"^\s*[^#\n]*notify-send\s+-", linha):
            out.append(crua)
    return out

def test_nao_notifica_reconstrucao_do_renderer(texto: str):
    for linha in texto.splitlines():
        crua = linha.strip()
        if crua.startswith("#"):
            continue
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
    chamadas = _chamadas(texto)
    assert len(chamadas) == 1, (
        f"esperava 1 notificação (a de falha), achei {len(chamadas)}:\n"
        + "\n".join(chamadas))

    m = re.search(r"^fora\(\)\s*\{(.*?)^\}", texto, re.M | re.S)
    assert m, "função `fora()` não encontrada"
    assert "notify-send" in m.group(1), (
        "a notificação de falha saiu de `fora()` — sem ela, uma janela que não "
        "abre fica invisível para o operador")

def test_falha_continua_saindo_com_codigo_de_erro(texto: str):
    m = re.search(r"^fora\(\)\s*\{(.*?)^\}", texto, re.M | re.S)
    bloco = m.group(1) if m else ""
    assert "exit 1" in bloco, "`fora()` precisa terminar com `exit 1`"
