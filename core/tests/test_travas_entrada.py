"""As três travas de entrada bloqueiam o que devem (08/12/2026).

POR QUE ESTE ARQUIVO EXISTE

    A auditoria visual de 08/12 apontou quatro trades errados:

        #30, #42  vendiam quando o preço JÁ repicava, porque a janela de
                  agressão de 30 s ainda carregava o saldo vendedor da
                  pernada que tinha acabado
        #10, #19  entraram em borda "sem nível", criada só por tempo parado
                  em `zonas_de()`, e contra o movimento

    As três travas foram escritas para barrar exatamente esses casos. Testes
    que só verificam "a função devolve bool" não provam nada — o teste tem de
    MORDER: falhar quando a trava é desligada.

    Cada teste abaixo tem duas metades:
        (a) com a trava LIGADA, a entrada é bloqueada;
        (b) com a trava DESLIGADA, a entrada PASSA (prova que foi a trava).
"""
from __future__ import annotations

import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

import pytest  # noqa: E402

from winbookcore.dominio import a9  # noqa: E402
from winbookcore.dominio import parametros as P  # noqa: E402


# ══════════════════════════════════ 1. filtro direcional (EMA + inclinação)
def test_venda_proibida_quando_mid_acima_da_ema_e_ema_subindo(monkeypatch):
    """O caso #30/#42: mercado em alta, regra quer vender -> barra."""
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", True)
    mid, ema_agora, ema_antes = 167_200.0, 167_150.0, 167_120.0
    assert a9.bloqueia_direcional(mid, ema_agora, ema_antes) is True


def test_compra_proibida_quando_mid_abaixo_da_ema_e_ema_caindo(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", True)
    mid, ema_agora, ema_antes = 167_000.0, 167_050.0, 167_080.0
    assert a9.bloqueia_direcional_baixa(mid, ema_agora, ema_antes) is True


def test_sem_a_flag_nada_e_bloqueado(monkeypatch):
    """MORDIDA: com a flag desligada, o mesmo input passa."""
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", False)
    assert a9.bloqueia_direcional(167_200.0, 167_150.0, 167_120.0) is False
    assert a9.bloqueia_direcional_baixa(167_000.0, 167_050.0, 167_080.0) is False


def test_empate_nao_bloqueia(monkeypatch):
    """Mercado parado não é tendência: mid == ema ou inclinação 0 passa."""
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", True)
    assert a9.bloqueia_direcional(167_100.0, 167_100.0, 167_090.0) is False
    assert a9.bloqueia_direcional(167_200.0, 167_150.0, 167_150.0) is False


def test_sem_historico_nao_bloqueia(monkeypatch):
    """Sem EMA de 20 s atrás, não se barra entrada por falta de dado."""
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", True)
    assert a9.bloqueia_direcional(167_200.0, 167_150.0, None) is False
    assert a9.bloqueia_direcional_baixa(167_000.0, None, 167_080.0) is False


# ══════════════════════════════════ 2. instantâneo (2 s)
def test_venda_barrada_se_compra_domina_nos_ultimos_2s(monkeypatch):
    """O núcleo do #30/#42: 30 s diz venda, 2 s diz compra -> barra."""
    monkeypatch.setattr(a9, "FILTRO_INSTANTANEO", True)
    monkeypatch.setattr(a9, "EXIGIR_MID_INSTANTANEO", True)
    # direcao -1 (venda), compra domina na janela curta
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
    # venda, venda domina e preço cai -> alinhado
    assert a9.bloqueia_instantaneo(-1, 5, 40, 167_190.0, 167_200.0) is False


def test_sem_flag_instantanea_passa(monkeypatch):
    """MORDIDA: com a flag desligada, o caso do #30 passa."""
    monkeypatch.setattr(a9, "FILTRO_INSTANTANEO", False)
    assert a9.bloqueia_instantaneo(-1, 40, 5, 167_210.0, 167_200.0) is False


# ══════════════════════════════════ 3. nível real de VP
def test_bloqueia_fora_de_nivel_vp(monkeypatch):
    """O caso #10/#19: mid longe de POC/VAH/VAL -> barra."""
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", True)
    niveis = (167_000.0, 167_100.0, 167_200.0)
    assert a9.bloqueia_sem_nivel(167_150.0, niveis) is True   # 50 pts de tudo


def test_perto_de_nivel_vp_passa(monkeypatch):
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", True)
    niveis = (167_000.0, 167_100.0, 167_200.0)
    assert a9.bloqueia_sem_nivel(167_110.0, niveis) is False  # 10 pts do VAH


def test_vp_vazio_nao_bloqueia(monkeypatch):
    """No começo do dia o VP ainda não existe: não pode ficar mudo."""
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", True)
    assert a9.bloqueia_sem_nivel(167_150.0, ()) is False


def test_sem_flag_nivel_passa(monkeypatch):
    """MORDIDA: com a flag desligada, o mid longe de tudo passa."""
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", False)
    assert a9.bloqueia_sem_nivel(167_150.0, (167_000.0,)) is False


# ══════════════════════════════════ EMA: alpha e causalidade
def test_alpha_meia_vida_derivacao():
    """Após uma meia-vida, o peso do valor antigo cai à metade."""
    mv = 25.0
    # 25 atualizações de 1 s cada = uma meia-vida
    alpha = a9.alpha_de_meia_vida(mv, 1.0)
    restante = (1.0 - alpha) ** int(mv)
    assert abs(restante - 0.5) < 1e-9


def test_ema_nao_olha_adiante():
    """Causal: a EMA em t depende só do que veio até t."""
    seq = [100.0, 110.0, 105.0, 130.0]
    alpha = 0.5
    e = None
    saida = []
    for v in seq:
        e = a9.ema(e, v, alpha)
        saida.append(e)
    # recalcular com metade da série dá o mesmo prefixo
    e2 = None
    for v in seq[:2]:
        e2 = a9.ema(e2, v, alpha)
    assert saida[1] == e2


def test_flags_desligadas_por_padrao(monkeypatch):
    """As travas existem mas ficam DESLIGADAS: medidas, não pagam.

    MEDIDO em 08/12 (research/ablacao_travas_a9.py): 0 de 7 combinações
    melhoraram o líquido. Ligadas pioravam de −866,4 para −1.021,0 / −1.076,2.

    Se alguém ligar por engano, este teste avisa que a decisão foi medida e
    revertida por número — não por esquecimento.
    """
    assert P.FILTRO_DIRECIONAL is False
    assert P.FILTRO_INSTANTANEO is False
    assert P.EXIGIR_NIVEL_VP is False


def test_com_todas_desligadas_o_a9_e_o_do_baseline(monkeypatch):
    """Com as flags off, as travas não interferem em nenhuma decisão."""
    monkeypatch.setattr(a9, "FILTRO_DIRECIONAL", False)
    monkeypatch.setattr(a9, "FILTRO_INSTANTANEO", False)
    monkeypatch.setattr(a9, "EXIGIR_NIVEL_VP", False)

    # caso que SERIA barrado com as travas ligadas (venda em alta)
    assert a9.bloqueia_direcional(167_200.0, 167_150.0, 167_120.0) is False
    assert a9.bloqueia_instantaneo(-1, 40, 5, 167_210.0, 167_200.0) is False
    assert a9.bloqueia_sem_nivel(167_150.0, (167_000.0,)) is False
