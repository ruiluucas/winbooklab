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

def test_agressao_janela_anterior_nao_infla_depois_de_gap():
    r = RastreadorMicroestrutura(janela_fluxo_s=3.0)

    for i in range(5):
        r.empurra_tick(_tick(0.0 + i * 0.1, 170_000.0, 2.0))
    assert r._vol_janela == pytest.approx(10.0)

    r.empurra_tick(_tick(600.0, 170_000.0, 1.0))

    assert r._agressao_janela_anterior == pytest.approx(11.0), (
        f"base inflada pelo buraco: {r._agressao_janela_anterior}")

def test_agressao_janela_anterior_com_um_tick_por_vez():
    r = RastreadorMicroestrutura(janela_fluxo_s=3.0)
    r.empurra_tick(_tick(0.0, 170_000.0, 7.0))
    r.empurra_tick(_tick(0.5, 170_000.0, 3.0))
    r.empurra_tick(_tick(4.0, 170_000.0, 1.0))
    assert r._agressao_janela_anterior == pytest.approx(11.0)

    r.empurra_tick(_tick(9.0, 170_000.0, 2.0))
    assert r._agressao_janela_anterior == pytest.approx(3.0)

def test_perfil_ignora_preco_zero_ou_negativo():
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

def test_pendente_e_descartado_ao_desligar():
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

def test_sigma_incremental_igual_ao_batch_no_rastreador():
    from winbookcore.dominio.a9_incremental import DesvioIncremental
    from winbookcore.aplicacao.sessao import _desvio

    mids = [170_000.0 + (i % 17) * 5.0 for i in range(60)]
    d = DesvioIncremental()
    for m in mids:
        d.add(m)

    assert d.sigma() == _desvio(mids)
