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

def test_comprada_fecha_vendendo():
    r = monta(pos(type=0))
    assert r is not None
    assert r["type"] == 1, "posição comprada tem de fechar com SELL (1)"

def test_vendida_fecha_comprando():
    r = monta(pos(type=1))
    assert r is not None
    assert r["type"] == 0, "posição vendida tem de fechar com BUY (0)"

def test_sem_type_recusa_em_vez_de_adivinhar():
    p = pos()
    del p["type"]
    assert monta(p) is None

def test_type_invalido_recusa():
    assert monta(pos(type=9)) is None

def test_usa_price_current_quando_existe():
    r = monta(pos(price_current=99950.0))
    assert r["price"] == 99950.0

def test_sem_price_current_cai_para_price_open():
    r = monta(pos(price_current=None, price_open=100000.0))
    assert r is not None, "recusou uma posição que tinha price_open"
    assert r["price"] == 100000.0, (
        f"K2: price saiu {r['price']} — zero é ordem rejeitada; "
        f"deveria cair para price_open")

def test_price_current_zero_cai_para_price_open():
    r = monta(pos(price_current=0.0, price_open=100000.0))
    assert r is not None and r["price"] == 100000.0

def test_sem_preco_nenhum_recusa():
    assert monta(pos(price_current=None, price_open=None)) is None
    assert monta(pos(price_current=0.0, price_open=0.0)) is None

def test_negativo_recusa():
    assert monta(pos(price_current=-1.0, price_open=-1.0)) is None

def test_fecha_pelo_ticket_e_nao_pelo_simbolo():
    r = monta(pos(ticket=4242))
    assert r["position"] == 4242
    assert r["action"] == 1, "TRADE_ACTION_DEAL"

def test_simbolo_diferente_do_configurado_recusa():
    assert monta(pos(symbol="WDOZ26")) is None

def test_volume_zero_recusa():
    assert monta(pos(volume=0.0)) is None

def test_ticket_invalido_recusa():
    assert monta(pos(ticket=0)) is None
