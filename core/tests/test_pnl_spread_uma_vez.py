from __future__ import annotations

import pytest

from winbookcore.aplicacao.sessao import SessaoA9
from winbookcore.dominio.parametros import CUSTO, CUSTO_SEM_SPREAD

ALVO = 100.0
STOP = 70.0

def _sessao_com_posicao(direcao=1, entrada=171_005.0):
    s = SessaoA9("WINZ26", modo="paper", latencia_execucao_ms=0)
    s.ligar("paper", None)
    s.posicao = {
        "abre": 0.0, "entrada": entrada, "direcao": direcao, "borda": entrada,
        "alvo": ALVO, "stop": STOP,
        "alvoPreco": entrada + direcao * ALVO,
        "stopPreco": entrada - direcao * STOP,
    }
    return s

def test_pnl_nao_cobra_o_spread_duas_vezes():
    s = _sessao_com_posicao()
    ev = s._gerencia(171_005.0 + ALVO)
    assert ev is not None and ev["motivo"] == "alvo"

    esperado = ALVO - CUSTO_SEM_SPREAD
    assert ev["pnl"] == pytest.approx(esperado, abs=0.05), (
        f"pnl={ev['pnl']} e o esperado era {esperado:.2f} "
        f"(alvo {ALVO} - taxas {CUSTO_SEM_SPREAD}). "
        f"Se der {ALVO - CUSTO:.2f}, o spread foi cobrado duas vezes: uma no "
        f"preço de entrada (ask/bid) e outra dentro de CUSTO={CUSTO}.")

def test_pnl_no_stop_tambem_e_taxas_sem_spread():
    s = _sessao_com_posicao()
    ev = s._gerencia(171_005.0 - STOP)
    assert ev is not None and ev["motivo"] == "stop"

    esperado = -STOP - CUSTO_SEM_SPREAD
    assert ev["pnl"] == pytest.approx(esperado, abs=0.05), (
        f"pnl={ev['pnl']} e o esperado era {esperado:.2f}")

def test_venda_cobra_o_mesmo_que_compra():
    s = _sessao_com_posicao(direcao=-1, entrada=171_000.0)
    ev = s._gerencia(171_000.0 - ALVO)

    esperado = ALVO - CUSTO_SEM_SPREAD
    assert ev["pnl"] == pytest.approx(esperado, abs=0.05), (
        f"venda deu {ev['pnl']} e a compra dá {esperado:.2f} — o custo tem de "
        "ser simétrico entre os lados")

def test_custo_sem_spread_e_so_as_taxas():
    from winbookcore.dominio import parametros as P
    assert CUSTO_SEM_SPREAD == pytest.approx(
        P.EMOL_PTS + P.CORRETAGEM_PTS + P.SLIPPAGE_PTS, abs=1e-9)
    assert CUSTO - CUSTO_SEM_SPREAD == pytest.approx(P.SPREAD_PTS, abs=1e-9), (
        "a diferença entre CUSTO e CUSTO_SEM_SPREAD tem de ser EXATAMENTE o "
        "spread — é ele que a entrada já paga no cruzamento")
