"""A porta da estratégia — o contrato que derrubou o core 3× no boot.

HISTÓRIA (09/12/2026)
    A `EstrategiaNula` foi escrita "de cabeça" com os métodos que o
    coletor chamava. O boot morreu três vezes, cada uma com um erro
    diferente:

        AttributeError: 'EstrategiaNula' object has no attribute 'ponte'
        TypeError: 'bool' object is not callable      (ja_tem_dia)
        TypeError: 'str' object is not callable       (estado)
        'str' object has no attribute 'get'           (ligar devolvia str)

    Nenhum apareceu em teste, porque os 1.236 testes existentes exercitavam
    o COLETOR — que só chama método de dado. O consumidor de boot é outro.

ESTES TESTES PROVAM O CONTRATO POR TIPO, NÃO POR EXISTÊNCIA
    `hasattr` aprova um atributo onde o chamador faz `()`.
    `callable` é a verificação certa, e é o que se usa aqui.
"""
from __future__ import annotations

import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.estrategias.base import EstrategiaNula  # noqa: E402
from winbookcore.portas.estrategia import (  # noqa: E402
    PortaDaEstrategia,
    satisfaz,
)


class _SoAtributos:
    """O erro que derrubou o boot: nomes existem, mas não são chamáveis."""

    nome = "quebrada"
    capacidade_execucao = True
    on_tick = True          # deveria ser método
    on_snapshot = True
    passo = None
    estado = "ligada"       # foi exatamente este o erro real
    zera_dia = True


def test_estrategia_nula_satisfaz_a_porta() -> None:
    n = EstrategiaNula()
    ok, problemas = satisfaz(n)
    assert ok, problemas
    assert isinstance(n, PortaDaEstrategia)


def test_atributo_no_lugar_de_metodo_e_reprovado() -> None:
    """A mordida: `hasattr` passaria, `callable` não.

    Este é o caso literal do boot — `estado` era string e o chamador fazia
    `sessao.estado()`. O teste tem de reprovar.
    """
    ok, problemas = satisfaz(_SoAtributos())
    assert not ok, "o contrato aprovou atributos onde se espera método"
    assert any("estado" in p for p in problemas), problemas
    assert any("on_tick" in p for p in problemas), problemas


def test_a_mensagem_diz_o_tipo_encontrado() -> None:
    """Diagnóstico acionável: 'é bool', não só 'não'."""
    _, problemas = satisfaz(_SoAtributos())
    texto = " ".join(problemas)
    assert "bool" in texto or "str" in texto, (
        f"a mensagem não diz o tipo encontrado: {problemas}")


def test_metodo_faltando_e_apontado_pelo_nome() -> None:
    class SemPasso:
        nome = "x"
        capacidade_execucao = True

        def on_tick(self, *a): ...
        def on_snapshot(self, *a): ...
        def estado(self): return {}
        def zera_dia(self): ...

    ok, problemas = satisfaz(SemPasso())
    assert not ok
    assert any("passo" in p for p in problemas), problemas


def test_estrategia_nula_passo_devolve_none() -> None:
    """Coleta pura não decide. Se `passo` devolvesse intenção, o modo
    'nenhuma' teria estratégia."""
    assert EstrategiaNula().passo() is None


def test_estrategia_nula_estado_e_dict_chamavel() -> None:
    """`estado()` é MÉTODO e devolve dict com os campos que o WS indexa."""
    n = EstrategiaNula()
    assert callable(n.estado)
    e = n.estado()
    assert isinstance(e, dict)
    for campo in ("ativo", "modo", "posicao", "trades", "stats"):
        assert campo in e, f"campo {campo} ausente no estado"


def test_recebe_tick_sem_quebrar() -> None:
    """O caminho quente: 780 on_tick/s não pode lançar."""
    n = EstrategiaNula()
    n.on_tick(1_765_300_000.0, 167_500.0, 1.0, 1)
    n.on_snapshot(None)
    n.zera_dia()
