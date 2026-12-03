"""Cursor de recuperação: o intervalo da queda não pode desaparecer.

POR QUE (03/12/2026 — achado B da revisão da coleta)
    `ThreadTick._run_janela`, no `except ErroDeFonte`, chama
    `cursor.esquecer()`. E `desde()` pede `agora - 1 s`. Então, após uma
    queda:

        ponte cai 30 s -> cursor zera -> consulta volta ao ÚLTIMO segundo
        -> os 30 s nunca são pedidos -> ~11.550 negócios a 385/s
        -> `tick_ok` volta a True -> NADA acusa

    Medido: o MT5 TEM o histórico e é barato (60 s em 151 ms, 180 s em
    503 ms). Não recuperar é escolha, não limitação.

    Cada teste abaixo é um jeito de o buraco passar em silêncio.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.dominio.recuperacao_fita import (  # noqa: E402
    CursorDeRecuperacao,
    Intervalo,
)


# -------------------------------------------------------- o caso central
def test_queda_de_30s_gera_pedido_de_30s():
    """O cenário do defeito, direto."""
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    # ponte cai; nada de `marcar_coberto` por 30 s
    rec = c.planejar(1030)

    assert rec.precisa_pedir, (
        "a queda não gerou pedido de recuperação — é o buraco original")
    # `marcar_coberto(1000)` = o segundo 1000 está coberto, então falta
    # [1001, 1030] = 29 s. Fronteira inclusiva no que já foi coberto.
    total = sum(i.duracao_s for i in rec.intervalos)
    assert total == 29, f"pediu {total}s de um intervalo [1001,1030]"
    assert rec.cobertura_completa


def test_esquecer_NAO_zera_a_cobertura():
    """A linha que causava o problema: `esquecer()` apagava tudo.

    Ele continua existindo (o cursor operacional precisa ser descartado),
    mas não pode zerar a memória de ONDE a coleta parou.
    """
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    c.esquecer()
    assert c.ultimo_coberto_s == 1000, (
        "esquecer() zerou a cobertura — volta o buraco silencioso")


def test_queda_de_60s_dividida_em_pedacos():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    rec = c.planejar(1060, tamanho_pedaco_s=20)

    # [1001, 1060] = 59 s -> 3 pedaços de 20, 20, 19
    assert len(rec.intervalos) == 3
    assert sum(i.duracao_s for i in rec.intervalos) == 59
    # Sem sobreposição nem buraco entre pedaços.
    for a, b in zip(rec.intervalos, rec.intervalos[1:]):
        assert a.ate_s == b.de_s


# -------------------------------------------------- quando NÃO recuperar
def test_queda_curta_nao_gera_pedido():
    """1 s de atraso o poll normal cobre; round-trip seria desperdício."""
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    rec = c.planejar(1001, minimo_s=2)
    assert not rec.precisa_pedir


def test_sem_referencia_nao_inventa_intervalo():
    """Começo de sessão: nunca cobriu nada, não há buraco a declarar."""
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


# ------------------------------------------------------- lacuna declarada
def test_queda_maior_que_o_teto_declara_lacuna():
    """Recuperar tudo nem sempre é possível. A lacuna é DITA, não escondida."""
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    # queda de 2 h, teto de 1 h
    rec = c.planejar(1000 + 7200, janela_max_s=3600)

    assert rec.lacunas, "não declarou a parte irrecuperável"
    assert not rec.cobertura_completa
    assert rec.motivo_lacuna, "lacuna sem motivo escrito"
    # A parte recuperável continua sendo pedida.
    assert rec.precisa_pedir


def test_lacuna_tem_o_tamanho_certo():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    rec = c.planejar(1000 + 7200, janela_max_s=3600)

    # O que faltava era [1001, 8200] = 7199 s (o segundo 1000 estava coberto).
    lacuna = rec.lacunas[0]
    recuperavel = sum(i.duracao_s for i in rec.intervalos)
    assert lacuna.duracao_s + recuperavel == 7199, (
        f"lacuna {lacuna.duracao_s} + recuperavel {recuperavel} != 7199 — "
        f"segundo sumindo da conta")


# ------------------------------------------------------------ confirmação
def test_confirmar_avanca_a_cobertura():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    c.planejar(1030)
    c.confirmar(1030)

    assert c.ultimo_coberto_s == 1030
    assert c.segundos_recuperados == 30
    # E logo depois não há mais nada a pedir.
    assert not c.planejar(1030).precisa_pedir


def test_confirmar_parcial_nao_pula_buraco():
    """Se a recuperação falhou no meio, a cobertura para onde parou."""
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    c.confirmar(1010)                        # cobriu até 1010 inclusive
    rec = c.planejar(1030)
    # falta [1011, 1030] = 19 s
    assert sum(i.duracao_s for i in rec.intervalos) == 19


# ----------------------------------------------------------------- métrica
def test_metricas_de_recuperacao_e_lacuna():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1000)
    c.confirmar(1050)                       # 50 s: de 1000 a 1050
    c.planejar(1050 + 7200, janela_max_s=3600)

    d = c.como_dict()
    assert d["segundos_recuperados"] == 50
    assert d["segundos_lacuna"] > 0


# ------------------------------------------------------------ Intervalo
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


# ------------------------------------- orçamento: não travar o coletor
def test_pedaco_cabe_no_lote_no_pior_caso_medido():
    """Um pedaço de recuperação não pode truncar nem estourar timeout.

    MEDIDO 03/12/2026 — o primeiro teste de fogo com a ponte de verdade:
    `LOTE_RECUPERACAO=60_000` devolveu `copy_ticks_from no Wine: result
    expired`, o laço ficou 60.000 ms travado (`ciclo=60000.64ms`), o
    watchdog disparou e a captura parou. Contradição: a recuperação que
    existe para tapar buraco CAUSOU um.

    O pico medido foi 2.318 ticks/s. Este teste é a conta que faltou fazer
    antes de escolher a constante.
    """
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
    """10.000 em 76 ms. 60.000 estourou o timeout de 60 s do RPyC."""
    from winbookcore.dominio.recuperacao_fita import LOTE_RECUPERACAO

    assert LOTE_RECUPERACAO <= 20_000, (
        f"lote {LOTE_RECUPERACAO}: medido que 60.000 estoura o timeout do "
        f"RPyC pela ponte e trava o laço por 60 s")
