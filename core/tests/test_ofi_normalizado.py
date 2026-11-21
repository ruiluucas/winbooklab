"""OFI normalizado por profundidade e taxa de recomposição L1.

POR QUE NORMALIZAR
    O impacto de preço em Cont/Kukanov/Stoikov depende do desequilíbrio
    DIVIDIDO pela profundidade: o mesmo OFI de +50 move muito o preço num
    livro raso (topo de 19) e quase nada num livro fundo (topo de 500).

    Sem normalizar, comparar OFI entre manhã (livro raso) e meio-dia (livro
    fundo) é comparar escalas diferentes.

POR QUE SEPARAR RECOMPOSIÇÃO DE CONSUMO
    Fila que diminui pode ser duas coisas opostas:

      - consumo: alguém comeu o lote e ninguém repôs -> o preço tende a andar
      - absorção: alguém comeu, o lotes VOLTARAM -> o preço tende a parar

    A absorção do detector atual não distingue. `taxa_recomposicao_l1` mede
    exatamente o volume reposto sem o preço andar.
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
    OfiRolante, ofi_normalizado, profundidade_l1, recomposicao_por_lado,
    recomposicao_passiva,
)

T = datetime(2026, 11, 21, 10, 0, 0)


def _snap(bid, qb, ask, qa):
    return Snapshot(ts=T, t_recv_ns=1, bid=float(bid), ask=float(ask),
                    ladder=((LADO_BID, int(bid), int(qb)),
                            (LADO_ASK, int(ask), int(qa))))


# ------------------------------------------------- profundidade L1
def test_profundidade_e_media_do_topo():
    s = _snap(170_000, 30, 170_005, 10)
    assert profundidade_l1(s) == pytest.approx(20.0)


def test_profundidade_de_livro_vazio_e_zero():
    s = Snapshot(ts=T, t_recv_ns=1, bid=170_000.0, ask=170_005.0, ladder=())
    assert profundidade_l1(s) == 0.0


def test_profundidade_de_leilao_e_zero():
    s = Snapshot(ts=T, t_recv_ns=1, bid=170_000.0, ask=170_000.0,
                 ladder=((LADO_BID, 170_000, 50), (LADO_ASK, 170_000, 50)))
    assert profundidade_l1(s) == 0.0


def test_profundidade_de_none_e_zero():
    assert profundidade_l1(None) == 0.0


# ------------------------------------------------ normalização
def test_ofi_normalizado_divide_pela_profundidade():
    assert ofi_normalizado(40.0, 20.0) == pytest.approx(2.0)


def test_mesmo_ofi_em_livro_raso_vale_mais():
    """A razão da normalização: raso amplifica, fundo dilui."""
    raso = ofi_normalizado(50.0, 10.0)
    fundo = ofi_normalizado(50.0, 250.0)
    assert raso == pytest.approx(5.0)
    assert fundo == pytest.approx(0.2)
    assert raso > fundo * 20


def test_ofi_normalizado_sem_profundidade_e_zero():
    """Dividir por zero daria infinito e envenenaria a média do app."""
    assert ofi_normalizado(50.0, 0.0) == 0.0
    assert ofi_normalizado(50.0, -3.0) == 0.0


def test_ofi_normalizado_preserva_o_sinal():
    assert ofi_normalizado(-80.0, 20.0) == pytest.approx(-4.0)


# --------------------------------------------- recomposição
def test_fila_aumenta_no_mesmo_preco_e_recomposicao():
    a = _snap(170_000, 10, 170_005, 10)
    b = _snap(170_000, 40, 170_005, 10)
    rec_b, rec_a = recomposicao_por_lado(a, b)
    assert rec_b == pytest.approx(30.0)
    assert rec_a == pytest.approx(0.0)
    assert recomposicao_passiva(a, b) == pytest.approx(30.0)


def test_fila_diminui_no_mesmo_preco_e_consumo_nao_recomposicao():
    a = _snap(170_000, 50, 170_005, 50)
    b = _snap(170_000, 10, 170_005, 50)
    assert recomposicao_passiva(a, b) == 0.0


def test_preco_que_anda_nao_e_recomposicao():
    """Bid subiu: a fila do topo é outra, não é recarga da antiga."""
    a = _snap(170_000, 10, 170_005, 10)
    b = _snap(170_005, 90, 170_010, 10)
    assert recomposicao_passiva(a, b) == 0.0


def test_recomposicao_dos_dois_lados_soma():
    a = _snap(170_000, 10, 170_005, 10)
    b = _snap(170_000, 25, 170_005, 40)
    rec_b, rec_a = recomposicao_por_lado(a, b)
    assert rec_b == pytest.approx(15.0)
    assert rec_a == pytest.approx(30.0)
    assert recomposicao_passiva(a, b) == pytest.approx(45.0)


def test_recomposicao_com_leilao_e_zero():
    a = _snap(170_000, 10, 170_005, 10)
    leilao = Snapshot(ts=T, t_recv_ns=1, bid=170_000.0, ask=170_000.0,
                      ladder=((LADO_BID, 170_000, 90), (LADO_ASK, 170_000, 90)))
    assert recomposicao_passiva(a, leilao) == 0.0


def test_recomposicao_sem_anterior_e_zero():
    assert recomposicao_passiva(None, _snap(170_000, 10, 170_005, 10)) == 0.0


# ------------------------------------------- integração no OfiRolante
def test_rolante_acumula_profundidade_e_recomposicao():
    r = OfiRolante(janelas=(1.0, 5.0))
    r.empurra(_snap(170_000, 10, 170_005, 10), ts=100.0)
    r.empurra(_snap(170_000, 40, 170_005, 10), ts=100.5)

    # profundidades: 10 e 25 -> média 17,5
    assert r.profundidade_media(1.0, 100.5) == pytest.approx(17.5)
    # recomposição do passo 2: bid 10 -> 40 = +30
    assert r.recomposicao(1.0, 100.5) == pytest.approx(30.0)


def test_rolante_profundidade_sem_amostra_e_zero():
    assert OfiRolante().profundidade_media(1.0) == 0.0


def test_rolante_expira_profundidade_e_recomposicao():
    r = OfiRolante(janelas=(1.0,), guarda_s=1.0)
    r.empurra(_snap(170_000, 10, 170_005, 10), ts=100.0)
    r.empurra(_snap(170_000, 60, 170_005, 10), ts=100.5)
    assert r.recomposicao(1.0, 100.5) == pytest.approx(50.0)
    # em t=102 a janela de 1 s começa em 101: tudo expirou
    assert r.recomposicao(1.0, 102.0) == 0.0
    assert r.profundidade_media(1.0, 102.0) == 0.0


def test_rolante_zera_tudo():
    r = OfiRolante()
    r.empurra(_snap(170_000, 10, 170_005, 10), ts=100.0)
    r.empurra(_snap(170_000, 50, 170_005, 10), ts=100.5)
    r.zera()
    assert r.profundidade_media(5.0, 101.0) == 0.0
    assert r.recomposicao(5.0, 101.0) == 0.0
    assert r.soma(5.0, 101.0) == 0.0
