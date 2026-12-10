from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.dominio.realizado import (  # noqa: E402
    janela_do_dia,
    soma_realizado,
)

SIMB = "WINZ26"
MAGIC = 20261118
AGORA = 1796302200.0

def _deal(profit=-100.0, entry=1, magic=MAGIC, symbol=SIMB, offset_s=3600):
    return {"ticket": 1, "symbol": symbol, "magic": magic, "entry": entry,
            "profit": profit, "volume": 1.0,
            "time": int(AGORA) - offset_s}

def test_soma_saidas_do_dia():
    r = soma_realizado([_deal(-80.0), _deal(-40.0)], SIMB, MAGIC, AGORA)
    assert r.total == -120.0
    assert r.n_deals == 2

def test_nao_soma_entrada_junto_com_saida():
    entrada = _deal(profit=-500.0, entry=0)
    saida = _deal(profit=-80.0, entry=1)
    r = soma_realizado([entrada, saida], SIMB, MAGIC, AGORA)
    assert r.total == -80.0, (
        f"somou a ENTRADA ({entrada['profit']}) — resultado {r.total} "
        f"esta errado por 500")
    assert r.n_deals == 1

def test_inout_conta_como_saida():
    r = soma_realizado([_deal(profit=-30.0, entry=2)], SIMB, MAGIC, AGORA)
    assert r.total == -30.0 and r.n_deals == 1

def test_ignora_outro_robo():
    r = soma_realizado(
        [_deal(-80.0), _deal(-9999.0, magic=999)], SIMB, MAGIC, AGORA)
    assert r.total == -80.0

def test_ignora_outro_simbolo():
    r = soma_realizado(
        [_deal(-80.0), _deal(-9999.0, symbol="WDOZ26")], SIMB, MAGIC, AGORA)
    assert r.total == -80.0

def test_ignora_deal_de_ontem():
    ontem = _deal(-500.0, offset_s=24 * 3600)
    r = soma_realizado([ontem, _deal(-80.0)], SIMB, MAGIC, AGORA)
    assert r.total == -80.0

def test_ignora_deal_futuro():
    futuro = _deal(-500.0, offset_s=-3600)
    r = soma_realizado([futuro, _deal(-80.0)], SIMB, MAGIC, AGORA)
    assert r.total == -80.0

def test_janela_local_e_marcada_como_nao_confiavel():
    r = soma_realizado([_deal(-80.0)], SIMB, MAGIC, AGORA)
    assert r.dia_confiavel is False
    assert "fuso LOCAL" in r.motivo

def test_janela_com_fuso_do_servidor_e_confiavel():
    fuso = dt.timezone(dt.timedelta(hours=-3))
    r = soma_realizado([_deal(-80.0)], SIMB, MAGIC, AGORA, fuso_servidor=fuso)
    assert r.dia_confiavel is True
    assert r.motivo == "" or "fuso LOCAL" not in r.motivo

def test_janela_do_dia_comeca_meia_noite():
    inicio, fim, conf = janela_do_dia(AGORA)
    d = dt.datetime.fromtimestamp(inicio)
    assert (d.hour, d.minute, d.second) == (0, 0, 0)
    assert fim > AGORA
    assert conf is False

def test_deal_sem_time_e_ignorado_e_avisado():
    ruim = {"symbol": SIMB, "magic": MAGIC, "entry": 1, "profit": -9999.0}
    r = soma_realizado([ruim, _deal(-80.0)], SIMB, MAGIC, AGORA)
    assert r.total == -80.0
    assert "ignorado" in r.motivo

def test_lista_vazia_da_zero_com_motivo_vazio():
    r = soma_realizado([], SIMB, MAGIC, AGORA)
    assert r.total == 0.0 and r.n_deals == 0

def test_none_nao_quebra():
    r = soma_realizado(None, SIMB, MAGIC, AGORA)
    assert r.total == 0.0

def test_lixo_na_lista_nao_quebra():
    r = soma_realizado([None, "abc", 42], SIMB, MAGIC, AGORA)
    assert r.total == 0.0
    assert "ignorado" in r.motivo
