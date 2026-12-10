from __future__ import annotations

import datetime as dt
import os
import sys

CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(CORE, "python"))

from winbookcore.dominio.realizado import perdas_consecutivas  # noqa: E402

SIMB = "WINZ26"
MAGIC = 7
AGORA = dt.datetime(2026, 12, 4, 15, 0, tzinfo=dt.timezone.utc).timestamp()

def _deal(t, profit, entry=1, symbol=SIMB, magic=MAGIC, **extra):
    d = {"time": t, "profit": profit, "entry": entry,
         "symbol": symbol, "magic": magic}
    d.update(extra)
    return d

def _contar(deals):
    return perdas_consecutivas(deals, SIMB, MAGIC, AGORA)

def test_k4_sem_deals_e_sequencia_zero():
    assert _contar([]) == 0
    assert _contar(None) == 0

def test_k4_perdas_seguidas_contam():
    deals = [
        _deal(AGORA - 3000, -100.0),
        _deal(AGORA - 2000, -50.0),
        _deal(AGORA - 1000, -80.0),
    ]
    assert _contar(deals) == 3

def test_k4_ganho_zera_a_sequencia():
    deals = [
        _deal(AGORA - 4000, -100.0),
        _deal(AGORA - 3000, -50.0),
        _deal(AGORA - 2000, +30.0),
        _deal(AGORA - 1000, -80.0),
    ]
    assert _contar(deals) == 1

def test_k4_empate_conta_como_perda():
    deals = [
        _deal(AGORA - 3000, -100.0),
        _deal(AGORA - 2000, 0.0),
        _deal(AGORA - 1000, -80.0),
    ]
    assert _contar(deals) == 3, "empate exato deve INCREMENTAR"

def test_k4_a_entrada_nao_conta():
    deals = [
        _deal(AGORA - 2000, -100.0, entry=0),
        _deal(AGORA - 1000, -80.0, entry=1),
    ]
    assert _contar(deals) == 1

def test_k4_fechamento_parcial_conta_pelo_resultado_da_perna():
    deals = [_deal(AGORA - 1000, -25.0, entry=2)]
    assert _contar(deals) == 1

def test_k4_outro_symbol_ou_magic_nao_conta():
    deals = [
        _deal(AGORA - 1000, -100.0, symbol="WDOZ26"),
        _deal(AGORA - 900, -100.0, magic=999),
        _deal(AGORA - 800, +10.0),
    ]
    assert _contar(deals) == 0, "operação de fora do escopo zerou a sequência"

def test_k4_deal_fora_da_janela_nao_conta():
    deals = [
        _deal(AGORA - 86400 * 2, -100.0),
        _deal(AGORA - 1000, -50.0),
    ]
    assert _contar(deals) == 1

def test_k4_ordem_cronologica_nao_depende_da_lista_chegar_ordenada():
    deals = [
        _deal(AGORA - 1000, -80.0),
        _deal(AGORA - 2000, +30.0),
        _deal(AGORA - 3000, -100.0),
    ]
    assert _contar(deals) == 1

def test_k4_dado_corrompido_e_ignorado_sem_quebrar():
    deals = [
        _deal(AGORA - 3000, -100.0),
        {"time": None, "profit": -50.0, "entry": 1, "symbol": SIMB, "magic": MAGIC},
        _deal(AGORA - 1000, -80.0),
    ]
    assert _contar(deals) == 2

def test_k4_sem_deals_do_dia_nao_zera_o_que_ja_era_perda():
    assert _contar([]) == 0
