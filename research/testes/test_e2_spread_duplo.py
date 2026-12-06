"""E2 — o spread é cobrado DUAS VEZES no round trip do simulador.

O DEFEITO (05/12/2026, achado E2) — CRÍTICO, e o E1 não o pega
    `PerfilDeExecucao()` reparte o custo do domínio em dois campos:

        custo_lado_pts = (EMOL + CORRETAGEM) / 2 = 2,53   taxas por lado
        slippage_pts   = (SPREAD + SLIPPAGE) / 2 = 2,50   spread/lado, cruzar

    A identidade `(custo_lado_pts + slippage_pts) * 2 == CUSTO == 10,06` vale,
    e é isso que o E1 verifica. **A aritmética está certa.**

    O erro está em COMO o executador usa esses números:

        executa_mercado():  preco_medio = preço_do_book + direcao * slippage_pts

    E `preço_do_book` já é o preço de CRUZAMENTO: compra consome o ASK, venda
    consome o BID. O spread está dentro dele.

    Round trip medido, book com spread 5 e 5 níveis cheios:

        compra em 171.007,50  = ask 171.005 + 2,50
        venda  em 170.997,50  = bid 171.000 - 2,50
        cruzamento          = 10,00 pts  <- spread 5 (no book) + 2x slippage 2,5
        + custo_por_contrato =  5,06 pts  <- taxas
        ---------------------------------
        total               = 15,06 pts

    Declarado: 10,06. Aplicado: 15,06. **5,00 pts de spread contados duas
    vezes** — uma no preço do book, outra no `slippage_pts`.

DECISÃO DO DONO DO PROJETO (05/12/2026)
    É BUG, não cenário de estresse. O contrato do código já resolve:
    `LivroParaExecucao` já cruza o spread; `slippage_pts` foi documentado como
    "parcela de cruzamento", então somá-lo de novo duplica.

    Base correta: spread 5,00 + emol 2,56 + corretagem 2,50 + slippage
    ADICIONAL 0,00 = **10,06**. Slippage adicional só existe quando calibrado
    contra execução real (preço esperado vs efetivamente executado) — e aí é
    cenário de ESTRESSE nomeado, não custo-base.

O QUE ESTES TESTES EXIGEM
    1. O round trip do perfil DEFAULT custa 10,06 — nem mais, nem menos.
    2. O componente de cada parcela é provado separadamente, para que somar de
       novo não passe despercebido: taxa, spread e slippage adicional.
    3. Um perfil de estresse existe e custa MAIS — mas é explícito, não default.

ESTES TESTES FALHAM NO CÓDIGO DE HOJE. É a prova de que o defeito é real.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "research"))
sys.path.insert(0, str(RAIZ / "core" / "python"))

from winbookcore.dominio.parametros import (  # noqa: E402
    CORRETAGEM_PTS, EMOL_PTS, SLIPPAGE_PTS, SPREAD_PTS,
)
from wbl_research.execucao.simulador import (  # noqa: E402
    LivroParaExecucao, PerfilDeExecucao, custo_por_contrato, executa_mercado,
)

CUSTO_DOMINIO = SPREAD_PTS + EMOL_PTS + CORRETAGEM_PTS + SLIPPAGE_PTS


def _livro(bid: float = 171_000.0, ask: float = 171_005.0, vol: float = 10_000):
    """Book com 5 níveis de cada lado e liquidez de sobra (não é a fila o tema)."""
    ladder = [(2, bid - 5 * i, vol) for i in range(5)] + \
             [(1, ask + 5 * i, vol) for i in range(5)]
    return LivroParaExecucao(ladder, bid, ask)


def _round_trip_pts(perfil, livro=None):
    """Entrada e saída a mercado. Pontos que a operação CUSTA, positivo = custo."""
    livro = livro or _livro()
    fluxo = 1e12                      # liquidez não é a variável; não truncar
    compra = executa_mercado(perfil, livro, 1, 1, fluxo)
    venda = executa_mercado(perfil, livro, -1, 1, fluxo)
    assert compra.preco_medio is not None and venda.preco_medio is not None
    cruzamento = compra.preco_medio - venda.preco_medio
    return cruzamento + custo_por_contrato(perfil)


# ------------------------------------------------------- o defeito, medido


def test_perfil_default_custa_o_custo_dominio_na_ida_e_volta():
    """O número que todo relatório usa. Tem de ser 10,06, não 15,06."""
    p = PerfilDeExecucao()
    custo = _round_trip_pts(p)
    assert custo == pytest.approx(CUSTO_DOMINIO, abs=1e-6), (
        f"round trip do perfil default = {custo:.2f} pts, esperado "
        f"{CUSTO_DOMINIO:.2f}. A diferenca de {custo - CUSTO_DOMINIO:.2f} pts "
        f"e o spread cobrado duas vezes: uma no preco do book (ASK/BID) e "
        f"outra no `slippage_pts`.")


def test_spread_nao_entra_duas_vezes():
    """Dobrar o spread do book não pode dobrar o custo: só a parcela de spread."""
    p = PerfilDeExecucao()
    estreito = _round_trip_pts(p, _livro(171_000.0, 171_002.0))   # spread 2
    largo = _round_trip_pts(p, _livro(171_000.0, 171_010.0))      # spread 10
    # O book mais largo custa exatamente 8 pts a mais (10 - 2), UMA vez.
    assert largo - estreito == pytest.approx(8.0, abs=1e-6), (
        f"variar o spread do book em 8 pts mudou o custo em "
        f"{largo - estreito:.2f}: algum componente esta somando o spread de novo")


def test_componentes_somam_ao_dominio_uma_vez_cada():
    """Taxa, spread e slippage, cada um provado isolado."""
    # Só taxas: book PERFEITO (bid == ask), nenhum spread para cruzar.
    p = PerfilDeExecucao(slippage_pts=0.0)
    sem_spread = _round_trip_pts(p, _livro(171_000.0, 171_000.0))
    assert sem_spread == pytest.approx(EMOL_PTS + CORRETAGEM_PTS, abs=1e-6), (
        f"com book de spread zero o custo devia ser so taxa "
        f"({EMOL_PTS + CORRETAGEM_PTS:.2f}); deu {sem_spread:.2f}")

    # Book com spread 5 e nenhum slippage extra: custa spread + taxas.
    com_spread = _round_trip_pts(p, _livro(171_000.0, 171_005.0))
    assert com_spread == pytest.approx(SPREAD_PTS + EMOL_PTS + CORRETAGEM_PTS,
                                       abs=1e-6), (
        f"spread de 5 no book devia custar 5 + taxas; deu {com_spread:.2f}")


# --------------------------------------------------- estresse é explícito


def test_estresse_custa_mais_e_nao_e_o_default():
    """Slippage adicional existe — mas nomeado, e nunca como base."""
    base = PerfilDeExecucao()
    duro = PerfilDeExecucao(slippage_pts=base.slippage_pts + 2.5)
    custo_duro = _round_trip_pts(duro)

    assert custo_duro > _round_trip_pts(base), (
        "o cenario de estresse tem de custar MAIS que o base")
    # +2,5 por lado = +5 no round trip.
    assert custo_duro - _round_trip_pts(base) == pytest.approx(5.0, abs=1e-6)


def test_estresse_nunca_afrouxa():
    """Já garantido em `validar()`, mas o default é que importa aqui."""
    with pytest.raises(ValueError):
        PerfilDeExecucao(estresse=0.8)
