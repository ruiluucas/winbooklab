from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.dominio.execucao import (  # noqa: E402
    DESCONHECIDO,
    EXCESSO,
    NADA,
    PARCIAL,
    TUDO,
    classifica,
)

def test_execucao_completa():
    e = classifica(5.0, 5.0, 178000.0)
    assert e.tipo == TUDO
    assert e.adotar_volume == 5.0
    assert not e.precisa_atencao

def test_um_contrato_completo_nao_dispara_alarme():
    e = classifica(1.0, 1.0, 178000.0)
    assert e.tipo == TUDO
    assert not e.precisa_atencao

def test_parcial_adota_o_volume_REAL_nao_o_pedido():
    e = classifica(5.0, 2.0, 178000.0)
    assert e.tipo == PARCIAL
    assert e.adotar_volume == 2.0, (
        "adotou o volume PEDIDO — stop e alvo passariam a proteger 5 "
        "contratos quando existem 2")
    assert e.precisa_atencao

def test_parcial_avisa_que_o_restante_nao_e_reenviado():
    e = classifica(5.0, 2.0, 178000.0)
    assert "reenviado" in e.motivo

def test_parcial_de_fracoes():
    e = classifica(3.0, 1.5, 178000.0)
    assert e.tipo == PARCIAL and e.adotar_volume == 1.5

def test_nada_executado_nao_adota():
    e = classifica(1.0, 0.0, None)
    assert e.tipo == NADA
    assert e.adotar_volume is None

def test_volume_ausente_nao_e_zero():
    e = classifica(5.0, None, 178000.0)
    assert e.tipo == DESCONHECIDO
    assert e.adotar_volume is None
    assert "nao informou" in e.motivo

def test_executou_volume_sem_preco_e_desconhecido():
    e = classifica(5.0, 3.0, None)
    assert e.tipo == DESCONHECIDO
    assert e.adotar_volume is None

def test_preco_zero_tambem_invalida():
    e = classifica(5.0, 3.0, 0.0)
    assert e.tipo == DESCONHECIDO

def test_excesso_nao_adota_em_silencio():
    e = classifica(2.0, 5.0, 178000.0)
    assert e.tipo == EXCESSO
    assert e.adotar_volume is None
    assert e.precisa_atencao

def test_volume_invalido_nao_quebra():
    for ruim in ("abc", None, object()):
        e = classifica(ruim, 1.0, 178000.0)
        assert e.tipo == DESCONHECIDO
        assert e.adotar_volume is None

def test_volume_executado_invalido_nao_quebra():
    for ruim in ("abc", object()):
        e = classifica(1.0, ruim, 178000.0)
        assert e.tipo == DESCONHECIDO

def test_volume_negativo_e_desconhecido():
    e = classifica(1.0, -3.0, 178000.0)
    assert e.tipo == DESCONHECIDO

def test_ruido_de_float_nao_vira_parcial():
    e = classifica(3.0, 3.0000000001, 178000.0)
    assert e.tipo == TUDO, "ruido de float classificado como execucao parcial"

def test_um_contrato_batido_como_float():
    e = classifica(1.0, 0.9999999999, 178000.0)
    assert e.tipo == TUDO, "1.0 lido como parcial por erro de representacao"
