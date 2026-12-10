from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.lado import (  # noqa: E402
    TICK_FLAG_ASK, TICK_FLAG_BID, TICK_FLAG_BUY, TICK_FLAG_LAST,
    TICK_FLAG_SELL, TICK_FLAG_VOLUME, lado_das_flags, lado_inferido,
)

BID, ASK = 170_000.0, 170_005.0

def test_constantes_batem_com_o_mt5():
    assert TICK_FLAG_BID == 2
    assert TICK_FLAG_ASK == 4
    assert TICK_FLAG_LAST == 8
    assert TICK_FLAG_VOLUME == 16
    assert TICK_FLAG_BUY == 32
    assert TICK_FLAG_SELL == 64

def test_compra_agressora_flags_56():
    assert lado_das_flags(56, ASK, BID, ASK) == 1

def test_venda_agressora_flags_88():
    assert lado_das_flags(88, BID, BID, ASK) == -1

def test_cross_ou_leilao_flags_120_e_neutro():
    assert lado_das_flags(120, ASK, BID, ASK) == 0
    assert lado_das_flags(120, BID, BID, ASK) == 0

def test_sem_flags_cai_no_fallback_por_preco():
    assert lado_das_flags(0, ASK, BID, ASK) == lado_inferido(ASK, BID, ASK) == 1
    assert lado_das_flags(0, BID, BID, ASK) == lado_inferido(BID, BID, ASK) == -1
    assert lado_das_flags(0, 170_002.0, BID, ASK) == 0

def test_flag_buy_tem_precedencia_sobre_o_preco():
    assert lado_das_flags(TICK_FLAG_BUY | TICK_FLAG_LAST, BID, BID, ASK) == 1

def test_flag_sell_tem_precedencia_sobre_o_preco():
    assert lado_das_flags(TICK_FLAG_SELL | TICK_FLAG_LAST, ASK, BID, ASK) == -1

def test_flags_so_de_book_nao_classificam():
    apenas_book = TICK_FLAG_BID | TICK_FLAG_ASK | TICK_FLAG_LAST
    assert lado_das_flags(apenas_book, ASK, BID, ASK) == 1, "cai no fallback"
    assert lado_das_flags(apenas_book, 170_002.0, BID, ASK) == 0

def test_fallback_em_book_cruzado_devolve_neutro():
    assert lado_das_flags(0, 170_000.0, 170_010.0, 170_005.0) == 0
    assert lado_das_flags(120, 170_000.0, 170_010.0, 170_005.0) == 0
    assert lado_das_flags(0, 170_005.0, 170_000.0, 170_005.0) == 1
    assert lado_das_flags(0, 170_000.0, 170_000.0, 170_005.0) == -1

@pytest.mark.parametrize("flags,esperado", [
    (56, 1), (88, -1), (120, 0), (32, 1), (64, -1),
    (32 | 64, 0), (32 | 64 | 8 | 16, 0),
])
def test_tabela_de_flags(flags, esperado):
    assert lado_das_flags(flags, ASK, BID, ASK) == esperado
