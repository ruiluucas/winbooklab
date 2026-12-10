from __future__ import annotations

import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

import pytest  # noqa: E402

from winbookcore.dominio import a9  # noqa: E402
from winbookcore.dominio import parametros as P  # noqa: E402

def test_venda_proibida_quando_mid_acima_da_ema_e_ema_subindo(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", True)
    mid, ema_agora, ema_antes = 167_200.0, 167_150.0, 167_120.0
    assert a9.bloqueia_direcional(mid, ema_agora, ema_antes) is True

def test_compra_proibida_quando_mid_abaixo_da_ema_e_ema_caindo(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", True)
    mid, ema_agora, ema_antes = 167_000.0, 167_050.0, 167_080.0
    assert a9.bloqueia_direcional_baixa(mid, ema_agora, ema_antes) is True

def test_sem_a_flag_nada_e_bloqueado(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", False)
    assert a9.bloqueia_direcional(167_200.0, 167_150.0, 167_120.0) is False
    assert a9.bloqueia_direcional_baixa(167_000.0, 167_050.0, 167_080.0) is False

def test_empate_nao_bloqueia(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", True)
    assert a9.bloqueia_direcional(167_100.0, 167_100.0, 167_090.0) is False
    assert a9.bloqueia_direcional(167_200.0, 167_150.0, 167_150.0) is False

def test_sem_historico_nao_bloqueia(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", True)
    assert a9.bloqueia_direcional(167_200.0, 167_150.0, None) is False
    assert a9.bloqueia_direcional_baixa(167_000.0, None, 167_080.0) is False

def test_venda_barrada_se_compra_domina_nos_ultimos_2s(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_INSTANTANEO", True)
    monkeypatch.setattr(a9, "EXIGIR_MID_INSTANTANEO", True)
    bloqueia = a9.bloqueia_instantaneo(-1, comp_2s=40, vend_2s=5,
                                       mid_atual=167_210.0,
                                       mid_passado=167_200.0)
    assert bloqueia is True

def test_compra_barrada_se_preco_cai_nos_ultimos_2s(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_INSTANTANEO", True)
    monkeypatch.setattr(a9, "EXIGIR_MID_INSTANTANEO", True)
    bloqueia = a9.bloqueia_instantaneo(+1, comp_2s=40, vend_2s=5,
                                       mid_atual=167_190.0,
                                       mid_passado=167_200.0)
    assert bloqueia is True

def test_instantaneo_alinha_deixa_passar(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_INSTANTANEO", True)
    monkeypatch.setattr(a9, "EXIGIR_MID_INSTANTANEO", True)
    assert a9.bloqueia_instantaneo(-1, 5, 40, 167_190.0, 167_200.0) is False

def test_sem_flag_instantanea_passa(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_INSTANTANEO", False)
    assert a9.bloqueia_instantaneo(-1, 40, 5, 167_210.0, 167_200.0) is False

def test_bloqueia_fora_de_nivel_vp(monkeypatch):
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", True)
    niveis = (167_000.0, 167_100.0, 167_200.0)
    assert a9.bloqueia_sem_nivel(167_150.0, niveis) is True

def test_perto_de_nivel_vp_passa(monkeypatch):
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", True)
    niveis = (167_000.0, 167_100.0, 167_200.0)
    assert a9.bloqueia_sem_nivel(167_110.0, niveis) is False

def test_vp_vazio_nao_bloqueia(monkeypatch):
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", True)
    assert a9.bloqueia_sem_nivel(167_150.0, ()) is False

def test_sem_flag_nivel_passa(monkeypatch):
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", False)
    assert a9.bloqueia_sem_nivel(167_150.0, (167_000.0,)) is False

def test_alpha_meia_vida_derivacao():
    mv = 25.0
    alpha = a9.alpha_de_meia_vida(mv, 1.0)
    restante = (1.0 - alpha) ** int(mv)
    assert abs(restante - 0.5) < 1e-9

def test_ema_nao_olha_adiante():
    seq = [100.0, 110.0, 105.0, 130.0]
    alpha = 0.5
    e = None
    saida = []
    for v in seq:
        e = a9.ema(e, v, alpha)
        saida.append(e)
    e2 = None
    for v in seq[:2]:
        e2 = a9.ema(e2, v, alpha)
    assert saida[1] == e2

def test_flags_desligadas_por_padrao(monkeypatch):
    assert P.FILTRO_DIRECIONAL is False
    assert P.FILTRO_INSTANTANEO is False
    assert P.EXIGIR_NIVEL_VP is False

def test_com_todas_desligadas_o_a9_e_o_do_baseline(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", False)
    monkeypatch.setattr(a9, "FILTRO_INSTANTANEO", False)
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", False)

    assert a9.bloqueia_direcional(167_200.0, 167_150.0, 167_120.0) is False
    assert a9.bloqueia_instantaneo(-1, 40, 5, 167_210.0, 167_200.0) is False
    assert a9.bloqueia_sem_nivel(167_150.0, (167_000.0,)) is False
