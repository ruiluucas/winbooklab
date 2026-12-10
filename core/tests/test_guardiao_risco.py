from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.aplicacao.guardiao_risco import (  # noqa: E402
    MAGIC_WINBOOKLAB,
    GuardiaoDeRisco,
)
from winbookcore.dominio.risco import LimitesRisco  # noqa: E402

SIMB = "WINZ26"

class Conta:

    def __init__(self, posicoes=None, offline=False, recusa_fechamento=False,
                 fecha=True, deals=None):
        self._abertas = list(posicoes or [])
        self.offline = offline
        self.recusa_fechamento = recusa_fechamento
        self.fecha = fecha
        self.ordens: list[dict] = []
        self._deals = deals if deals is not None else []

    def posicoes(self, symbol=None):
        if self.offline:
            return None
        return [dict(p) for p in self._abertas]

    def negocios(self, de_epoch_s, ate_epoch_s, symbol=None):
        if self.offline:
            return None
        return [dict(d) for d in self._deals]

    def enviar_dict(self, req):
        self.ordens.append(req)
        if self.recusa_fechamento:
            return {"retcode": 10016, "comment": "rejected"}
        if self.fecha:
            self._abertas = [p for p in self._abertas
                             if p["ticket"] != req.get("position")]
        return {"retcode": 10009, "comment": "done"}

def _guarda(conta, **lim):
    return GuardiaoDeRisco(conta, LimitesRisco(**lim) if lim else LimitesRisco(),
                           symbol=SIMB, intervalo_s=0.0)

def _pos(ticket=1, profit=-10.0, volume=1.0, magic=MAGIC_WINBOOKLAB,
         symbol=SIMB, tipo=0):
    return {"ticket": ticket, "profit": profit, "volume": volume,
            "magic": magic, "symbol": symbol, "type": tipo,
            "price_current": 178000.0}

def test_pnl_vem_da_corretora_nao_do_modelo():
    conta = Conta([_pos(profit=-42.5)])
    g = _guarda(conta)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["resultado_dia_pts"] == -42.5
    assert d["pnl_confiavel"] is True

def test_pnl_indisponivel_bloqueia_e_nao_mostra_zero():
    conta = Conta([_pos(profit=-5.0)], offline=True)
    g = _guarda(conta)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["permitido"] is False
    assert d["pnl_confiavel"] is False
    assert "indisponivel" in d["motivo"]
    assert not d["zerar"], "zerou as cegas por falta de leitura"

def test_perda_diaria_estourada_zera_e_confirma():
    conta = Conta([_pos(ticket=7, profit=-320.0)])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["zerar"] is True
    assert g.zeragem is not None
    assert g.zeragem["seguro"] is True, "nao confirmou a zeragem"
    assert conta._abertas == []

def test_perda_no_limite_exato_dispara():
    conta = Conta([_pos(profit=-300.0)])
    g = _guarda(conta, perda_dia_pts=300.0)
    assert g.avaliar(idade_dado_s=0.1)["zerar"] is True

def test_exposicao_acima_do_limite_zera():
    conta = Conta([_pos(ticket=1, volume=3.0), _pos(ticket=2, volume=3.0)])
    g = _guarda(conta, exposicao_max_contratos=4.0)
    d = g.avaliar(idade_dado_s=0.1)
    assert d["zerar"] is True
    assert conta._abertas == []

def test_dado_velho_bloqueia_sem_zerar():
    conta = Conta([_pos(profit=-10.0)])
    g = _guarda(conta)
    d = g.avaliar(idade_dado_s=10.0)
    assert d["permitido"] is False
    assert d["zerar"] is False
    assert conta._abertas, "fechou posicao por dado de mercado velho"

def test_posicao_sozinha_no_limite_de_perda_e_fechada():
    conta = Conta([_pos(ticket=9, profit=-130.0)])
    g = _guarda(conta, perda_dia_pts=300.0, perda_posicao_pts=120.0)
    g.avaliar(idade_dado_s=0.1)
    assert conta._abertas == []
    assert g.zeragem["seguro"] is True

def test_nao_zera_posicao_de_outro_robo():
    conta = Conta([_pos(ticket=1, profit=-200.0, magic=MAGIC_WINBOOKLAB),
                   _pos(ticket=2, profit=-400.0, magic=999)])
    g = _guarda(conta, perda_dia_pts=300.0)
    g.avaliar(idade_dado_s=0.1)

    restantes = {p["ticket"] for p in conta._abertas}
    assert 1 not in restantes, "nao fechou a nossa"
    assert 2 in restantes, "fechou a posicao de outro robo"

def test_zerar_recebendo_lista_suja_preserva_o_de_fora():
    from winbookcore.aplicacao.emergencia import zerar

    abertas = [
        {"ticket": 1, "type": 0, "volume": 1.0, "magic": MAGIC_WINBOOKLAB,
         "symbol": SIMB, "price_current": 178000.0},
        {"ticket": 2, "type": 0, "volume": 1.0, "magic": 999,
         "symbol": SIMB, "price_current": 178000.0},
    ]
    estado = {1: True, 2: True}

    def enviar(req):
        estado[req["position"]] = False
        return {"retcode": 10009}

    def consultar():
        return [p for p in abertas if estado[p["ticket"]]]

    r = zerar(abertas, enviar, consultar, magic=MAGIC_WINBOOKLAB,
              symbol=SIMB, escopo="nosso", tentativas=1,
              dorme=lambda _s: None)

    assert estado[1] is False, "nao fechou a nossa"
    assert estado[2] is True, "fechou a posicao de outro robo"
    assert r.seguro is True, (
        "com a nossa fechada, o escopo esta zerado — a alheia nao conta")

def test_pnl_considera_so_nosso_escopo():
    conta = Conta([_pos(ticket=1, profit=-10.0),
                   _pos(ticket=2, profit=-900.0, magic=999)])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)
    assert d["resultado_dia_pts"] == -10.0
    assert d["permitido"] is True

def test_broker_recusa_zeragem_e_emergencia_segue_ativa():
    conta = Conta([_pos(ticket=3, profit=-500.0)], recusa_fechamento=True)
    g = _guarda(conta, perda_dia_pts=300.0)
    g.avaliar(idade_dado_s=0.1)

    assert g.zeragem["seguro"] is False
    assert conta._abertas, "a posicao continua aberta"
    assert "NAO ZERADO" in g.zeragem["motivo"]

def test_ponte_cai_durante_zeragem_nao_declara_seguro():
    conta = Conta([_pos(ticket=4, profit=-500.0)])
    g = _guarda(conta, perda_dia_pts=300.0)

    original = conta.posicoes
    chamadas = {"n": 0}

    def cai_apos_primeira(symbol=None):
        chamadas["n"] += 1
        if chamadas["n"] > 1:
            return None
        return original(symbol)

    conta.posicoes = cai_apos_primeira
    g.avaliar(idade_dado_s=0.1)

    assert g.zeragem["seguro"] is False
    assert "NAO CONFIRMADO" in g.zeragem["motivo"]

def test_intervalo_respeitado_nao_consulta_toda_hora():
    conta = Conta([_pos()])
    consultas = {"n": 0}
    orig = conta.posicoes

    def conta_consultas(symbol=None):
        consultas["n"] += 1
        return orig(symbol)

    conta.posicoes = conta_consultas
    g = GuardiaoDeRisco(conta, LimitesRisco(), symbol=SIMB, intervalo_s=1.0,
                        relogio=lambda: 100.0)

    assert g.talvez_avaliar(idade_dado_s=0.1) is True
    assert g.talvez_avaliar(idade_dado_s=0.1) is False
    assert consultas["n"] == 1

def test_estado_inicial_e_none_nao_permitido():
    g = GuardiaoDeRisco(Conta(), LimitesRisco(), symbol=SIMB)
    assert g.decisao is None
