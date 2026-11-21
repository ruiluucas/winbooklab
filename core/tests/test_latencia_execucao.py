"""Latência de execução e filtro de confluência na SessaoA9.

O PROBLEMA QUE A LATÊNCIA RESOLVE
    Sem atraso, o sinal detectado em t0 era preenchido no preço de t0. No
    mercado real a ordem sai 50–150 ms depois, e o preço andou nesse tempo.
    Isso é lookahead bias puro: o backtest vê o futuro que o operador não vê.

    Com `latencia_execucao_ms > 0`, a ordem fica pendente e só é preenchida no
    primeiro snapshot com `ts >= t0 + latência`, no ask (compra) ou bid (venda).

ESTES TESTES PROVAM
    1. `latencia_execucao_ms = 0` mantém o comportamento antigo (sem pendente);
    2. com 100 ms, o preço de preenchimento é o do FUTURO, não o do sinal;
    3. variação adversa de 50 ms entra no preço (slippage real para o lado ruim);
    4. leilão não preenche ordem pendente;
    5. o evento carrega `sinal_em`, `preco_sinal` e `slippage`;
    6. o filtro de confluência recusa sem contexto, e aprova com zona + fluxo.
"""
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
    """Sessão com zonas/pernadas prontas e uma posição pendente forçada."""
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
    """Coloca uma ordem na fila sem passar pela decisão (isola o mecanismo)."""
    s._pendente = {
        "t_sinal": t_sinal,
        "t_executa": t_sinal + lat_ms / 1000.0,
        "preco_sinal": preco_sinal,
        "direcao": direcao,
        "borda": preco_sinal,
    }


# ------------------------------------------------- sem latência
def test_sem_latencia_nao_cria_pendente():
    s = _sessao_pronta(latencia_ms=0)
    assert s._pendente is None
    assert s.latencia_execucao_ms == 0


def test_sem_latencia_abre_no_proprio_mid():
    """Caminho de referência: preço de entrada == preço do sinal."""
    s = _sessao_pronta(latencia_ms=0)
    ev = s._abre(170_005.0, 1, 170_000.0, T0, 60.0, 30.0, 10, 2)
    assert ev["entrada"] == 170_005.0
    assert "slippage" not in ev, "sem latência não há slippage a relatar"


# ------------------------------------------------- com latência
def test_pendente_nao_abre_antes_do_prazo():
    s = _sessao_pronta(latencia_ms=100)
    _forca_pendente(s)
    # t0 + 50 ms (ainda dentro da latência)
    ev = s.empurra_snapshot(_snap(T0 + 0.05, 170_000, 170_005), ts=T0 + 0.05)
    assert ev is None, "não pode preencher antes de 100 ms"
    assert s._pendente is not None
    assert s.posicao is None


def test_preenche_no_preco_do_instante_futuro():
    """LOOKAHEAD: sinal em 170.005, mercado subiu; compra paga o ask NOVO."""
    s = _sessao_pronta(latencia_ms=100)
    s._relogio = lambda: T0 + 0.12      # já passou o prazo
    _forca_pendente(s, direcao=1, preco_sinal=170_000.0)
    ev = s.empurra_snapshot(_snap(T0 + 0.12, 170_020, 170_025), ts=T0 + 0.12)

    assert ev is not None and ev["evento"] == "entrada"
    assert ev["entrada"] == 170_025.0, "compra preenche no ASK do futuro"
    assert ev["entrada"] != 170_000.0, "NÃO usa o preço do sinal"
    assert ev["preco_sinal"] == 170_000.0
    assert ev["slippage"] == pytest.approx(25.0), "25 pts contra a compra"


def test_variacao_adversa_50ms_aparece_no_preenchimento():
    """O caso que o pedido da Fase 4 descreve explicitamente.

    Sinal em t0 a 170.000. Em t0+50ms o preço sobe 15 pts (adverso para quem
    compra). Em t0+120ms (depois da latência de 100 ms) o fill tem de refletir
    o preço ruim, não o bom.
    """
    s = _sessao_pronta(latencia_ms=100)
    _forca_pendente(s, direcao=1, preco_sinal=170_000.0)

    # 50 ms depois: mercado andou contra, mas ainda pendente
    ev1 = s.empurra_snapshot(_snap(T0 + 0.05, 170_015, 170_020), ts=T0 + 0.05)
    assert ev1 is None and s._pendente is not None

    # 120 ms: primeiro evento após o prazo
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


# ------------------------------------------------ filtro de confluência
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
