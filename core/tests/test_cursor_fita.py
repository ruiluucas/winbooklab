from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.cursor_fita import (  # noqa: E402
    I_FLAGS, I_LAST, I_MS, I_TIME, I_VOL_REAL, CursorFita,
)

T0 = 1_763_600_000

P0 = 10_000_000_000
PASSO_POLL = 50_000_000

def _t(msc: int, last: float = 170_000.0, vol: float = 1.0,
       flags: int = 32, time_s: int = T0) -> tuple:
    return (time_s, last - 5.0, last, last, vol, msc, flags, vol)

def _poll(cur: CursorFita, lote, k: int = 0):
    return cur.novos(lote, agora_ns=P0 + k * PASSO_POLL)

def test_rajada_de_5_no_mesmo_ms_captura_todos():
    cur = CursorFita()
    lote = [
        _t(1000, 170_000, 10),
        _t(1000, 170_005, 5),
        _t(1000, 170_005, 5),
        _t(1000, 170_010, 3),
        _t(1000, 169_995, 7),
    ]
    novos = _poll(cur, lote)
    assert len(novos) == 5, f"rajada inteira tem de passar; veio {len(novos)}"
    assert cur.ultimo_msc == 1000
    assert cur.total == 5

def test_mesmo_lote_no_poll_seguinte_nao_duplica():
    cur = CursorFita()
    lote = [
        _t(1000, 170_000, 10),
        _t(1000, 170_005, 5),
        _t(1000, 170_005, 5),
        _t(1000, 170_010, 3),
        _t(1000, 169_995, 7),
    ]
    assert len(_poll(cur, lote, 0)) == 5
    repetido = _poll(cur, lote, 1)
    assert repetido == [], f"nada novo no lote repetido; veio {len(repetido)}"
    assert cur.total == 5

def test_rajada_que_cresce_entre_polls_pega_so_os_novos():
    cur = CursorFita()
    iniciais = [_t(1000, 170_000, 10), _t(1000, 170_005, 5), _t(1000, 170_010, 3)]
    assert len(_poll(cur, iniciais, 0)) == 3

    crescido = iniciais + [_t(1000, 170_015, 8), _t(1000, 169_990, 4)]
    novos = _poll(cur, crescido, 1)
    assert len(novos) == 2, f"deviam entrar 2 novos; veio {len(novos)}"
    assert [t[I_LAST] for t in novos] == [170_015, 169_990]
    assert cur.total == 5

def test_ultimo_ms_ABERTO_recebe_atrasado_do_poll_seguinte():
    cur = CursorFita()
    assert len(_poll(cur, [_t(1000, 170_000), _t(1001, 170_005)], 0)) == 2
    novos = _poll(cur, [_t(1000, 170_000), _t(1001, 170_005),
                        _t(1001, 170_010)], 1)
    assert [(n[I_MS], n[I_LAST]) for n in novos] == [(1001, 170_010)], (
        "o negócio novo no ms anterior NÃO entrou: o lote represado do feed "
        "é perdido")

def test_reentrega_identica_nao_duplica_mesmo_com_o_ms_ainda_aberto():
    cur = CursorFita()
    lote = [_t(1000, 170_000, 10), _t(1000, 170_005, 5)]
    assert len(_poll(cur, lote, 0)) == 2
    assert _poll(cur, lote, 1) == []
    assert _poll(cur, lote, 2) == []

def test_negocio_de_ms_antigo_e_descartado():
    cur = CursorFita()
    _poll(cur, [_t(2000, 170_000, 1)], 0)
    assert cur.ultimo_msc == 2000

    novos = _poll(cur, [_t(1000, 170_000, 1), _t(2001, 170_005, 2)], 1)
    assert len(novos) == 1
    assert novos[0][I_MS] == 2001

def test_ms_novo_aceita_tudo_mesmo_com_assinatura_repetida():
    cur = CursorFita()
    _poll(cur, [_t(1000, 170_000, 5)], 0)
    novos = _poll(cur, [_t(1001, 170_000, 5)], 1)
    assert len(novos) == 1, "mesmo preço/lote em ms diferente é outro negócio"

def test_once_entrega_varios_ms_a_menos_de_200ms_nao_duplica():
    cur = CursorFita()
    p1 = [_t(1000), _t(1001), _t(1002)]
    assert len(_poll(cur, p1, 0)) == 3
    p2 = p1 + [_t(1003)]
    novos = _poll(cur, p2, 1)
    assert [n[I_MS] for n in novos] == [1003], (
        f"re-entrega duplicou/vazou: {[n[I_MS] for n in novos]}")

def test_dois_identicos_reentregues_com_terceiro_igual_entram_os_tres():
    cur = CursorFita()
    lote = [_t(1000, 170_000, 7)] * 3
    novos = _poll(cur, lote, 0)
    assert len(novos) == 3, f"contagem colapsou idênticos: {len(novos)}"
    assert _poll(cur, lote, 1) == []

def test_sem_agora_ns_o_lote_inteiro_entra_na_primeira_leitura():
    cur = CursorFita()
    lote = [_t(1000), _t(1001)]
    assert len(cur.novos(lote)) == 2
    assert cur.novos(lote) == [], "re-poll idêntico continua deduplicado"

def test_desde_pede_janela_curta_terminando_agora():
    from winbookcore.dominio.cursor_fita import JANELA_PEDIDO_S

    cur = CursorFita(fallback_s=T0)
    assert cur.desde() == T0 - JANELA_PEDIDO_S, "sem leitura: janela no fallback"

    _poll(cur, [_t(1000, time_s=T0)], 0)
    cur.agora_s = T0 + 10
    assert cur.desde() == T0 + 10 - JANELA_PEDIDO_S
    assert cur.desde() > cur.ultimo_time_s - JANELA_PEDIDO_S

def test_cobertura_usa_o_SEGUNDO_DO_DADO_nao_o_relogio():
    cur = CursorFita()
    cur.agora_s = T0 + 100
    _poll(cur, [_t(T0 * 1000 + 2000)], 0)
    cur.atualizar_cobertura()
    assert cur.coberto_ate_s() == T0 + 100, (
        "lote não vazio: o relógio prova que não havia mais nada antes dele")
    assert cur.coberto_s == T0 + 2, (
        f"o piso tem de ser o DADO (T0+2), veio {cur.coberto_s - T0}")

def test_esquecer_zera_na_virada_de_dia():
    cur = CursorFita()
    _poll(cur, [_t(1000)], 0)
    cur.esquecer()
    assert cur.ultimo_msc == 0
    assert cur.desde() == 0
    assert len(_poll(cur, [_t(1000)], 1)) == 1

def test_lote_vazio_nao_mexe_no_cursor():
    cur = CursorFita()
    _poll(cur, [_t(1000)], 0)
    antes = cur.ultimo_msc
    assert _poll(cur, [], 1) == []
    assert cur.ultimo_msc == antes

def test_tick_sem_volume_tambem_passa():
    cur = CursorFita()
    lote = [_t(1000, 170_000, 0, flags=8), _t(1000, 170_005, 0, flags=8)]
    assert len(_poll(cur, lote)) == 2
