"""Regressões da auditoria de 01/12/2026.

Cada teste aqui trava um defeito CONCRETO que foi encontrado lendo o código
e reproduzido. Sem eles, a correção volta na próxima refatoração — foi o que
aconteceu com os buracos de gap, corrigidos na v1 e revertidos na v2.

Nenhum teste deste arquivo depende de banco, MT5 ou rede.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.lado import LADO_ASK, LADO_BID  # noqa: E402
from winbookcore.dominio.mercado import Snapshot, Tick  # noqa: E402
from winbookcore.dominio.perfil_volume import RollingProfile, SessionProfile  # noqa: E402
from winbookcore.dominio.rastreador import RastreadorMicroestrutura  # noqa: E402

T0 = datetime(2026, 11, 21, 10, 0, 0)


def _tick(segundos: float, preco: float, vol: float, lado: int = 1) -> Tick:
    ts = T0 + timedelta(seconds=segundos)
    return Tick(ts=ts, symbol="WINZ26", time_msc=int(segundos * 1000),
                bid=preco - 2.5, ask=preco + 2.5, last=preco, volume=vol,
                lado=lado)


def _snap(segundos: float, preco: float = 170_000.0) -> Snapshot:
    ladder = ((LADO_BID, int(preco) - 5, 10), (LADO_ASK, int(preco) + 5, 10))
    return Snapshot(ts=T0 + timedelta(seconds=segundos), t_recv_ns=1,
                    bid=preco - 2.5, ask=preco + 2.5, ladder=ladder)


# --------------------------------------------------------------------------
# 1. Base da exaustão depois de um buraco de fita
# --------------------------------------------------------------------------
def test_agressao_janela_anterior_nao_infla_depois_de_gap():
    """A base da exaustão é o volume da janela ANTERIOR, não o que expirou.

    DEFEITO: `_expira_fluxo` somava tudo que saía no lote. Depois de um gap,
    o primeiro tick expirava 3 s + o buraco inteiro numa passada e a base
    virava aquele volume inflado — `exaustao()` nunca mais disparava, em
    silêncio, pelo resto da sessão.
    """
    r = RastreadorMicroestrutura(janela_fluxo_s=3.0)

    # 1 s de fluxo normal: 10 contratos.
    for i in range(5):
        r.empurra_tick(_tick(0.0 + i * 0.1, 170_000.0, 2.0))
    assert r._vol_janela == pytest.approx(10.0)

    # Buraco de 600 s e UM tick de 1 contrato depois dele. Tudo que estava na
    # janela sai de uma vez: os 10 da janela anterior MAIS o tick novo (que
    # entra e já está fora do corte). A captura acontece antes de qualquer
    # remoção, então a base é 11 — e NÃO os 600 s inteiros.
    r.empurra_tick(_tick(600.0, 170_000.0, 1.0))

    # O ponto do bug: a base tem de refletir a JANELA (volume vivo), nunca o
    # buraco. Antes da correção a base era "tudo que expirou no lote", que
    # inclui qualquer volume acumulado durante o gap.
    assert r._agressao_janela_anterior == pytest.approx(11.0), (
        f"base inflada pelo buraco: {r._agressao_janela_anterior}")


def test_agressao_janela_anterior_com_um_tick_por_vez():
    """Sentido oposto do bug: expirar 1 tick por vez não pode zerar a base."""
    r = RastreadorMicroestrutura(janela_fluxo_s=3.0)
    r.empurra_tick(_tick(0.0, 170_000.0, 7.0))
    r.empurra_tick(_tick(0.5, 170_000.0, 3.0))
    # t=4 com 1 contrato: os dois anteriores (7+3) saem e o tick novo entra e
    # já está fora do corte. Volume vivo antes da remoção = 11 (10 + ele).
    r.empurra_tick(_tick(4.0, 170_000.0, 1.0))
    assert r._agressao_janela_anterior == pytest.approx(11.0)

    r.empurra_tick(_tick(9.0, 170_000.0, 2.0))     # expira o tick de t=4
    # Base = volume vivo antes do corte (1 do t=4 + 2 do t=9 = 3), não 2 e
    # muito menos 11: é a janela, não o lote de expirados.
    assert r._agressao_janela_anterior == pytest.approx(3.0)


# --------------------------------------------------------------------------
# 2. Perfil de volume rejeita preço inválido
# --------------------------------------------------------------------------
def test_perfil_ignora_preco_zero_ou_negativo():
    """Tick de leilão com `last=0` degenerava POC/VAH/VAL."""
    sp = SessionProfile(bin_pontos=5)
    sp.soma(170_000.0, 100, 1)
    sp.soma(0.0, 100, 1)
    sp.soma(-5.0, 50, 1)

    r = sp.resumo()
    assert r.vol_total == pytest.approx(100.0)
    assert r.poc == pytest.approx(170_000.0)
    assert min(p for p in (r.val, r.vah) if p is not None) > 0


def test_rolling_ignora_preco_zero():
    rp = RollingProfile(janela_s=10.0, bin_pontos=5)
    rp.soma_em(0.0, 170_000.0, 100, 1)
    rp.soma_em(1.0, 0.0, 500, 1)
    assert rp.resumo().vol_total == pytest.approx(100.0)


# --------------------------------------------------------------------------
# 3. Caminho de latência: o pendente não pode morrer nem envelhecer
# --------------------------------------------------------------------------
def test_pendente_e_descartado_ao_desligar():
    """`parar()` desliga `ativo` — a ordem pendente morre junto.

    DEFEITO: `empurra_snapshot` saía cedo com `not ativo` e deixava
    `_pendente` em pé para sempre; a sessão seguinte herdava ordem órfã.
    """
    from winbookcore.aplicacao.sessao import SessaoA9

    agora = [1000.0]
    s = SessaoA9("WINZ26", modo="paper", latencia_execucao_ms=100,
                 relogio=lambda: agora[0])
    s.ligar("paper")
    s._pendente = {"direcao": 1, "t_executa": 1010.0, "alvo": 50.0,
                   "stop": 30.0, "preco_sinal": 170_000.0}

    s.parar()
    s.empurra_snapshot(_snap(0.0), ts=1.0)

    assert s._pendente is None, "ordem pendente sobreviveu ao desligamento"
    assert s.posicao is None


# --------------------------------------------------------------------------
# 4. Equivalência ponta a ponta do sigma (o teste que ficou vermelho)
# --------------------------------------------------------------------------
def test_sigma_incremental_igual_ao_batch_no_rastreador():
    """`DesvioIncremental.sigma()` tem de bater com `_desvio()` exatamente."""
    from winbookcore.dominio.a9_incremental import DesvioIncremental
    from winbookcore.aplicacao.sessao import _desvio

    mids = [170_000.0 + (i % 17) * 5.0 for i in range(60)]
    d = DesvioIncremental()
    for m in mids:
        d.add(m)

    assert d.sigma() == _desvio(mids)
