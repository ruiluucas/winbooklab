from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wbl_research.experiencia.agressao import (AgressaoEntre, JanelaDeAgressao,
                                               agressao_na_entrada, desequilibrio)
from wbl_research.experiencia.amostra import CapturaDeTrade, ResumoTick

def _cap(direcao=1, mid=1000.0, passo=0):
    return CapturaDeTrade(sessao_id="2026-11-18", ordem=1, direcao=direcao,
                          entrada=1000.0, mid_entrada=mid, ts_entrada_ms=0,
                          passo_ms=passo)

def test_excursao_comprado():
    c = _cap(1)
    c.observa(998.0, 10_000)
    c.observa(1012.0, 20_000)
    c.observa(1006.0, 30_000)
    a = c.fecha(motivo="a9:saida:alvo", pontos_liquidos=6.0)
    assert a.mae_pts == 2.0
    assert a.mfe_pts == 12.0
    assert a.ms_ate_mae == 10_000
    assert a.ms_ate_mfe == 20_000
    assert a.mfe_antes_da_mae is False

def test_excursao_vendido_inverte_o_sinal():
    c = _cap(-1)
    c.observa(990.0, 1_000)
    c.observa(1010.0, 2_000)
    a = c.fecha(motivo="x", pontos_liquidos=-10.0)
    assert a.mae_pts == 10.0
    assert a.mfe_pts == 10.0
    assert a.mfe_antes_da_mae is True

def test_favoravel_primeiro_flagra_o_caso_perigoso():
    c = _cap(1)
    c.observa(1020.0, 5_000)
    c.observa(995.0, 60_000)
    a = c.fecha(motivo="a9:saida:stop", pontos_liquidos=-5.0)
    assert a.mfe_pts == 20.0 and a.mae_pts == 5.0
    assert a.mfe_antes_da_mae is True
    assert a.ms_ate_mfe == 5_000

def test_sem_extremo_a_bandeira_e_none():
    c = _cap(1)
    c.observa(1005.0, 1_000)
    a = c.fecha(motivo="x", pontos_liquidos=5.0)
    assert a.mfe_antes_da_mae is None

def test_razao_de_agressao_sem_fita_e_none_nao_meio():
    assert ResumoTick().razao is None
    assert AgressaoEntre().como_dict()["razao_neg"] is None

def test_janela_de_agressao_poda_e_separa_unidades():
    j = JanelaDeAgressao(janela_s=35.0)
    j.empurra(0.0, +1, 5)
    j.empurra(1.0, -1, 2)
    j.empurra(2.0, 0, 9)
    j.empurra(40.0, -1, 1)
    inst = agressao_na_entrada(j)
    assert inst["toque_1s"]["n"] == 1
    assert inst["toque_1s"]["neg_venda"] == 1
    jan5 = inst["janela_5s"]
    assert jan5["neg_compra"] == 0 and jan5["neg_venda"] == 1
    assert jan5["razao_vol"] == 0.0
    assert jan5["neg_indefinido"] == 0

def test_desequilibrio_simetrico():
    a = AgressaoEntre(neg_compra=9, neg_venda=1)
    b = AgressaoEntre(neg_compra=1, neg_venda=9)
    assert abs(desequilibrio(a) + desequilibrio(b)) < 1e-9
    assert desequilibrio(AgressaoEntre(neg_compra=3, neg_venda=3)) == 0.0
    assert desequilibrio(AgressaoEntre(neg_compra=3, neg_venda=0)) is None

def test_caminho_amostrado_guarda_primeiro_e_ultimo():
    c = _cap(1, passo=500)
    for i in range(0, 3000, 100):
        c.observa(1000.0 + (i % 700) / 10.0, i)
    a = c.fecha(motivo="x", pontos_liquidos=1.0)
    cam = c.caminho
    assert a.tem_caminho is True
    assert cam.ts[0] == 0
    assert cam.pontos[-1] == round((1000.0 + (2900 % 700) / 10.0) - 1000.0, 1)
    assert cam.ts[-1] == 2500
    assert all((b - a_) <= 500 for a_, b in zip(cam.ts, cam.ts[1:]))
    assert len(cam.ts) <= 7

def test_fita_fora_de_ordem_explode():
    j = JanelaDeAgressao()
    j.empurra(10.0, +1, 1)
    try:
        j.empurra(9.0, +1, 1)
    except RuntimeError:
        return
    raise AssertionError("fita fora de ordem deveria explodir")

def test_ponto_de_entrada_conta_como_snapshot():
    a = _cap(1).fecha(motivo="x", pontos_liquidos=0.0)
    assert a.n_snapshots == 1
    assert a.mae_pts == 0.0 and a.mfe_pts == 0.0
