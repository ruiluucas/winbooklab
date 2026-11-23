"""Cursor da fita: rajada no mesmo milissegundo sem perda e sem duplicata.

O QUE ESTES TESTES PROVAM
    1. rajada de 5 negócios no MESMO `time_msc` — inclusive 2 com preço e
       lote idênticos — é capturada 100%;
    2. o poll seguinte devolve o mesmo lote (o MT5 faz isso) e NADA é
       duplicado;
    3. se a rajada cresce entre dois polls, só os novos entram;
    4. negócio antigo que reaparece na janela é descartado;
    5. a virada de dia não arrasta estado.

O DEFEITO QUE ISSO SUBSTITUI
    `adaptadores/coletor.py` fazia `if t.time_msc != ant: continue`. Dois
    negócios no mesmo ms → o segundo era descartado. Numa varredura de book
    isso apaga justamente a agressão que interessa.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.cursor_fita import (  # noqa: E402
    I_FLAGS, I_LAST, I_MS, I_TIME, I_VOL_REAL, CursorFita,
)

T0 = 1_763_600_000          # segundo epoch qualquer (2025-11-19)


def _t(msc: int, last: float = 170_000.0, vol: float = 1.0,
       flags: int = 32, time_s: int = T0) -> tuple:
    """Tupla no formato da ponte: (time,bid,ask,last,volume,time_msc,flags,volume_real)."""
    return (time_s, last - 5.0, last, last, vol, msc, flags, vol)


def test_rajada_de_5_no_mesmo_ms_captura_todos():
    """5 negócios no mesmo ms, 2 deles idênticos: entram os 5."""
    cur = CursorFita()
    lote = [
        _t(1000, 170_000, 10),
        _t(1000, 170_005, 5),
        _t(1000, 170_005, 5),      # idêntico ao anterior — negócio DIFERENTE
        _t(1000, 170_010, 3),
        _t(1000, 169_995, 7),
    ]
    novos = cur.novos(lote)
    assert len(novos) == 5, f"rajada inteira tem de passar; veio {len(novos)}"
    assert cur.ultimo_msc == 1000
    assert cur.total == 5


def test_mesmo_lote_no_poll_seguinte_nao_duplica():
    """O MT5 devolve o mesmo lote de novo; nada pode ser recapturado."""
    cur = CursorFita()
    lote = [
        _t(1000, 170_000, 10),
        _t(1000, 170_005, 5),
        _t(1000, 170_005, 5),
        _t(1000, 170_010, 3),
        _t(1000, 169_995, 7),
    ]
    assert len(cur.novos(lote)) == 5
    repetido = cur.novos(lote)
    assert repetido == [], f"nada novo no lote repetido; veio {len(repetido)}"
    assert cur.total == 5


def test_rajada_que_cresce_entre_polls_pega_so_os_novos():
    """3 no primeiro poll, 5 no segundo (mesmo ms): entram só os 2 novos."""
    cur = CursorFita()
    iniciais = [_t(1000, 170_000, 10), _t(1000, 170_005, 5), _t(1000, 170_010, 3)]
    assert len(cur.novos(iniciais)) == 3

    crescido = iniciais + [_t(1000, 170_015, 8), _t(1000, 169_990, 4)]
    novos = cur.novos(crescido)
    assert len(novos) == 2, f"deviam entrar 2 novos; veio {len(novos)}"
    assert [t[I_LAST] for t in novos] == [170_015, 169_990]
    assert cur.total == 5


def test_negocio_de_ms_antigo_e_descartado():
    """Lote com ms anterior ao último consumido não volta."""
    cur = CursorFita()
    cur.novos([_t(2000, 170_000, 1)])
    assert cur.ultimo_msc == 2000

    novos = cur.novos([_t(1000, 170_000, 1), _t(2001, 170_005, 2)])
    assert len(novos) == 1
    assert novos[0][I_MS] == 2001


def test_ms_novo_aceita_tudo_mesmo_com_assinatura_repetida():
    """Mesma assinatura em OUTRO ms é negócio novo, não repetição."""
    cur = CursorFita()
    cur.novos([_t(1000, 170_000, 5)])
    novos = cur.novos([_t(1001, 170_000, 5)])
    assert len(novos) == 1, "mesmo preço/lote em ms diferente é outro negócio"


def test_desde_pede_janela_curta_terminando_agora():
    """A busca é uma janela curta que termina no relógio do SERVIDOR.

    HISTÓRICO (23/11/2026 — coleta travava em ~500 negócios)
        Tentativa 1: `T0 - 1` ("1 s de folga"). Com poll de 50 ms o último
        negócio tem menos de 1 s, então a janela nunca avançava.

        Tentativa 2: `T0` (segundo do último aceito). Pior: com
        `COUNT_TICKS=500`, o MT5 devolve os 500 negócios MAIS ANTIGOS a partir
        daquele segundo. Num pico há mais de 500 no mesmo segundo — os novos
        ficam no fim da lista, `novos()` descarta tudo, o cursor não avança.
        Medido: 500 ticks e congelamento, sem erro.

        Agora: janela de `JANELA_PEDIDO_S` terminando em `agora_s` (o relógio
        do servidor, atualizado a cada poll). Nunca satura e sempre inclui o
        negócio mais recente.
    """
    from winbookcore.dominio.cursor_fita import JANELA_PEDIDO_S

    cur = CursorFita(fallback_s=T0)
    assert cur.desde() == T0 - JANELA_PEDIDO_S, "sem leitura: janela no fallback"

    cur.novos([_t(1000, time_s=T0)])
    cur.agora_s = T0 + 10
    assert cur.desde() == T0 + 10 - JANELA_PEDIDO_S
    # o segundo do último negócio NÃO manda mais: manda o relógio
    assert cur.desde() > cur.ultimo_time_s - JANELA_PEDIDO_S


def test_esquecer_zera_na_virada_de_dia():
    cur = CursorFita()
    cur.novos([_t(1000)])
    cur.esquecer()
    assert cur.ultimo_msc == 0
    assert cur.desde() == 0
    # o mesmo negócio é aceito de novo: novo pregão, nova sessão
    assert len(cur.novos([_t(1000)])) == 1


def test_lote_vazio_nao_mexe_no_cursor():
    cur = CursorFita()
    cur.novos([_t(1000)])
    antes = cur.ultimo_msc
    assert cur.novos([]) == []
    assert cur.ultimo_msc == antes


def test_tick_sem_volume_tambem_passa():
    """Book de leilão pode vir com volume_real 0 — não é repetição."""
    cur = CursorFita()
    lote = [_t(1000, 170_000, 0, flags=8), _t(1000, 170_005, 0, flags=8)]
    assert len(cur.novos(lote)) == 2
