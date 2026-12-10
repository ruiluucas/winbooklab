from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.aplicacao.emergencia import (  # noqa: E402
    _em_escopo,
    _espelho,
    _pedido_fechamento,
    zerar,
)

SIMB = "WINZ26"
MAGIC = 20261118

def _pos(ticket=1, tipo=0, volume=1.0, magic=MAGIC, symbol=SIMB,
         price=178000.0):
    return {"ticket": ticket, "type": tipo, "volume": volume,
            "magic": magic, "symbol": symbol, "price_current": price,
            "price_open": price, "profit": 0.0}

def _sem_dormir(_s):
    return None

def test_fechar_buy_e_sell_nao_buy():
    assert _espelho(0) == 1
    assert _espelho(1) == 0

def test_zera_e_confirma():
    abertas = [_pos(ticket=10)]
    enviados = []

    def enviar(req):
        enviados.append(req)
        abertas.clear()
        return {"retcode": 10009}

    r = zerar(list(abertas) + [_pos(ticket=10)], enviar, lambda: list(abertas),
              magic=MAGIC, symbol=SIMB, dorme=_sem_dormir)

    assert r.seguro, "confirmou sem consultar"
    assert r.tentativas == 1
    assert enviados[0]["position"] == 10, "fechou por ticket, nao por simbolo"
    assert enviados[0]["type"] == 1

def test_aceite_10009_sem_fechar_nao_declara_seguro():
    abertas = [_pos(ticket=11)]

    def enviar(_req):
        return {"retcode": 10009}

    r = zerar(list(abertas), enviar, lambda: list(abertas),
              magic=MAGIC, symbol=SIMB, tentativas=3, dorme=_sem_dormir)

    assert not r.seguro, (
        "declarou zerado com posicao ABERTA na corretora — o operador "
        "desligaria o alerta e a exposicao seguiria viva")
    assert r.tentativas == 3
    assert [p["ticket"] for p in r.resistiram] == [11]
    assert "NAO ZERADO" in r.motivo

def test_aceite_nao_marca_seguro_NEM_DURANTE_o_laco():
    abertas = [_pos(ticket=11)]
    vistos: list[bool] = []

    def consultar():
        vistos.append(caixa["r"].seguro if "r" in caixa else False)
        return list(abertas)

    caixa = {}

    import winbookcore.aplicacao.emergencia as em
    original = em.ResultadoZeragem

    class Espia(original):
        def __init__(self):
            super().__init__()
            caixa["r"] = self

    em.ResultadoZeragem = Espia
    try:
        r = zerar(list(abertas), lambda _q: {"retcode": 10009}, consultar,
                  magic=MAGIC, symbol=SIMB, tentativas=3, dorme=_sem_dormir)
    finally:
        em.ResultadoZeragem = original

    assert not any(vistos), (
        f"declarou seguro DURANTE o zeramento (vistos={vistos}) com posicao "
        f"aberta — o operador desligaria o alerta antes da confirmacao")
    assert not r.seguro

def test_parcial_resta_e_nao_declara_seguro():
    estado = {"volume": 3.0}

    def enviar(req):
        estado["volume"] = max(0.0, estado["volume"] - 1.0)
        return {"retcode": 10009}

    def consultar():
        if estado["volume"] <= 0:
            return []
        return [_pos(ticket=12, volume=estado["volume"])]

    r = zerar(consultar(), enviar, consultar, magic=MAGIC, symbol=SIMB,
              tentativas=2, dorme=_sem_dormir)

    assert not r.seguro
    assert r.resistiram and r.resistiram[0]["volume"] == 1.0

def test_consulta_indisponivel_nunca_e_seguro():
    abertas = [_pos(ticket=13)]

    r = zerar(list(abertas), lambda _r: {"retcode": 10009},
              lambda: None,
              magic=MAGIC, symbol=SIMB, tentativas=2, dorme=_sem_dormir)

    assert not r.seguro
    assert "NAO CONFIRMADO" in r.motivo
    assert "indisponivel" in " ".join(r.erros)

def test_recusa_do_broker_registra_retcode():
    abertas = [_pos(ticket=14)]
    r = zerar(list(abertas), lambda _r: {"retcode": 10016,
                                         "comment": "invalid stops"},
              lambda: list(abertas), magic=MAGIC, symbol=SIMB,
              tentativas=2, dorme=_sem_dormir)

    assert not r.seguro
    assert any("10016" in e for e in r.erros)

def test_ponte_levanta_durante_emergencia_nao_derruba():
    abertas = [_pos(ticket=15)]

    def enviar(_req):
        raise ConnectionError("bridge morto")

    r = zerar(list(abertas), enviar, lambda: list(abertas),
              magic=MAGIC, symbol=SIMB, tentativas=2, dorme=_sem_dormir)

    assert not r.seguro
    assert any("levantou" in e for e in r.erros)

def test_nao_fecha_posicao_de_outro_robo():
    nossas = [_pos(ticket=20, magic=MAGIC)]
    alheias = [_pos(ticket=21, magic=999)]

    em_escopo = _em_escopo(nossas + alheias, magic=MAGIC, symbol=SIMB,
                           escopo="nosso")
    assert [p["ticket"] for p in em_escopo] == [20]

def test_nao_fecha_outro_simbolo_no_mesmo_magic():
    em_escopo = _em_escopo(
        [_pos(ticket=22), _pos(ticket=23, symbol="WDOZ26")],
        magic=MAGIC, symbol=SIMB, escopo="nosso")
    assert [p["ticket"] for p in em_escopo] == [22]

def test_escopo_simbolo_inclui_manual():
    em_escopo = _em_escopo(
        [_pos(ticket=24, magic=0), _pos(ticket=25, magic=MAGIC)],
        magic=MAGIC, symbol=SIMB, escopo="simbolo")
    assert {p["ticket"] for p in em_escopo} == {24, 25}

def test_escopo_conta_pega_tudo():
    em_escopo = _em_escopo(
        [_pos(ticket=26, symbol="WDOZ26", magic=999)],
        magic=MAGIC, symbol=SIMB, escopo="conta")
    assert [p["ticket"] for p in em_escopo] == [26]

def test_posicao_zerada_nao_entra():
    em_escopo = _em_escopo([_pos(ticket=27, volume=0.0)],
                           magic=MAGIC, symbol=SIMB, escopo="nosso")
    assert em_escopo == []

def test_pedido_fecha_por_ticket_nao_por_simbolo():
    req = _pedido_fechamento(_pos(ticket=30, tipo=1), symbol=SIMB, magic=MAGIC)
    assert req["position"] == 30
    assert req["type"] == 0, "posicao SELL fecha com BUY"

def test_pedido_recusa_posicao_de_simbolo_errado():
    p = _pos(ticket=31, symbol="WDOZ26")
    assert _pedido_fechamento(p, symbol=SIMB, magic=MAGIC) is None

def test_pedido_recusa_dados_incompletos():
    assert _pedido_fechamento({"ticket": 32}, symbol=SIMB, magic=MAGIC) is None
    assert _pedido_fechamento(_pos(ticket=0), symbol=SIMB,
                              magic=MAGIC) is None

def test_lista_inicial_vazia_mas_corretora_tem_posicao():
    abertas = [_pos(ticket=33)]

    r = zerar([], lambda _r: {"retcode": 10009}, lambda: list(abertas),
              magic=MAGIC, symbol=SIMB, dorme=_sem_dormir)

    assert not r.seguro, "confiou na lista velha e declarou zerado"

def test_lista_inicial_vazia_e_consulta_vazia_confirma():
    r = zerar([], lambda _r: {"retcode": 10009}, lambda: [],
              magic=MAGIC, symbol=SIMB, dorme=_sem_dormir)
    assert r.seguro
    assert "confirmado" in r.motivo
