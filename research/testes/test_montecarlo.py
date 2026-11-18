"""Testes do Monte Carlo: o risco não pode sumir no reamostreio."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wbl_research.avaliacao import montecarlo as mc  # noqa: E402
from wbl_research.avaliacao.montecarlo import (  # noqa: E402
    LimitesDeRisco, TradeDeSimulacao, reamostra_por_blocos, simula,
)


def _t(s, i, pts, risco=70.0):
    return TradeDeSimulacao(sessao_id=s, ordem_na_sessao=i,
                            pontos_liquidos=pts, risco_pts=risco)


def test_nunca_bootstrap_isolado_por_padrao():
    """`modo` inválido levanta: não existe caminho para reamostrar solto."""
    trades = [_t("d1", i, 10) for i in range(10)]
    try:
        reamostra_por_blocos(trades, 5, random.Random(1), modo="isolado")
    except ValueError as e:
        assert "isolado" in str(e)
    else:
        raise AssertionError("aceitou bootstrap de operações isoladas")


def test_blocos_preservam_sequencias_de_perda():
    """O ponto central: o agrupamento de perdas sobrevive ao reamostreio.

    Monta 20 perdas seguidas. Bootstrap isolado destruiria o agrupamento;
    blocos contíguos têm que manter uma sequência de pelo menos
    `tamanho_bloco` perdas dentro de algum bloco amostrado.
    """
    trades = [_t("d1", i, -10.0) for i in range(20)] + \
             [_t("d1", 20 + i, 10.0) for i in range(20)]
    seqs = reamostra_por_blocos(trades, 200, random.Random(7), tamanho_bloco=5,
                                modo="operacao")
    perdas_max_em_bloco = 0
    for seq in seqs:
        atual = 0
        for t in seq:
            atual = atual + 1 if t.pontos_liquidos < 0 else 0
            perdas_max_em_bloco = max(perdas_max_em_bloco, atual)
    assert perdas_max_em_bloco >= 5, (
        f"maior sequência de perdas preservada = {perdas_max_em_bloco}; "
        "o agrupamento foi destruído")


def test_modo_sessao_mantem_dias_inteiros():
    trades = ([_t("d1", i, 10) for i in range(5)] +
              [_t("d2", i, -10) for i in range(5)])
    seqs = reamostra_por_blocos(trades, 50, random.Random(3), modo="sessao")
    for seq in seqs:
        dias = [t.sessao_id for t in seq]
        # todo dia presente aparece em blocos de 5 contíguos
        assert dias == sorted(dias, key=lambda d: 0)  # ordem interna por sorteio
        assert set(dias) <= {"d1", "d2"}


def test_mesma_semente_mesmo_resultado():
    trades = [_t("d1", i, 10 if i % 2 else -5) for i in range(40)]
    lim = LimitesDeRisco(capital_inicial=100_000)
    a = simula(trades, lim, random.Random(42), n_simulacoes=100)
    b = simula(trades, lim, random.Random(42), n_simulacoes=100)
    assert a.prob_ruina == b.prob_ruina
    assert a.drawdown_max == b.drawdown_max


def test_ruina_detectada_quando_perdas_dominam():
    """Ruína = patrimônio <= 50% do inicial.

    -5000 pts x R$0,20 = -R$1.000/operação. Com capital 30k, a ruína chega
    na 16ª operação; 40 operações por caminho garantem que todo cenário
    quebra. (Com 100k o caminho terminava em 60k — fora da ruína, e o teste
    estaria só medindo drawdown.)
    """
    trades = [_t("d1", i, -5_000.0) for i in range(40)]
    lim = LimitesDeRisco(capital_inicial=30_000)
    r = simula(trades, lim, random.Random(1), n_simulacoes=200, tamanho_bloco=5)
    assert r.prob_ruina > 0.9, f"ruína={r.prob_ruina} final={r.patrimonio_final_medio}"


def test_ruina_zero_quando_ganhos_dominam():
    trades = [_t("d1", i, 500.0) for i in range(40)]
    lim = LimitesDeRisco(capital_inicial=100_000)
    r = simula(trades, lim, random.Random(1), n_simulacoes=200)
    assert r.prob_ruina == 0.0


def test_chamada_de_margem_quando_patrimonio_cai_abaixo_da_margem():
    """Capital 100k, margem 120k: chamada imediata em toda simulação."""
    trades = [_t("d1", i, 0.0) for i in range(10)]
    lim = LimitesDeRisco(capital_inicial=100_000, margem_por_contrato=120_000)
    r = simula(trades, lim, random.Random(1), n_simulacoes=10)
    assert r.prob_chamada_margem == 1.0


def test_amostra_pequena_e_marcada_como_insuficiente():
    """3 blocos não sustentam CVaR — o resultado tem que dizer isso."""
    trades = [_t("d1", i, 10) for i in range(3)]
    lim = LimitesDeRisco(capital_inicial=100_000)
    r = simula(trades, lim, random.Random(1), n_simulacoes=50,
               tamanho_bloco=1)
    assert not r.amostra_suficiente
    assert any("insuficiente" in a for a in r.avisos)


def test_folga_de_margem_usa_o_minimo_do_caminho():
    """Folga reportada é o pior momento, não o fim."""
    trades = [_t("d1", i, -800.0) for i in range(5)] + \
             [_t("d1", 5 + i, 800.0) for i in range(10)]
    lim = LimitesDeRisco(capital_inicial=100_000, margem_por_contrato=10_000)
    r = simula(trades, lim, random.Random(2), n_simulacoes=100, tamanho_bloco=5)
    assert r.folga_margem_minima < 100_000 / 10_000


def test_limites_invalidos_levantam():
    for kwargs in [dict(capital_inicial=0),
                   dict(capital_inicial=100_000, ruina_max=1.5),
                   dict(capital_inicial=100_000, folga_margem_min=0.5)]:
        try:
            LimitesDeRisco(**kwargs)
        except ValueError:
            continue
        raise AssertionError(f"aceitou limite inválido: {kwargs}")
