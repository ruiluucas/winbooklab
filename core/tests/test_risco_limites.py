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

def test_estado_saudavel_permite_operar():
    d = pode_operar(_retrato(), LIM)
    assert d.permitido and d.regras == []

def test_perda_do_dia_no_limite_zeta_e_bloqueia():
    d = pode_operar(_retrato(resultado_dia_pts=-300.0), LIM)
    assert not d.permitido
    assert d.zerar, "perda estourada tem de zerar, nao so parar de entrar"
    assert "perda_dia" in d.regras

def test_perda_do_dia_considera_aberta_nao_so_realizada():
    realizado, aberto = -250.0, -80.0
    d = pode_operar(_retrato(resultado_dia_pts=realizado + aberto), LIM)
    assert not d.permitido and d.zerar

def test_perda_do_dia_abaixo_do_limite_nao_dispara():
    d = pode_operar(_retrato(resultado_dia_pts=-299.9), LIM)
    assert d.permitido

def test_pnl_indisponivel_bloqueia_sem_zerar():
    d = pode_operar(_retrato(fonte=FONTE_INDISPONIVEL), LIM)
    assert not d.permitido
    assert not d.zerar, (
        "zerou a posicao porque o P&L nao veio — realizou perda por falha "
        "de leitura, nao por risco")
    assert "pnl_indisponivel" in d.regras

def test_pnl_none_com_fonte_corretora_bloqueia():
    d = pode_operar(_retrato(resultado_dia_pts=None), LIM)
    assert not d.permitido and not d.zerar

def test_exposicao_acima_do_limite_zera():
    d = pode_operar(_retrato(exposicao_contratos=5.0), LIM)
    assert not d.permitido and d.zerar
    assert "exposicao" in d.regras

def test_exposicao_no_limite_permite():
    d = pode_operar(_retrato(exposicao_contratos=4.0), LIM)
    assert d.permitido

def test_dado_velho_bloqueia_entrada_mas_nao_zera():
    d = pode_operar(_retrato(idade_dado_s=5.0), LIM)
    assert not d.permitido
    assert not d.zerar
    assert "dado_velho" in d.regras

def test_dado_ausente_bloqueia():
    d = pode_operar(_retrato(idade_dado_s=None), LIM)
    assert not d.permitido and "dado_ausente" in d.regras

def test_perdas_consecutivas_pausam():
    d = pode_operar(_retrato(perdas_consecutivas=3), LIM)
    assert not d.permitido and not d.zerar
    assert "perdas_consecutivas" in d.regras

def test_ordem_indeterminada_bloqueia_novas_entradas():
    d = pode_operar(_retrato(tem_indeterminada=True), LIM)
    assert not d.permitido
    assert "ordem_indeterminada" in d.regras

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
    solto = LimitesRisco(perda_dia_pts=None, exposicao_max_contratos=None,
                         idade_dado_max_s=None,
                         perdas_consecutivas_max=None)
    d = pode_operar(_retrato(resultado_dia_pts=-9999.0,
                             exposicao_contratos=99.0,
                             idade_dado_s=999.0,
                             perdas_consecutivas=99), solto)
    assert d.permitido
