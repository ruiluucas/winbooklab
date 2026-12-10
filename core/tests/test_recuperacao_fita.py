from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.dominio.recuperacao_fita import (  # noqa: E402
    CursorDeRecuperacao,
    Intervalo,
)

def test_queda_de_30s_gera_pedido_de_30s():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    rec = c.planejar(1030)

    assert rec.precisa_pedir, (
        "a queda não gerou pedido de recuperação — é o buraco original")
    total = sum(i.duracao_s for i in rec.intervalos)
    assert total == 29, f"pediu {total}s de um intervalo [1001,1030]"
    assert rec.cobertura_completa

def test_esquecer_NAO_zera_a_cobertura():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    c.esquecer()
    assert c.ultimo_coberto_s == 1000, (
        "esquecer() zerou a cobertura — volta o buraco silencioso")

def test_queda_de_60s_dividida_em_pedacos():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    rec = c.planejar(1060, tamanho_pedaco_s=20)

    assert len(rec.intervalos) == 3
    assert sum(i.duracao_s for i in rec.intervalos) == 59
    for a, b in zip(rec.intervalos, rec.intervalos[1:]):
        assert a.ate_s == b.de_s

def test_queda_curta_nao_gera_pedido():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    rec = c.planejar(1001, minimo_s=2)
    assert not rec.precisa_pedir

def test_sem_referencia_nao_inventa_intervalo():
    c = CursorDeRecuperacao()
    rec = c.planejar(1000)
    assert not rec.precisa_pedir
    assert not rec.lacunas, (
        "declarou lacuna sem nunca ter coberto — isso é o início, não falha")

def test_marcar_coberto_nunca_anda_para_tras():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    c.marcar_coberto(900)
    assert c.ultimo_coberto_s == 1000

def test_queda_maior_que_o_teto_declara_lacuna():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    rec = c.planejar(1000 + 7200, janela_max_s=3600)

    assert rec.lacunas, "não declarou a parte irrecuperável"
    assert not rec.cobertura_completa
    assert rec.motivo_lacuna, "lacuna sem motivo escrito"
    assert rec.precisa_pedir

def test_lacuna_tem_o_tamanho_certo():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    rec = c.planejar(1000 + 7200, janela_max_s=3600)

    lacuna = rec.lacunas[0]
    recuperavel = sum(i.duracao_s for i in rec.intervalos)
    assert lacuna.duracao_s + recuperavel == 7199, (
        f"lacuna {lacuna.duracao_s} + recuperavel {recuperavel} != 7199 — "
        f"segundo sumindo da conta")

def test_confirmar_avanca_a_cobertura():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    c.planejar(1030)
    c.confirmar(1030)

    assert c.ultimo_coberto_s == 1030
    assert c.segundos_recuperados == 30
    assert not c.planejar(1030).precisa_pedir

def test_confirmar_parcial_nao_pula_buraco():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    c.confirmar(1010)
    rec = c.planejar(1030)
    assert sum(i.duracao_s for i in rec.intervalos) == 19

def test_metricas_de_recuperacao_e_lacuna():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    c.confirmar(1050)
    c.planejar(1050 + 7200, janela_max_s=3600)

    d = c.como_dict()
    assert d["segundos_recuperados"] == 50
    assert d["segundos_lacuna"] > 0

def test_intervalo_vazio_nao_divide():
    assert Intervalo(100, 100).pedacos(10) == [Intervalo(100, 100)]

def test_intervalo_menor_que_o_pedaco_fica_inteiro():
    p = Intervalo(100, 105).pedacos(60)
    assert p == [Intervalo(100, 105)]

def test_pedacos_cobrem_sem_buraco_nem_sobreposicao():
    p = Intervalo(0, 100).pedacos(30)
    assert sum(i.duracao_s for i in p) == 100
    for a, b in zip(p, p[1:]):
        assert a.ate_s == b.de_s

def test_pedaco_cabe_no_lote_no_pior_caso_medido():
    from winbookcore.dominio.recuperacao_fita import (
        LOTE_RECUPERACAO,
        PEDACO_RECUPERACAO_S,
    )

    PICO_MEDIDO_TICKS_S = 2_318
    pior = PEDACO_RECUPERACAO_S * PICO_MEDIDO_TICKS_S

    assert pior <= LOTE_RECUPERACAO, (
        f"pedaço de {PEDACO_RECUPERACAO_S}s no pico de {PICO_MEDIDO_TICKS_S} "
        f"ticks/s = {pior} linhas > lote {LOTE_RECUPERACAO}: truncaria sem "
        f"avisar")

def test_lote_nao_excede_o_que_a_ponte_responde():
    from winbookcore.dominio.recuperacao_fita import LOTE_RECUPERACAO

    assert LOTE_RECUPERACAO <= 20_000, (
        f"lote {LOTE_RECUPERACAO}: medido que 60.000 estoura o timeout do "
        f"RPyC pela ponte e trava o laço por 60 s")
