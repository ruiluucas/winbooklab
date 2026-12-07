"""Falha de aquecimento não vira "falhou: mt5" no painel (07/12/2026).

O SINTOMA
    O painel do winbooklab mostrava, com a captura rodando normalmente:

        fita: LACUNA de 2s (nao recuperavel sem misturar regime de amostragem)
        falhou: mt5

    O MT5 estava vivo (pid presente, `mt5_unico status` com `oficial: 266746`)
    e 86.991 ticks tinham entrado. Ou seja: o alarme era falso.

A CAUSA
    `LigarPonta._aquece()` semeia o dia com o histórico do banco. Se o banco
    falha, o `except` escrevia:

        self.sessao.ponte_erro = f"historico: {_tipo(e)}"

    `ponte_erro` é o campo que o push do WS leva ao app e que `derivar()`
    (app/src/nucleo/operacao.ts:72) transforma em estado `falhou` — com o
    rótulo "falhou: mt5".

    A ordem do `_abrir` deixa este ponto como ÚNICO que suja o campo no
    caminho de sucesso:

        _abrir()  s.ponte_erro = None     <- limpa
                  prepara()               <- ponte OK
                  _aquece()               <- SUJA se o banco falhar
                  iniciar()
                  s.ponte = "ligada"      <- e nada mais limpa

    Como `ponte` fica "ligada", o sistema nunca reabre, nunca repassa por
    `_abrir`, e o erro residual fica no painel para sempre.

MEDIDO
    Banco fora + ponta sã (antes da correção):

        ack: True
        ponte: ligada
        ponte_erro: 'historico: conexao ao banco caiu'

    É exatamente o par que produz "falhou: mt5" com tudo funcionando.

A REGRA
    `ponte_erro` significa falha DA PONTA. Perder o histórico de aquecimento
    degrada a regra nas primeiras janelas, mas a ponta está sã — vai para o
    log, onde é diagnóstico, e não para o painel, onde é alarme.
"""
from __future__ import annotations

import pytest

from winbookcore.aplicacao.ligar_ponta import LigarPonta
from winbookcore.aplicacao.sessao import SessaoA9


class PontaFalsa:
    """Ponta sã: prepara/inicia sem erro."""

    def __init__(self) -> None:
        self.preparou = self.iniciou = False

    def prepara(self):
        self.preparou = True

    def iniciar(self):
        self.iniciou = True

    def parar(self):
        pass

    def reassinar(self, qual: str):
        return {"ok": True, "qual": qual}


def _banco_fora():
    raise RuntimeError("conexao ao banco caiu")


@pytest.fixture()
def monta():
    def _monta(provedor):
        s = SessaoA9()
        lp = LigarPonta(s, PontaFalsa())
        lp.provedor = provedor
        return s, lp
    return _monta


def test_banco_fora_nao_marca_falha_na_ponte(monta):
    """A mordida: sem a correção, `ponte_erro` fica sujo e o app diz "falhou"."""
    s, lp = monta(_banco_fora)
    r = lp.abrir("paper", None)

    assert r["ok"] is True
    assert s.ponte == "ligada"
    assert s.ponte_erro is None, (
        f"ponte ligada com erro residual {s.ponte_erro!r} — o app mostra "
        f"'falhou: mt5' com a captura rodando")


def test_banco_fora_ainda_liga_a_ponta(monta):
    """O aquecimento é acessório: a ponta abre mesmo sem histórico."""
    s, lp = monta(_banco_fora)
    ponta = lp.ponta
    lp.abrir("paper", None)

    assert ponta.preparou is True
    assert ponta.iniciou is True
    assert s.ponte == "ligada"


def test_degradacao_do_aquecimento_vai_para_o_log(monta, caplog):
    """Não é silencioso: vira WARNING, com o motivo."""
    _, lp = monta(_banco_fora)
    with caplog.at_level("WARNING"):
        lp.abrir("paper", None)

    texto = caplog.text
    assert "aquecimento sem historico" in texto
    assert "conexao ao banco caiu" in texto


def test_falha_real_da_ponte_continua_marcando_erro(monta):
    """A guarda de verdade: `prepara()` quebrado TEM que aparecer no painel."""
    def prepara_quebrado():
        raise RuntimeError("ponte fora do ar")

    class PontaRuim(PontaFalsa):
        def prepara(self):
            raise RuntimeError("ponte fora do ar")

    s = SessaoA9()
    lp = LigarPonta(s, PontaRuim())
    lp.provedor = None
    r = lp.abrir("paper", None)

    assert r["ok"] is False
    assert s.ponte == "desligada"
    assert s.ponte_erro is not None
    assert "ponte fora do ar" in s.ponte_erro
