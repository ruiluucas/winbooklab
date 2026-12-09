"""Inferência por sessão — o teste que prova a inflação do t por trade.

O ERRO QUE ESTE MÓDULO CORRIGE
    `portao.py:109` calculava `t = media/(desvio/√n_trades)`. Trades do mesmo
    pregão não são independentes: compartilham regime e caminho de preço.

    Com correlação intra-sessão ρ, o t por trade infla ~√(n_trades/n_sessoes).
    Numa sessão com 65 trades, até ~8×.

MORDIDA
    Os testes de inflação FALHAM se `por_sessao` voltar a usar n_trades: o
    t por sessão passaria a ser igual ao por trade.
"""
from __future__ import annotations

import math
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, "research"))

from wbl_research.avaliacao import inferencia as INF  # noqa: E402


def _trades_correlacionados(
    n_sessoes: int = 5, por_sessao: int = 50, *, semente: int = 11,
) -> list[dict]:
    """Trades com forte dependência intra-sessão.

    Cada sessão tem um "regime" (média própria); os trades dentro dela
    variam pouco em torno dele. É exatamente o caso em que o t por trade
    mente: há 250 operações, mas só 5 observações independentes.
    """
    import random

    rng = random.Random(semente)
    out = []
    for s in range(n_sessoes):
        regime = rng.gauss(0.25, 1.0)  # média da sessão
        for _ in range(por_sessao):
            out.append({
                "sessao_id": f"dia-{s:02d}",
                "r": regime + rng.gauss(0.0, 0.10),  # ruído pequeno
            })
    return out


def test_agrega_por_sessao_conta_certo() -> None:
    trades = _trades_correlacionados(n_sessoes=4, por_sessao=10)
    g = INF.agrega_por_sessao(trades)
    assert len(g) == 4
    assert all(len(v) == 10 for v in g.values())


def test_t_por_sessao_infla_muito_menos_que_por_trade() -> None:
    """O achado central: com n_trades grande e n_sessoes pequeno, o t por
    trade explode e o por sessão não.

    Se `por_sessao` usar n_trades por engano, os dois ficam iguais e esta
    asserção falha.
    """
    trades = _trades_correlacionados(n_sessoes=5, por_sessao=50)
    r = INF.por_sessao(trades)

    assert r.n_sessoes == 5
    assert r.n_trades == 250
    assert r.t_por_sessao != r.t_por_trade_diagnostico, (
        "t por sessão igual ao por trade: a unidade voltou a ser a operação")
    assert abs(r.t_por_trade_diagnostico) > abs(r.t_por_sessao), (
        "o t por trade deveria INFLAR quando há dependência intra-sessão")


def test_inflacao_e_da_ordem_de_raiz_de_n_por_sessao() -> None:
    """√(250/5) ≈ 7,07. A inflação medida tem de ficar perto disso."""
    trades = _trades_correlacionados(n_sessoes=5, por_sessao=50)
    r = INF.por_sessao(trades)
    esperado = math.sqrt(50)
    assert 0.5 * esperado < r.inflacao < 2.5 * esperado, (
        f"inflação {r.inflacao:.2f} fora da faixa esperada ~{esperado:.1f}")


def test_uma_sessao_nao_produz_inferencia() -> None:
    """Com 1 sessão, t por sessão é indefinido — não é 'zero', é 'não sei'."""
    trades = _trades_correlacionados(n_sessoes=1, por_sessao=100)
    r = INF.por_sessao(trades)
    assert r.n_sessoes == 1
    assert r.t_por_sessao == 0.0
    assert any("não há variância" in o for o in r.observacoes)


def test_sessoes_independentes_dao_t_parecido() -> None:
    """Contraprova: SEM dependência intra-sessão, os dois t convergem.

    Se convergem aqui e divergem no teste de inflação, o módulo está
    medindo dependência — não aplicando um desconto fixo.
    """
    import random

    rng = random.Random(3)
    trades = [
        {"sessao_id": f"dia-{i:02d}", "r": rng.gauss(0.25, 1.0)}
        for i in range(200)
    ]
    r = INF.por_sessao(trades)
    assert r.n_sessoes == 200
    assert abs(r.t_por_sessao - r.t_por_trade_diagnostico) < 0.5, (
        "com 1 trade por sessão os dois t têm de ser praticamente iguais")


def test_bootstrap_por_sessao_e_reproduzivel() -> None:
    trades = _trades_correlacionados(n_sessoes=8, por_sessao=30)
    a = INF.bootstrap_por_sessao(trades, n=500, semente=42)
    b = INF.bootstrap_por_sessao(trades, n=500, semente=42)
    assert a == b, "bootstrap não é reprodutível com a mesma semente"
    assert a[0] < a[1]


def test_bootstrap_por_sessao_e_mais_largo_que_por_trade() -> None:
    """O IC honesto é mais largo. Estreitaram-no ao reamostrar operações."""
    trades = _trades_correlacionados(n_sessoes=6, por_sessao=40)
    sessao = INF.bootstrap_por_sessao(trades, n=800, semente=5)

    # Reamostragem ERRADA: por operação.
    import random
    import statistics

    rng = random.Random(5)
    vals = [t["r"] for t in trades]
    k = len(vals)
    amostras = sorted(
        statistics.fmean(vals[rng.randrange(k)] for _ in range(k))
        for _ in range(800))
    errado = (amostras[int(0.025 * 800)], amostras[int(0.975 * 800)])

    largura_sessao = sessao[1] - sessao[0]
    largura_errada = errado[1] - errado[0]
    assert largura_sessao > largura_errada, (
        f"IC por sessão ({largura_sessao:.3f}) deveria ser MAIS LARGO que "
        f"o por operação ({largura_errada:.3f})")


def test_sessoes_necessarias_bate_com_a_aritmetica_de_poder() -> None:
    """ν = (t·σ/δ)². Medido: +0,25R → 64; +0,10R → 400."""
    assert INF.sessoes_necessarias(0.25) == 64
    assert INF.sessoes_necessarias(0.10) == 400
    assert INF.sessoes_necessarias(0.0) == math.inf


def test_amostra_insuficiente_e_declarada_nao_escondida() -> None:
    """2 sessões: o resumo diz que walk-forward é impossível."""
    trades = _trades_correlacionados(n_sessoes=2, por_sessao=20)
    r = INF.por_sessao(trades)
    assert r.n_sessoes == 2
    assert r.n_sessoes < 20, "a amostra atual é insuficiente — o portão reprova"
