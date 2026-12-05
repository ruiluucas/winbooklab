"""Invariantes estruturais: o que já regrediu uma vez não regride de novo.

POR QUE ESTE ARQUIVO EXISTE (05/12/2026)
    Nesta data a mesma classe de erro apareceu três vezes: um componente
    duplicado que ninguém sabia que era duplicado (`preflight_coleta.py`
    byte-idêntico em dois lugares), um nome que descrevia o OPOSTO do que o
    código fazia (`_copy_ticks_legado` era o caminho rápido), e um recurso que
    ficava vivo depois do `parar()` (referência de thread apagada).

    Cada um foi corrigido com o seu teste. Este arquivo generaliza o PADRÃO:
    uma tabela de invariantes, cada uma com escopo e motivo, e um teste só que
    percorre a tabela. Regra sem motivo vira folclore; por isso o motivo é
    obrigatório.

AS DUAS CATEGORIAS (não misturar)
    ESTRUTURAL — dois lugares para o mesmo comportamento. A regra olha o
      SISTEMA (dois arquivos iguais, dois donos do mesmo dado). Vale mesmo que
      o nome dos dois seja legítimo.

    NOMENCLATURA — o identificador mente sobre o que o código faz. A regra olha
      o TEXTO. Uma palavra proibida sem esse motivo seria censura de nome, não
      invariante.

COMO ADICIONAR UMA
    Só vale a pena se o defeito JÁ ACONTECEU e passou despercebido. Um nome
    novo que você achou feio não entra. A linha tem de responder: qual bug isso
    teria pego? Se a resposta for hipotética, não entra.
"""

from __future__ import annotations

import os

import pytest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
PKG = os.path.join(AQUI, "..", "python", "winbookcore")


def _ler(*partes: str) -> str:
    with open(os.path.join(RAIZ, *partes), encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------------------
# ESTRUTURAL: o mesmo comportamento não pode morar em dois lugares.
# (arquivo_que_fica, arquivo_que_nao_pode_existir, motivo)
# ---------------------------------------------------------------------------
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
    """O dono existe, e a cópia não."""
    assert os.path.exists(os.path.join(RAIZ, dono)), (
        f"o dono `{dono}` sumiu — sem ele a regra nao protege nada "
        f"(motivo original: {motivo})")
    assert not os.path.exists(os.path.join(RAIZ, copia)), (
        f"`{copia}` voltou, e e copia de `{dono}`. Motivo da regra: {motivo}")


# ---------------------------------------------------------------------------
# NOMENCLATURA: identificador que mente sobre o que o código faz.
# (arquivo, nome_proibido, o_que_o_nome_sugere_errado, motivo)
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# LIFECYCLE: `join(prazo)` é espera, não garantia. Quem desiste de esperar
# mantém a referência — senão ninguém mais consegue esperar de novo.
# ---------------------------------------------------------------------------
def test_parar_mantem_referencia_de_thread_viva():
    """Guardado por teste de comportamento em `test_lifecycle_recursos.py`.

    Aqui só a forma estrutural: nenhum `parar()` do núcleo pode apagar a
    referência logo depois de um `join` com prazo, sem olhar `is_alive()`.
    """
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
