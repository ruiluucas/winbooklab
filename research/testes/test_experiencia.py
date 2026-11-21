"""Testes da captura de experiência: ordem, excursão, custo e limites.

O QUE ESTES TESTES PROTEGEM
    1. MAE/MFE não se confundem com o resultado (trade que perdeu pode ter ido
       longe a favor — e é isso que alvo/trailing exploram).
    2. `mfe_antes_da_mae` é a informação que evita simular alvo sobre um trade
       que teria morrido antes: invertê-la fabrica alpha.
    3. A razão de agressão devolve None com fita vazia — não 0,5.
    4. O caminho amostrado preserva o primeiro e o último ponto.
"""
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
    c.observa(998.0, 10_000)      # 2 contra
    c.observa(1012.0, 20_000)     # 12 a favor
    c.observa(1006.0, 30_000)
    a = c.fecha(motivo="a9:saida:alvo", pontos_liquidos=6.0)
    assert a.mae_pts == 2.0
    assert a.mfe_pts == 12.0
    assert a.ms_ate_mae == 10_000
    assert a.ms_ate_mfe == 20_000
    assert a.mfe_antes_da_mae is False   # o adverso veio primeiro


def test_excursao_vendido_inverte_o_sinal():
    c = _cap(-1)
    c.observa(990.0, 1_000)       # para um vendedor, -10 no mid é A FAVOR
    c.observa(1010.0, 2_000)      # e +10 é contra
    a = c.fecha(motivo="x", pontos_liquidos=-10.0)
    assert a.mae_pts == 10.0
    assert a.mfe_pts == 10.0
    assert a.mfe_antes_da_mae is True    # favorável primeiro, adverso depois


def test_favoravel_primeiro_flagra_o_caso_perigoso():
    """Trade que foi 20 a favor e depois morreu: alvo de 20 seria LOTERIA
    sem olhar a ordem; com a flag, a simulação sabe que o stop de -5 teria
    matado antes."""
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
    assert a.mfe_antes_da_mae is None   # MAE = 0: não há ordem entre extremos


def test_razao_de_agressao_sem_fita_e_none_nao_meio():
    assert ResumoTick().razao is None
    assert AgressaoEntre().como_dict()["razao_neg"] is None


def test_janela_de_agressao_poda_e_separa_unidades():
    j = JanelaDeAgressao(janela_s=35.0)
    j.empurra(0.0, +1, 5)
    j.empurra(1.0, -1, 2)
    j.empurra(2.0, 0, 9)            # indefinido não entra em lado nenhum
    j.empurra(40.0, -1, 1)          # empurra o t=0 para fora
    inst = agressao_na_entrada(j)
    assert inst["toque_1s"]["n"] == 1
    assert inst["toque_1s"]["neg_venda"] == 1
    # t=2 está fora dos últimos 5 s? Não: 40-5=35, portanto t=2 saiu.
    # Só o tick de t=40 fica na janela de 5 s.
    jan5 = inst["janela_5s"]
    assert jan5["neg_compra"] == 0 and jan5["neg_venda"] == 1
    # contagem e volume não se misturam
    assert jan5["razao_vol"] == 0.0
    # o indefinido aparece na janela em que ele vive (a de 35 s só se
    # ele estivesse dentro); aqui ele saiu no mesmo corte
    assert jan5["neg_indefinido"] == 0


def test_desequilibrio_simetrico():
    a = AgressaoEntre(neg_compra=9, neg_venda=1)
    b = AgressaoEntre(neg_compra=1, neg_venda=9)
    assert abs(desequilibrio(a) + desequilibrio(b)) < 1e-9
    assert desequilibrio(AgressaoEntre(neg_compra=3, neg_venda=3)) == 0.0
    assert desequilibrio(AgressaoEntre(neg_compra=3, neg_venda=0)) is None


def test_caminho_amostrado_guarda_primeiro_e_ultimo():
    c = _cap(1, passo=500)
    for i in range(0, 3000, 100):     # 30 snaps de 100 ms
        c.observa(1000.0 + (i % 700) / 10.0, i)
    a = c.fecha(motivo="x", pontos_liquidos=1.0)
    cam = c.caminho
    assert a.tem_caminho is True
    assert cam.ts[0] == 0
    # O VALOR do último bucket é sempre o último mid visto — é o que casa
    # com a saída realizada. O ts é o início do bucket (2500), não o instante
    # do último mid dentro dele.
    assert cam.pontos[-1] == round((1000.0 + (2900 % 700) / 10.0) - 1000.0, 1)
    assert cam.ts[-1] == 2500
    assert all((b - a_) <= 500 for a_, b in zip(cam.ts, cam.ts[1:]))
    assert len(cam.ts) <= 7            # 3 s a 500 ms: ~6 pontos, não 30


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
