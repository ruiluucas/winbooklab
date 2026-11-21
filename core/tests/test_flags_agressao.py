"""Classificação de agressão pelas flags nativas do MT5/B3.

O QUE ESTES TESTES FIXAM
    Antes de 21/11/2026 a agressão era SEMPRE inferida comparando `last` com
    `bid`/`ask`. Isso erra quando o negócio varre vários níveis (o book
    capturado é de outro instante) e não distingue leilão de negócio comum.

    O MT5 marca o agressor no próprio negócio (`TICK_FLAG_BUY` = 32,
    `TICK_FLAG_SELL` = 64). Usar a marca é medir; inferir é adivinhar.

AS FLAGS DE TESTE PEDIDAS
    flags=56  -> 32|8|16  = BUY + LAST + VOLUME      -> +1
    flags=88  -> 64|8|16  = SELL + LAST + VOLUME     -> -1
    flags=120 -> 64|32|8|16 = BUY + SELL + ...       -> 0 (cross/leilão)
    flags=0   -> nenhuma                             -> fallback por preço
"""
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
    """Valores do MetaTrader5 — não são escolha deste projeto."""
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
    """BUY e SELL juntos: não houve agressor — 0, não 'chuta' um lado.

    Este é o caso do leilão da B3 e do negócio direto. Se fosse classificado
    como compra ou venda, o Delta ganharia ruído exatamente nos instantes de
    abertura e fechamento.
    """
    assert lado_das_flags(120, ASK, BID, ASK) == 0
    assert lado_das_flags(120, BID, BID, ASK) == 0


def test_sem_flags_cai_no_fallback_por_preco():
    """flags=0 é o dado antigo (todo o histórico antes de 20/11/2026)."""
    assert lado_das_flags(0, ASK, BID, ASK) == lado_inferido(ASK, BID, ASK) == 1
    assert lado_das_flags(0, BID, BID, ASK) == lado_inferido(BID, BID, ASK) == -1
    assert lado_das_flags(0, 170_002.0, BID, ASK) == 0


def test_flag_buy_tem_precedencia_sobre_o_preco():
    """A marca do servidor vence a inferência, mesmo 'parecendo' errada.

    Negócio marcado como BUY a preço de bid acontece em varredura de book:
    o preço lido é de outro instante, a marca é do negócio. O dado do
    servidor manda.
    """
    assert lado_das_flags(TICK_FLAG_BUY | TICK_FLAG_LAST, BID, BID, ASK) == 1


def test_flag_sell_tem_precedencia_sobre_o_preco():
    assert lado_das_flags(TICK_FLAG_SELL | TICK_FLAG_LAST, ASK, BID, ASK) == -1


def test_flags_so_de_book_nao_classificam():
    """BID|ASK|LAST sem BUY/SELL é informação de book, não de agressão."""
    apenas_book = TICK_FLAG_BID | TICK_FLAG_ASK | TICK_FLAG_LAST
    assert lado_das_flags(apenas_book, ASK, BID, ASK) == 1, "cai no fallback"
    assert lado_das_flags(apenas_book, 170_002.0, BID, ASK) == 0


def test_fallback_em_book_cruzado_devolve_neutro():
    """Book cruzado + sem flags: agora devolve 0 (corrigido em 21/11/2026).

    HISTÓRICO
        Até a Fase 2 este teste documentava um ACHADO: com `bid=170010` e
        `ask=170005`, um negócio a 170000 satisfazia `last <= bid` e saía como
        -1 (VENDA) sem ninguém ter vendido. Delta falso em todo leilão.

        A Fase 3 corrigiu na raiz: `lado_inferido` devolve 0 quando o book é
        inválido (`bid <= 0`, `ask <= 0` ou `bid >= ask`). Não há lado
        observável por preço num livro cruzado.
    """
    assert lado_das_flags(0, 170_000.0, 170_010.0, 170_005.0) == 0
    assert lado_das_flags(120, 170_000.0, 170_010.0, 170_005.0) == 0
    # e o caso normal segue funcionando
    assert lado_das_flags(0, 170_005.0, 170_000.0, 170_005.0) == 1
    assert lado_das_flags(0, 170_000.0, 170_000.0, 170_005.0) == -1


@pytest.mark.parametrize("flags,esperado", [
    (56, 1), (88, -1), (120, 0), (32, 1), (64, -1),
    (32 | 64, 0), (32 | 64 | 8 | 16, 0),
])
def test_tabela_de_flags(flags, esperado):
    assert lado_das_flags(flags, ASK, BID, ASK) == esperado
