"""O P&L do trade cobra o spread UMA vez, não duas (08/12/2026).

O DEFEITO
    `_gerencia` fazia `pnl = bruto - CUSTO`, com `CUSTO = 10,06` (que inclui
    os 5,00 de spread INTEIROS).

    Mas `bruto` é o deslocamento medido A PARTIR DA ENTRADA, e a entrada foi
    preenchida no ask (compra) ou bid (venda) por `_executa_pendente`. Ou seja:
    o meio spread de cruzamento JÁ está dentro do preço de entrada.

    E a saída compara contra o MID (`av = (mid - entrada) * direcao`) — não
    cruza o book. Então a saída NÃO paga o outro meio.

    Resultado: o meio spread pago na entrada + os 5,00 inteiros de `CUSTO`
    cobravam o spread uma vez e meia. Medido no dia 08/12, 65 trades:
        cobrado : -1.353,9 pts
        correto : -1.191,4 pts
        excesso : +162 pts — e o erro é CONTRA a estratégia

A CONTA CERTA
    entrada no book : 2,50 (meio spread, já no preço)
    saída no mid    : 0,00 (não cruza)
    taxas           : 5,06 (emol 2,56 + corretagem 2,50)
    ------------------------------
    round-trip      : 10,06  ->  pnl = bruto - CUSTO_SEM_SPREAD

MORDIDA PROVADA
    Trocando `CUSTO_SEM_SPREAD` de volta para `CUSTO` em `sessao.py`, o teste
    `test_pnl_nao_cobra_o_spread_duas_vezes` falha com delta de 5,00.
"""
from __future__ import annotations

import pytest

from winbookcore.aplicacao.sessao import SessaoA9
from winbookcore.dominio.parametros import CUSTO, CUSTO_SEM_SPREAD

ALVO = 100.0
STOP = 70.0


def _sessao_com_posicao(direcao=1, entrada=171_005.0):
    """Sessão com posição aberta e alvo/stop fixos, para fechar controlado."""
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
    """Fecha no alvo e confere: o líquido tem de ser alvo - taxas, não - 10,06."""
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
    """A assimetria tem de valer nos dois lados, não só no alvo."""
    s = _sessao_com_posicao()
    ev = s._gerencia(171_005.0 - STOP)
    assert ev is not None and ev["motivo"] == "stop"

    esperado = -STOP - CUSTO_SEM_SPREAD
    assert ev["pnl"] == pytest.approx(esperado, abs=0.05), (
        f"pnl={ev['pnl']} e o esperado era {esperado:.2f}")


def test_venda_cobra_o_mesmo_que_compra():
    """O custo não pode depender da direção."""
    s = _sessao_com_posicao(direcao=-1, entrada=171_000.0)
    ev = s._gerencia(171_000.0 - ALVO)

    esperado = ALVO - CUSTO_SEM_SPREAD
    assert ev["pnl"] == pytest.approx(esperado, abs=0.05), (
        f"venda deu {ev['pnl']} e a compra dá {esperado:.2f} — o custo tem de "
        "ser simétrico entre os lados")


def test_custo_sem_spread_e_so_as_taxas():
    """A constante nova não pode ganhar vida própria."""
    from winbookcore.dominio import parametros as P
    assert CUSTO_SEM_SPREAD == pytest.approx(
        P.EMOL_PTS + P.CORRETAGEM_PTS + P.SLIPPAGE_PTS, abs=1e-9)
    assert CUSTO - CUSTO_SEM_SPREAD == pytest.approx(P.SPREAD_PTS, abs=1e-9), (
        "a diferença entre CUSTO e CUSTO_SEM_SPREAD tem de ser EXATAMENTE o "
        "spread — é ele que a entrada já paga no cruzamento")
