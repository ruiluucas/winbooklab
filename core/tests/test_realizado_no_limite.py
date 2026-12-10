from __future__ import annotations

import sys
import time
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.aplicacao.guardiao_risco import (  # noqa: E402
    MAGIC_WINBOOKLAB,
    GuardiaoDeRisco,
)
from winbookcore.dominio.risco import LimitesRisco  # noqa: E402

SIMB = "WINZ26"

def _instante_no_dia(segundos_atras: float) -> int:
    agora = int(time.time())
    inicio = int(time.mktime(time.localtime(agora)[:3] + (0, 0, 0, 0, 0, -1)))
    recuo = min(float(segundos_atras), float(agora - inicio))
    recuo = max(recuo, 0.0)
    return int(agora - recuo)

class Conta:

    def __init__(self, abertas=None, deals=None, deals_offline=False):
        self._abertas = list(abertas or [])
        self._deals = list(deals or [])
        self.deals_offline = deals_offline
        self.ordens = []

    def posicoes(self, symbol=None):
        return [dict(p) for p in self._abertas]

    def negocios(self, de, ate, symbol=None):
        if self.deals_offline:
            return None
        return [dict(d) for d in self._deals]

    def enviar_dict(self, req):
        self.ordens.append(req)
        self._abertas = [p for p in self._abertas
                         if p["ticket"] != req.get("position")]
        return {"retcode": 10009}

def _aberta(profit=0.0, trabalho=1):
    return {"ticket": trabalho, "profit": profit, "volume": 1.0,
            "magic": MAGIC_WINBOOKLAB, "symbol": SIMB, "type": 0,
            "price_current": 178000.0}

def _deal(profit=-100.0, entry=1, offset_s=3600):
    return {"ticket": 1, "symbol": SIMB, "magic": MAGIC_WINBOOKLAB,
            "entry": entry, "profit": profit, "volume": 1.0,
            "time": _instante_no_dia(offset_s)}

def _guarda(conta, **lim):
    return GuardiaoDeRisco(conta, LimitesRisco(**lim), symbol=SIMB,
                           intervalo_s=0.0)

def test_realizado_fechado_conta_para_o_limite():
    conta = Conta(abertas=[_aberta(profit=+50.0)],
                  deals=[_deal(-400.0, offset_s=7200)])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["resultado_dia_pts"] == -350.0, (
        f"limite viu {d['resultado_dia_pts']} — o realizado de -400 nao "
        f"entrou, e o kill switch desligaria com prejuizo ja realizado")
    assert d["zerar"] is True

def test_aberto_positivo_nao_esconde_realizado_negativo():
    conta = Conta(abertas=[_aberta(profit=+200.0)],
                  deals=[_deal(-350.0, offset_s=3600)])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)
    assert d["resultado_dia_pts"] == -150.0
    assert d["zerar"] is False, "somou errado e zerou uma conta saudavel"

def test_realizado_positivo_compensa_aberto_negativo():
    conta = Conta(abertas=[_aberta(profit=-100.0)],
                  deals=[_deal(+350.0, offset_s=3600)])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)
    assert d["resultado_dia_pts"] == 250.0
    assert d["permitido"] is True

def test_deals_indisponiveis_bloqueiam_entrada():
    conta = Conta(abertas=[_aberta(profit=+10.0)], deals_offline=True)
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["permitido"] is False
    assert d["pnl_confiavel"] is False
    assert "indisponivel" in d["motivo"]

def test_deals_vazio_nao_e_indisponivel():
    conta = Conta(abertas=[_aberta(profit=-10.0)], deals=[])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["permitido"] is True
    assert d["resultado_dia_pts"] == -10.0

def test_realizado_ignora_deal_de_outro_robo():
    conta = Conta(abertas=[_aberta(profit=0.0)],
                  deals=[{"ticket": 9, "symbol": SIMB, "magic": 999,
                          "entry": 1, "profit": -9999.0, "volume": 1.0,
                          "time": int(time.time()) - 3600}])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)
    assert d["resultado_dia_pts"] == 0.0, "somou deal de outro robo"
    assert d["permitido"] is True

def test_janela_aproximada_aparece_no_estado():
    conta = Conta(abertas=[_aberta(profit=0.0)], deals=[_deal(-10.0)])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)
    assert d["pnl_confiavel"] is True
