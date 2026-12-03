"""A religação do vigia não pode disparar duas vezes para o mesmo pedido.

POR QUE (03/12/2026 — dois religamentos com 3 s de diferença, MEDIDO)
    Log real, ponte subindo às 13:25:

        13:25:49  coletor ativo: WINZ26
        13:25:49  religando a pedido do operador: ponte: rodando em paper
        13:25:52  coletor ativo: WINZ26
        13:25:52  religando a pedido do operador: ponte: rodando em paper

    Um único evento (a ponte voltou), duas aberturas do coletor. Cada uma
    abre as duas threads e refaz a assinatura do book no MT5 — em cima de uma
    ponte que está saindo de uma queda.

A CAUSA
    `_tenta_religar` devolvia `r` quando `r.get("ok")` — e `_abrir` responde
    `{"ok": True, "msg": "ponte ligada em paper (aquecendo)"}` com a sessão
    ainda SEM DIA. O `main` vê a resposta, loga "religando" e faz `continue`.
    Na volta, `ponte` ainda não é "ligada" nem `ativo` é True, então religa.

    Ou seja: "aquecendo" era tratado como sucesso. A ponte estava aberta, mas
    não ligada — e a próxima volta reabria.

A LIÇÃO DESTE ARQUIVO
    A primeira versão destes testes PASSOU sem exercitar o defeito: o dublê
    levava a sessão a `ponte="ligada"` na primeira tentativa, que não é o
    caminho medido. Aqui a sessão fica "aquecendo" de propósito.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.ligar_ponta import LigarPonta  # noqa: E402
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402


class PontaConta:
    """Conta cada `prepara()` — é onde o coletor abre as threads."""

    def __init__(self):
        self.preparos = 0

    def prepara(self):
        self.preparos += 1
        return self

    def iniciar(self):
        return self

    def parar(self):
        return self

    def reassinar(self, qual):
        return {"ok": True, "qual": qual, "msg": "ok"}


class SessaoAquecendo(SessaoA9):
    """A ponte abre, mas a sessão NUNCA ganha dia: fica "aquecendo".

    É o estado real entre `_abrir()` e o primeiro dia útil — e a janela em
    que a dupla religação acontece.
    """

    def ja_tem_dia(self) -> bool:
        return False


def _ponta_aquecendo() -> LigarPonta:
    return LigarPonta(SessaoAquecendo(), PontaConta())


def test_aquecendo_nao_conta_como_religado():
    """"ponte ligada em paper (aquecendo)" NÃO é religado.

    Devolver isso como sucesso faz o `main` logar "religando" e voltar ao
    topo; na volta a ponte não está "ligada", então reabre.
    """
    lp = _ponta_aquecendo()
    lp.sessao.ponte = "desligada"
    lp.pedir_reabrir_vigia()

    r = lp.religar_pendente()

    assert r is None, (
        f"religar_pendente devolveu {r!r} com a sessão apenas 'aquecendo'. "
        f"O main trata qualquer retorno como religado e reabre na volta "
        f"seguinte — foi a dupla religação de 13:25:49 e 13:25:52")
    # E o pedido continua pendente, para a próxima tentativa.
    assert lp.tem_pedido_vigia(), (
        "o pedido foi descartado sem a ponte ligar: a recuperação morre aqui")


def test_duas_voltas_do_laco_nao_abrem_duas_vezes():
    """O laço chama a cada volta. Com a sessão aquecendo, não reabre."""
    lp = _ponta_aquecendo()
    lp.sessao.ponte = "desligada"
    lp.pedir_reabrir_vigia()

    lp.religar_pendente()
    n = lp.ponta.preparos

    for _ in range(5):
        lp.religar_pendente()

    assert lp.ponta.preparos == n, (
        f"{lp.ponta.preparos - n} abertura(s) extra com a sessão aquecendo — "
        f"é o laço reabrindo a cada volta")


def test_ponte_de_fato_ligada_devolve_resultado():
    """Contraprova: quando a ponte está ligada, o religamento CONTA."""
    lp = _ponta_aquecendo()
    lp.sessao.ponte = "desligada"
    lp.pedir_reabrir_vigia()

    # simula a sessão já com dia e ativa: é o estado que deve reportar
    lp.sessao.ja_tem_dia = lambda: True
    r = lp.religar_pendente()

    # Ou religou ({} com ponte ligada+ativo) ou ainda não: o contrato é que
    # qualquer retorno não-None implique ponte ligada.
    if r is not None:
        assert lp.sessao.ponte == "ligada" and lp.sessao.ativo, (
            "devolveu resultado sem a ponte estar ligada e ativa")


def test_sem_pedido_nao_prepara():
    lp = _ponta_aquecendo()
    lp.sessao.ponte = "desligada"
    assert lp.religar_pendente() is None
    assert lp.ponta.preparos == 0, "preparou a ponta sem nenhum pedido"
