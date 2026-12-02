"""Risco puro: o que bloqueia, o que zera, e por quê.

POR QUE ESTES TESTES SÃO AGRESSIVOS (02/12/2026)
    Um limite de perda que nunca dispara é pior que não existir: dá a
    sensação de proteção. Cada teste aqui é um cenário em que, sem a regra,
    a exposição ficaria descontrolada.

    Nenhum usa mock: `pode_operar` é função pura de um retrato. Se o teste
    precisa de I/O para exercitar uma regra, a regra está na camada errada.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.dominio.risco import (  # noqa: E402
    FONTE_CORRETORA,
    FONTE_INDISPONIVEL,
    LimitesRisco,
    RetratoRisco,
    deve_fechar_posicao,
    pode_operar,
)


def _retrato(**kw) -> RetratoRisco:
    """Retrato saudável por padrão; cada teste estraga UM campo."""
    base = dict(
        resultado_dia_pts=0.0,
        resultado_posicao_pts=0.0,
        exposicao_contratos=1.0,
        perdas_consecutivas=0,
        idade_dado_s=0.1,
        fonte=FONTE_CORRETORA,
        preco_referencia=178000.0,
        tem_indeterminada=False,
    )
    base.update(kw)
    return RetratoRisco(**base)


LIM = LimitesRisco()


# ------------------------------------------------------------------ feliz
def test_estado_saudavel_permite_operar():
    d = pode_operar(_retrato(), LIM)
    assert d.permitido and d.regras == []


# ------------------------------------------------------- perda do dia
def test_perda_do_dia_no_limite_zeta_e_bloqueia():
    """EXATAMENTE no limite já dispara — não é 'passou disso'.

    Risco de borda: usar `<` em vez de `<=` deixa operar um round-trip inteiro
    (10,06 pts) além do limite declarado.
    """
    d = pode_operar(_retrato(resultado_dia_pts=-300.0), LIM)
    assert not d.permitido
    assert d.zerar, "perda estourada tem de zerar, nao so parar de entrar"
    assert "perda_dia" in d.regras


def test_perda_do_dia_considera_aberta_nao_so_realizada():
    """O número tem de ser realizado + aberto.

    Se `resultado_dia_pts` ignorasse a posição aberta, um prejuízo flutuante
    grande passaria despercebido até virar realizado — tarde demais.
    """
    # -250 realizado, -80 aberto = -330 -> estoura
    realizado, aberto = -250.0, -80.0
    d = pode_operar(_retrato(resultado_dia_pts=realizado + aberto), LIM)
    assert not d.permitido and d.zerar


def test_perda_do_dia_abaixo_do_limite_nao_dispara():
    d = pode_operar(_retrato(resultado_dia_pts=-299.9), LIM)
    assert d.permitido


# ----------------------------------------------------- P&L indisponível
def test_pnl_indisponivel_bloqueia_sem_zerar():
    """Cegueira bloqueia entrada, mas NÃO fecha posição.

    Zerar por falha de instrumentação realiza perda que não era necessária:
    o mercado pode estar a favor, só a leitura falhou.
    """
    d = pode_operar(_retrato(fonte=FONTE_INDISPONIVEL), LIM)
    assert not d.permitido
    assert not d.zerar, (
        "zerou a posicao porque o P&L nao veio — realizou perda por falha "
        "de leitura, nao por risco")
    assert "pnl_indisponivel" in d.regras


def test_pnl_none_com_fonte_corretora_bloqueia():
    d = pode_operar(_retrato(resultado_dia_pts=None), LIM)
    assert not d.permitido and not d.zerar


# --------------------------------------------------------- exposição
def test_exposicao_acima_do_limite_zera():
    d = pode_operar(_retrato(exposicao_contratos=5.0), LIM)
    assert not d.permitido and d.zerar
    assert "exposicao" in d.regras


def test_exposicao_no_limite_permite():
    d = pode_operar(_retrato(exposicao_contratos=4.0), LIM)
    assert d.permitido


# ------------------------------------------------ dado velho/ausente
def test_dado_velho_bloqueia_entrada_mas_nao_zera():
    """Dado velho é problema de coleta, não de exposição."""
    d = pode_operar(_retrato(idade_dado_s=5.0), LIM)
    assert not d.permitido
    assert not d.zerar
    assert "dado_velho" in d.regras


def test_dado_ausente_bloqueia():
    d = pode_operar(_retrato(idade_dado_s=None), LIM)
    assert not d.permitido and "dado_ausente" in d.regras


# --------------------------------------------- perdas consecutivas
def test_perdas_consecutivas_pausam():
    d = pode_operar(_retrato(perdas_consecutivas=3), LIM)
    assert not d.permitido and not d.zerar
    assert "perdas_consecutivas" in d.regras


# ------------------------------------------- ordem indeterminada
def test_ordem_indeterminada_bloqueia_novas_entradas():
    """A proteção contra duplicidade, na camada de risco.

    Com resultado desconhecido, abrir outra posição pode dobrar a exposição
    real sem que ninguém saiba.
    """
    d = pode_operar(_retrato(tem_indeterminada=True), LIM)
    assert not d.permitido
    assert "ordem_indeterminada" in d.regras


# -------------------------------------------------- perda da posição
def test_posicao_no_limite_de_perda_manda_fechar():
    d = deve_fechar_posicao(_retrato(resultado_posicao_pts=-120.0), LIM)
    assert not d.permitido and d.zerar
    assert "perda_posicao" in d.regras


def test_posicao_sem_pnl_nao_fecha_as_cegas():
    d = deve_fechar_posicao(_retrato(resultado_posicao_pts=None), LIM)
    assert d.permitido, (
        "fechou a posicao sem saber o P&L dela — realizou perda por falha "
        "de leitura")


def test_limites_none_desligam_a_regra():
    """`None` desliga. Um limite em que o operador não mexeu não pode
    disparar sozinho."""
    solto = LimitesRisco(perda_dia_pts=None, exposicao_max_contratos=None,
                         idade_dado_max_s=None,
                         perdas_consecutivas_max=None)
    d = pode_operar(_retrato(resultado_dia_pts=-9999.0,
                             exposicao_contratos=99.0,
                             idade_dado_s=999.0,
                             perdas_consecutivas=99), solto)
    assert d.permitido
