"""Microestrutura: microprice, book skew, OFI e detectores.

OFI — OS TRÊS CENÁRIOS DE PREÇO
    Para cada lado (bid e ask) existem três casos: preço subiu, preço igual,
    preço desceu. A fórmula é ASSIMÉTRICA e testar só o caso "igual" esconde
    o erro mais comum (usar Q(t)-Q(t-1) sempre).

    Com P_b subindo:    ΔW_b = +Q_b(t)        (fila nova no preço novo)
    Com P_b igual:      ΔW_b = Q_b(t)-Q_b(t-1)
    Com P_b descendo:   ΔW_b = -Q_b(t-1)      (fila antiga sumiu)
"""
from __future__ import annotations

import os
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.lado import LADO_ASK, LADO_BID  # noqa: E402
from winbookcore.dominio.mercado import Snapshot  # noqa: E402
from winbookcore.dominio.microestrutura import (  # noqa: E402
    AGRESSAO_MIN_ABSORCAO, LeituraFluxo, OfiRolante, absorcao, book_skew,
    distancia_zonas, exaustao, microprice, ofi, utilizavel,
)

T = datetime(2026, 11, 21, 10, 0, 0)


def _snap(bid_preco, bid_vol, ask_preco, ask_vol, extras_bid=(), extras_ask=()):
    """Book com o nível 0 dado e níveis extras opcionais."""
    ladder = [(LADO_BID, int(bid_preco), int(bid_vol)),
              (LADO_ASK, int(ask_preco), int(ask_vol))]
    for p, v in extras_bid:
        ladder.append((LADO_BID, int(p), int(v)))
    for p, v in extras_ask:
        ladder.append((LADO_ASK, int(p), int(v)))
    return Snapshot(ts=T, t_recv_ns=1, bid=float(bid_preco), ask=float(ask_preco),
                    ladder=tuple(ladder))


# ------------------------------------------------------------ utilizável
def test_livro_normal_e_utilizavel():
    assert utilizavel(_snap(170_000, 10, 170_005, 10)) is True


def test_livro_em_leilao_nao_e_utilizavel():
    s = Snapshot(ts=T, t_recv_ns=1, bid=170_000.0, ask=170_000.0,
                 ladder=((LADO_BID, 170_000, 10), (LADO_ASK, 170_000, 10)))
    assert utilizavel(s) is False


def test_livro_com_preco_zero_nao_e_utilizavel():
    s = Snapshot(ts=T, t_recv_ns=1, bid=0.0, ask=170_005.0,
                 ladder=((LADO_BID, 0, 10), (LADO_ASK, 170_005, 10)))
    assert utilizavel(s) is False


def test_none_nao_e_utilizavel():
    assert utilizavel(None) is False


# --------------------------------------------------------- microprice
def test_microprice_equilibrado_e_o_mid():
    s = _snap(170_000, 10, 170_010, 10)      # I = 0.5
    assert microprice(s) == pytest.approx(170_005.0)


def test_microprice_puxa_para_o_ask_com_fila_grande_no_bid():
    """Fila grande no bid = comprador que não consegue ser servido."""
    s = _snap(170_000, 30, 170_010, 10)      # I = 30/40 = 0.75
    esperado = 0.75 * 170_010 + 0.25 * 170_000
    assert microprice(s) == pytest.approx(esperado)
    assert microprice(s) > 170_005.0


def test_microprice_puxa_para_o_bid_com_fila_grande_no_ask():
    s = _snap(170_000, 10, 170_010, 30)      # I = 10/40 = 0.25
    assert microprice(s) < 170_005.0


def test_microprice_sem_fila_devolve_mid():
    s = Snapshot(ts=T, t_recv_ns=1, bid=170_000.0, ask=170_010.0, ladder=())
    # ladder vazio -> utilizavel() é True se bid/ask válidos, mas não há nível
    r = microprice(s)
    assert r == pytest.approx(170_005.0)


def test_microprice_de_leilao_e_none():
    s = Snapshot(ts=T, t_recv_ns=1, bid=170_000.0, ask=170_000.0,
                 ladder=((LADO_BID, 170_000, 10), (LADO_ASK, 170_000, 10)))
    assert microprice(s) is None


# ---------------------------------------------------------- book skew
def test_book_skew_equilibrado_e_zero():
    s = _snap(170_000, 10, 170_005, 10,
              extras_bid=[(169_995, 10)], extras_ask=[(170_010, 10)])
    assert book_skew(s) == pytest.approx(0.0)


def test_book_skew_positivo_quando_bid_domina():
    s = _snap(170_000, 90, 170_005, 10)
    assert book_skew(s) == pytest.approx((90 - 10) / 100)


def test_book_skew_limites():
    s = _snap(170_000, 100, 170_005, 0)
    assert book_skew(s) == pytest.approx(1.0)
    s2 = _snap(170_000, 0, 170_005, 100)
    assert book_skew(s2) == pytest.approx(-1.0)


def test_book_skew_usa_os_5_niveis():
    """Diferença entre skew e microprice: skew olha profundidade."""
    topo_igual = _snap(170_000, 50, 170_005, 50,
                       extras_bid=[(169_995, 1)], extras_ask=[(170_010, 99)])
    assert book_skew(topo_igual) < 0, "ask tem muito mais lote nos outros níveis"
    # microprice olha só o topo, que está equilibrado
    assert microprice(topo_igual) == pytest.approx(170_002.5)


# ---------------------------------------------------------------- OFI
def test_ofi_bid_sobe_soma_a_fila_nova():
    """P_b subiu: ΔW_b = +Q_b(t), não a diferença."""
    a = _snap(170_000, 10, 170_010, 10)
    b = _snap(170_005, 20, 170_010, 10)      # bid subiu, fila agora 20
    # ΔW_b = +20 ; ΔW_a = Q_a(t)-Q_a(t-1) = 0 -> OFI = 20
    assert ofi(a, b) == pytest.approx(20.0)


def test_ofi_bid_mesmo_preco_usa_diferenca():
    a = _snap(170_000, 10, 170_010, 10)
    b = _snap(170_000, 25, 170_010, 10)
    assert ofi(a, b) == pytest.approx(15.0)


def test_ofi_bid_desce_remove_a_fila_antiga():
    a = _snap(170_005, 30, 170_015, 10)
    b = _snap(170_000, 5, 170_015, 10)       # bid desceu
    # ΔW_b = -Q_b(t-1) = -30 ; ΔW_a = 0 -> OFI = -30
    assert ofi(a, b) == pytest.approx(-30.0)


def test_ofi_ask_sobe_remove_fila_antiga():
    a = _snap(170_000, 10, 170_005, 40)
    b = _snap(170_000, 10, 170_010, 8)       # ask subiu
    # ΔW_b = 0 ; ΔW_a = -Q_a(t-1) = -40 -> OFI = 0 - (-40) = +40
    assert ofi(a, b) == pytest.approx(40.0)


def test_ofi_ask_desce_soma_fila_nova():
    a = _snap(170_000, 10, 170_010, 20)
    b = _snap(170_000, 10, 170_005, 15)      # ask desceu
    # ΔW_b = 0 ; ΔW_a = +Q_a(t) = +15 -> OFI = -15
    assert ofi(a, b) == pytest.approx(-15.0)


def test_ofi_ask_mesmo_preco_usa_diferenca():
    a = _snap(170_000, 10, 170_005, 20)
    b = _snap(170_000, 10, 170_005, 50)
    # ΔW_b = 0 ; ΔW_a = 50-20 = 30 -> OFI = -30
    assert ofi(a, b) == pytest.approx(-30.0)


def test_ofi_sem_anterior_e_zero():
    assert ofi(None, _snap(170_000, 10, 170_005, 10)) == 0.0


def test_ofi_com_leilao_e_zero():
    a = _snap(170_000, 10, 170_005, 10)
    leilao = Snapshot(ts=T, t_recv_ns=1, bid=170_000.0, ask=170_000.0,
                      ladder=((LADO_BID, 170_000, 10), (LADO_ASK, 170_000, 10)))
    assert ofi(a, leilao) == 0.0


def test_ofi_rolante_soma_por_janela():
    r = OfiRolante(janelas=(1.0, 5.0))
    base = _snap(170_000, 10, 170_005, 10)
    r.empurra(base, ts=100.0)
    # bid E ask sobem (o ask precisa subir junto senão o book fica cruzado).
    # P_b subiu -> ΔW_b = +Q_b(t) = +20
    # P_a subiu -> ΔW_a = -Q_a(t-1) = -10
    # OFI = 20 - (-10) = 30
    r.empurra(_snap(170_002, 20, 170_007, 10), ts=100.5)
    assert r.soma(1.0, 100.5) == pytest.approx(30.0)
    # volta tudo: bid desce -> -Q_b_ant = -20 ; ask desce -> +Q_a(t) = +10
    # OFI = -20 - 10 = -30
    r.empurra(_snap(170_000, 5, 170_005, 10), ts=104.0)
    assert r.soma(1.0, 104.0) == pytest.approx(-30.0)
    assert r.soma(5.0, 104.0) == pytest.approx(0.0), "janela de 5 s soma os dois"


def test_ofi_rolante_zera():
    r = OfiRolante()
    r.empurra(_snap(170_000, 10, 170_005, 10), ts=100.0)
    r.empurra(_snap(170_005, 20, 170_005, 10), ts=101.0)
    r.zera()
    assert r.soma(5.0, 101.0) == 0.0


# --------------------------------------------------------- absorção
def _leitura(**kw):
    base = dict(vol_compra=0.0, vol_venda=0.0, preco_ini=170_000.0,
                preco_fim=170_000.0, q_bid=50.0, q_bid_antes=50.0,
                q_ask=50.0, q_ask_antes=50.0, ofi_1s=0.0)
    base.update(kw)
    return LeituraFluxo(**base)


def test_absorcao_de_compra():
    """Compra forte, preço não sobe, oferta repõe."""
    l = _leitura(vol_compra=200.0, vol_venda=20.0,
                 preco_ini=170_000.0, preco_fim=170_000.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) == "compra"


def test_absorcao_de_venda():
    l = _leitura(vol_venda=200.0, vol_compra=20.0,
                 preco_ini=170_000.0, preco_fim=170_000.0,
                 q_bid=80.0, q_bid_antes=50.0)
    assert absorcao(l, dist_zona=5.0) == "venda"


def test_absorcao_precisa_de_zona():
    l = _leitura(vol_compra=500.0, vol_venda=10.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=50.0) is None


def test_absorcao_precisa_de_volume_minimo():
    l = _leitura(vol_compra=AGRESSAO_MIN_ABSORCAO - 1, vol_venda=1.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) is None


def test_absorcao_exige_preco_parado_ou_contrario():
    """Compra forte COM o preço subindo não é absorção: é consumo."""
    l = _leitura(vol_compra=200.0, vol_venda=10.0,
                 preco_ini=170_000.0, preco_fim=170_030.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) is None


def test_absorcao_exige_recomposicao_da_fila_oposta():
    """Sem oferta reposta, o preço não andar é falta de liquidez, não absorção."""
    l = _leitura(vol_compra=200.0, vol_venda=10.0,
                 preco_ini=170_000.0, preco_fim=170_000.0,
                 q_ask=30.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) is None


# --------------------------------------------------------- exaustão
def test_exaustao_de_alta():
    """Agressão compradora morreu, OFI virou negativo, preço em zona."""
    l = _leitura(vol_compra=30.0, vol_venda=5.0, ofi_1s=-40.0)
    assert exaustao(l, 5.0, agressao_antes=400.0) == "alta"


def test_exaustao_de_baixa():
    l = _leitura(vol_venda=30.0, vol_compra=5.0, ofi_1s=+40.0)
    assert exaustao(l, 5.0, agressao_antes=400.0) == "baixa"


def test_exaustao_exige_queda_de_agressao():
    """Fluxo ainda forte não é exaustão — mesmo com OFI contra."""
    l = _leitura(vol_compra=300.0, vol_venda=100.0, ofi_1s=-40.0)
    assert exaustao(l, 5.0, agressao_antes=400.0) is None


def test_exaustao_precisa_de_zona():
    l = _leitura(vol_compra=30.0, vol_venda=5.0, ofi_1s=-40.0)
    assert exaustao(l, 80.0, agressao_antes=400.0) is None


def test_exaustao_sem_historico_nao_dispara():
    l = _leitura(vol_compra=30.0, vol_venda=5.0, ofi_1s=-40.0)
    assert exaustao(l, 5.0, agressao_antes=0.0) is None


# ------------------------------------------------------- zona
def test_distancia_zonas_pega_a_mais_proxima():
    assert distancia_zonas(170_010.0, [170_000.0, 170_100.0]) == pytest.approx(10.0)


def test_distancia_zonas_sem_zona_e_infinita():
    assert distancia_zonas(170_000.0, []) == float("inf")
