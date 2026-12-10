from __future__ import annotations

import os
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.lado import LADO_ASK, LADO_BID  # noqa: E402
from winbookcore.dominio.mercado import Snapshot  # noqa: E402

T0 = 1_000.0

def _snap(ts, bid, ask):
    return Snapshot(ts=datetime.fromtimestamp(ts), t_recv_ns=1,
                    bid=float(bid), ask=float(ask),
                    ladder=((LADO_BID, int(bid), 50), (LADO_ASK, int(ask), 50)))

def _sessao_pronta(latencia_ms=0, filtro=False):
    s = SessaoA9("WINZ26", relogio=lambda: T0,
                 latencia_execucao_ms=latencia_ms,
                 filtro_confluencia=filtro)
    s.ativo = True
    s.zonas = [[170_000.0, 170_010.0]]
    s.pernadas = [50.0] * 10
    s.alvo, s.stop = 60.0, 30.0
    s.mids.append(170_000.0)
    s.mids_dia.append(170_000.0)
    return s

def _forca_pendente(s, direcao=1, preco_sinal=170_000.0, t_sinal=T0, lat_ms=100):
    s._pendente = {
        "t_sinal": t_sinal,
        "t_executa": t_sinal + lat_ms / 1000.0,
        "preco_sinal": preco_sinal,
        "direcao": direcao,
        "borda": preco_sinal,
    }

def test_sem_latencia_nao_cria_pendente():
    s = _sessao_pronta(latencia_ms=0)
    assert s._pendente is None
    assert s.latencia_execucao_ms == 0

def test_sem_latencia_abre_no_proprio_mid():
    s = _sessao_pronta(latencia_ms=0)
    ev = s._abre(170_005.0, 1, 170_000.0, T0, 60.0, 30.0, 10, 2)
    assert ev["entrada"] == 170_005.0
    assert "slippage" not in ev, "sem latência não há slippage a relatar"

def test_pendente_nao_abre_antes_do_prazo():
    s = _sessao_pronta(latencia_ms=100)
    _forca_pendente(s)
    ev = s.empurra_snapshot(_snap(T0 + 0.05, 170_000, 170_005), ts=T0 + 0.05)
    assert ev is None, "não pode preencher antes de 100 ms"
    assert s._pendente is not None
    assert s.posicao is None

def test_preenche_no_preco_do_instante_futuro():
    s = _sessao_pronta(latencia_ms=100)
    s._relogio = lambda: T0 + 0.12
    _forca_pendente(s, direcao=1, preco_sinal=170_000.0)
    ev = s.empurra_snapshot(_snap(T0 + 0.12, 170_020, 170_025), ts=T0 + 0.12)

    assert ev is not None and ev["evento"] == "entrada"
    assert ev["entrada"] == 170_025.0, "compra preenche no ASK do futuro"
    assert ev["entrada"] != 170_000.0, "NÃO usa o preço do sinal"
    assert ev["preco_sinal"] == 170_000.0
    assert ev["slippage"] == pytest.approx(25.0), "25 pts contra a compra"

def test_variacao_adversa_50ms_aparece_no_preenchimento():
    s = _sessao_pronta(latencia_ms=100)
    _forca_pendente(s, direcao=1, preco_sinal=170_000.0)

    ev1 = s.empurra_snapshot(_snap(T0 + 0.05, 170_015, 170_020), ts=T0 + 0.05)
    assert ev1 is None and s._pendente is not None

    s._relogio = lambda: T0 + 0.12
    ev2 = s.empurra_snapshot(_snap(T0 + 0.12, 170_015, 170_020), ts=T0 + 0.12)
    assert ev2 is not None
    assert ev2["entrada"] == 170_020.0
    assert ev2["slippage"] == pytest.approx(20.0)

def test_venda_preenche_no_bid():
    s = _sessao_pronta(latencia_ms=100)
    s._relogio = lambda: T0 + 0.15
    _forca_pendente(s, direcao=-1, preco_sinal=170_000.0)
    ev = s.empurra_snapshot(_snap(T0 + 0.15, 169_980, 169_985), ts=T0 + 0.15)
    assert ev["entrada"] == 169_980.0, "venda preenche no BID"
    assert ev["slippage"] == pytest.approx(20.0), "20 pts a favor da venda"

def test_leilao_nao_preenche_pendente():
    s = _sessao_pronta(latencia_ms=100)
    s._relogio = lambda: T0 + 0.20
    _forca_pendente(s, direcao=1)
    leilao = Snapshot(ts=datetime.fromtimestamp(T0 + 0.2), t_recv_ns=1,
                      bid=170_000.0, ask=170_000.0,
                      ladder=((LADO_BID, 170_000, 50), (LADO_ASK, 170_000, 50)))
    ev = s.empurra_snapshot(leilao, ts=T0 + 0.2)
    assert ev is None, "não se preenche ordem em leilão"
    assert s._pendente is not None, "a ordem segue na fila"

def test_apos_preencher_o_pendente_e_limpo():
    s = _sessao_pronta(latencia_ms=100)
    s._relogio = lambda: T0 + 0.15
    _forca_pendente(s, direcao=1)
    ev = s.empurra_snapshot(_snap(T0 + 0.15, 170_000, 170_005), ts=T0 + 0.15)
    assert ev is not None
    assert s._pendente is None
    assert s.posicao is not None

def test_filtro_desligado_por_padrao():
    assert SessaoA9("WINZ26").filtro_confluencia is False

def test_filtro_recusa_sem_contexto_de_microestrutura():
    s = _sessao_pronta(filtro=True)
    s.micro = None
    assert s._conflui() is False, "sem contexto não se aprova entrada"

def test_filtro_recusa_longe_de_zona():
    s = _sessao_pronta(filtro=True)
    s.micro = {"dist_zona": 40.0, "ofi_1s": 99.0, "absorcao": "compra"}
    assert s._conflui() is False

def test_filtro_aprova_com_zona_e_ofi():
    s = _sessao_pronta(filtro=True)
    s.micro = {"dist_zona": 8.0, "ofi_1s": 12.0, "absorcao": None}
    assert s._conflui() is True

def test_filtro_aprova_com_zona_e_absorcao():
    s = _sessao_pronta(filtro=True)
    s.micro = {"dist_zona": 8.0, "ofi_1s": 0.0, "absorcao": "venda"}
    assert s._conflui() is True

def test_filtro_recusa_zona_sem_fluxo():
    s = _sessao_pronta(filtro=True)
    s.micro = {"dist_zona": 5.0, "ofi_1s": 0.0, "absorcao": None}
    assert s._conflui() is False

def test_filtro_limite_de_zona_e_15():
    s = _sessao_pronta(filtro=True)
    s.micro = {"dist_zona": 15.0, "ofi_1s": 5.0, "absorcao": None}
    assert s._conflui() is True
    s.micro = {"dist_zona": 15.1, "ofi_1s": 5.0, "absorcao": None}
    assert s._conflui() is False
