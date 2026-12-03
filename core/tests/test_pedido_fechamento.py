"""K2 — o payload de fechamento precisa servir para uma posição REAL do MT5.

POR QUE ESTE TESTE (03/12/2026 — achado K2 da auditoria)
    `_pedido_fechamento` fazia `price = float(p.get("price_current") or 0.0)`.
    Quando `price_current` falta na resposta de `positions_get`, o payload sai
    com `price = 0.0` — e o MT5 rejeita ordem de preço zero (`Invalid price`),
    ou pior, executa longe se a corretora aceitar.

    O preço de saída é sempre "a mercado" (o terminal preenche no book), então
    o número do payload só precisa ser PLAUSÍVEL. Zero não é.

REGRA
    1. `price_current`, se > 0.
    2. senão `price_open`, se > 0 (a posição ao menos abriu ali).
    3. senão RECUSA (`None`) — nunca inventa preço, nunca manda zero.

    E direção: posição comprada (type=0) fecha VENDENDO (type=1), e vice-versa.
    Se `type` falta, recusa — adivinhar a direção fecharia ao contrário.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE))

from winbookcore.aplicacao.emergencia import _pedido_fechamento  # noqa: E402
from winbookcore.aplicacao.guardiao_risco import MAGIC_WINBOOKLAB  # noqa: E402

SIMB = "WINZ26"


def pos(**kw) -> dict:
    p = {"ticket": 777, "magic": MAGIC_WINBOOKLAB, "symbol": SIMB,
         "volume": 1.0, "type": 0, "profit": -500.0,
         "price_open": 100000.0, "price_current": 99900.0}
    p.update(kw)
    return p


def monta(p):
    return _pedido_fechamento(p, symbol=SIMB, magic=MAGIC_WINBOOKLAB)


# ─────────────────────────────────────────── direção do fechamento

def test_comprada_fecha_vendendo():
    r = monta(pos(type=0))
    assert r is not None
    assert r["type"] == 1, "posição comprada tem de fechar com SELL (1)"


def test_vendida_fecha_comprando():
    r = monta(pos(type=1))
    assert r is not None
    assert r["type"] == 0, "posição vendida tem de fechar com BUY (0)"


def test_sem_type_recusa_em_vez_de_adivinhar():
    """Adivinhar a direção fecharia ao contrário, dobrando a posição."""
    p = pos()
    del p["type"]
    assert monta(p) is None


def test_type_invalido_recusa():
    assert monta(pos(type=9)) is None


# ───────────────────────────────────────────── preço do fechamento

def test_usa_price_current_quando_existe():
    r = monta(pos(price_current=99950.0))
    assert r["price"] == 99950.0


def test_sem_price_current_cai_para_price_open():
    """K2: sem fallback o payload saía com price=0.0 e o MT5 rejeitava."""
    r = monta(pos(price_current=None, price_open=100000.0))
    assert r is not None, "recusou uma posição que tinha price_open"
    assert r["price"] == 100000.0, (
        f"K2: price saiu {r['price']} — zero é ordem rejeitada; "
        f"deveria cair para price_open")


def test_price_current_zero_cai_para_price_open():
    r = monta(pos(price_current=0.0, price_open=100000.0))
    assert r is not None and r["price"] == 100000.0


def test_sem_preco_nenhum_recusa():
    """Nunca inventar preço: recusar é mais honesto que mandar zero."""
    assert monta(pos(price_current=None, price_open=None)) is None
    assert monta(pos(price_current=0.0, price_open=0.0)) is None


def test_negativo_recusa():
    assert monta(pos(price_current=-1.0, price_open=-1.0)) is None


# ────────────────────────────────────────────────── o resto do payload

def test_fecha_pelo_ticket_e_nao_pelo_simbolo():
    """`position` é o campo que faz o MT5 FECHAR em vez de abrir o contrário."""
    r = monta(pos(ticket=4242))
    assert r["position"] == 4242
    assert r["action"] == 1, "TRADE_ACTION_DEAL"


def test_simbolo_diferente_do_configurado_recusa():
    assert monta(pos(symbol="WDOZ26")) is None


def test_volume_zero_recusa():
    assert monta(pos(volume=0.0)) is None


def test_ticket_invalido_recusa():
    assert monta(pos(ticket=0)) is None
