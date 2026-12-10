
from __future__ import annotations

import os

import pytest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
PKG = os.path.join(AQUI, "..", "python", "winbookcore")

def _ler(*partes: str) -> str:
    with open(os.path.join(RAIZ, *partes), encoding="utf-8") as f:
        return f.read()

INVARIANTES_ESTRUTURAIS = [
    (
        "scripts/preflight_coleta.py",
        "core/preflight_coleta.py",
        "eram byte-identicos (249 linhas). Duas copias divergem no primeiro "
        "conserto aplicado em uma so — foi assim que nasceram os dois ThreadTick.",
    ),
    (
        "core/python/winbookcore/adaptadores/coletor.py",
        "core/python/winbookcore/coletor.py",
        "o shim de reexports foi removido (ADR-0013). Se voltar com classes, e "
        "a segunda implementacao de ThreadTick outra vez.",
    ),
]

@pytest.mark.parametrize("dono,copia,motivo", INVARIANTES_ESTRUTURAIS,
                         ids=[c for _, c, _ in INVARIANTES_ESTRUTURAIS])
def test_sem_segunda_copia(dono, copia, motivo):
    assert os.path.exists(os.path.join(RAIZ, dono)), (
        f"o dono `{dono}` sumiu — sem ele a regra nao protege nada "
        f"(motivo original: {motivo})")
    assert not os.path.exists(os.path.join(RAIZ, copia)), (
        f"`{copia}` voltou, e e copia de `{dono}`. Motivo da regra: {motivo}")

NOMES_PROIBIDOS = [
    (
        "core/python/winbookcore/mt5_cliente.py",
        "_copy_ticks_legado",
        "sugere codigo a ser apagado; e o caminho RAPIDO (~5 ms contra "
        "~11.500 ms para 500 ticks). Apagar isto derruba a captura.",
        "renomeado para `_copy_ticks_duas_pontes` em 05/12/2026",
    ),
]

@pytest.mark.parametrize("arquivo,nome,porque,quando",
                         NOMES_PROIBIDOS,
                         ids=[n for _, n, _, _ in NOMES_PROIBIDOS])
def test_nome_que_engana_nao_volta(arquivo, nome, porque, quando):
    assert os.path.exists(os.path.join(RAIZ, arquivo)), (
        f"`{arquivo}` sumiu; a regra sobre `{nome}` ficou sem alvo")
    fonte = _ler(arquivo)
    assert nome not in fonte, (
        f"o nome `{nome}` voltou em `{arquivo}` ({quando}). {porque}")

def test_parar_mantem_referencia_de_thread_viva():
    alvos = [
        ("core/python/winbookcore/banco.py", "def parar(self, prazo=5.0):"),
        ("core/python/winbookcore/infra/watchdog.py",
         "def parar(self, prazo: float = 2.0) -> None:"),
    ]
    for arquivo, assinatura in alvos:
        fonte = _ler(arquivo)
        assert assinatura in fonte, f"`{assinatura}` mudou em `{arquivo}`"
        corpo = fonte.split(assinatura, 1)[1].split("\n    def ", 1)[0]
        assert "is_alive()" in corpo, (
            f"`parar()` em `{arquivo}` faz join(prazo) sem conferir "
            "is_alive(): apagar a referencia deixa a thread viva e orfa")
