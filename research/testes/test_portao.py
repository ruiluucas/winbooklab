"""Testes do portão — a parte mais importante é provar que ele RECUSA.

Um portão só é real se for capaz de rejeitar. Estes testes constroem
estratégias deliberadamente lucrativas e verificam que elas são reprovadas
quando falta evidência.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wbl_research.avaliacao import portao  # noqa: E402
from wbl_research.avaliacao.portao import Evidencia  # noqa: E402


class _MC:
    def __init__(self, prob_ruina=0.0, drawdown_max=0.05, folga=5.0,
                 amostra_suficiente=True, n_blocos=100):
        self.prob_ruina = prob_ruina
        self.drawdown_max = drawdown_max
        self.folga_margem_minima = folga
        self.amostra_suficiente = amostra_suficiente
        self.n_blocos = n_blocos


class _Lim:
    ruina_max = 0.01
    drawdown_max = 0.20
    folga_margem_min = 2.0


def _ev(**kw):
    base = dict(
        n_sessoes=60, n_trades=1200, expectancia_r=0.25, desvio_r=1.0,
        mc=_MC(), limites=_Lim(), tentativas_declaradas=1,
        resultado_vs_baseline=0.10, regime_estavel=True)
    base.update(kw)
    return Evidencia(**base)


def test_estrategia_solida_passa():
    v = portao.avalia(_ev())
    assert v.aprovado, v.resumo()


def test_lucro_alto_sem_sessoes_suficientes_e_reprovado():
    """O caso central: backtest lindo em 3 dias falsos 'dias'."""
    v = portao.avalia(_ev(n_sessoes=3, expectancia_r=5.0))
    assert not v.aprovado
    assert any(x.criterio == "amostra_sessoes" for x in v.vetos)


def test_lucro_alto_com_poucas_operacoes_e_reprovado():
    v = portao.avalia(_ev(n_trades=12, expectancia_r=4.0))
    assert not v.aprovado
    assert any(x.criterio == "amostra_trades" for x in v.vetos)


def test_expectativa_negativa_reprova():
    v = portao.avalia(_ev(expectancia_r=-0.01))
    assert not v.aprovado
    assert any(x.criterio == "expectativa" for x in v.vetos)


def test_ruina_acima_do_limite_reprova_mesmo_com_lucro():
    """'Não aceitar aumento de lucro com risco desproporcional de ruína'."""
    v = portao.avalia(_ev(expectancia_r=3.0, mc=_MC(prob_ruina=0.15)))
    assert not v.aprovado
    assert any(x.criterio == "ruina" for x in v.vetos)


def test_drawdown_acima_do_limite_reprova():
    v = portao.avalia(_ev(mc=_MC(drawdown_max=0.60)))
    assert not v.aprovado
    assert any(x.criterio == "drawdown" for x in v.vetos)


def test_folga_de_margem_insuficiente_reprova():
    v = portao.avalia(_ev(mc=_MC(folga=1.05)))
    assert not v.aprovado
    assert any(x.criterio == "margem" for x in v.vetos)


def test_sem_montecarlo_reprova():
    v = portao.avalia(_ev(mc=None))
    assert not v.aprovado
    assert any(x.criterio == "montecarlo" for x in v.vetos)


def test_montecarlo_instavel_reprova():
    v = portao.avalia(_ev(mc=_MC(amostra_suficiente=False, n_blocos=3)))
    assert not v.aprovado
    assert any(x.criterio == "montecarlo_amostra" for x in v.vetos)


def test_sem_baseline_reprova():
    v = portao.avalia(_ev(resultado_vs_baseline=None))
    assert not v.aprovado
    assert any(x.criterio == "incremental" for x in v.vetos)


def test_pior_que_a_baseline_reprova():
    v = portao.avalia(_ev(resultado_vs_baseline=-0.05))
    assert not v.aprovado
    assert any(x.criterio == "incremental" for x in v.vetos)


def test_muitas_tentativas_exigem_mais_evidencia():
    """Buscar 10.000 vezes e escolher a melhor exige prova 10.000x forte."""
    lim_1 = portao.limiar_deflacionado(2.0, 1)
    lim_10k = portao.limiar_deflacionado(2.0, 10_000)
    assert lim_1 == 2.0
    assert lim_10k > 4.0, lim_10k


def test_resultado_que_sobrevive_a_uma_busca_morre_na_deflacao():
    """O MESMO resultado bruto passa com 1 tentativa e morre com 10.000.

    É a demonstração central do controle de múltiplos testes: nada no dado
    mudou, só o número de buscas que aquele resultado sobreviveu.
    """
    kwargs = dict(expectancia_r=0.3, desvio_r=1.0, n_trades=100)  # t = 3.0
    v1 = portao.avalia(_ev(tentativas_declaradas=1, **kwargs))
    v2 = portao.avalia(_ev(tentativas_declaradas=10_000, **kwargs))

    assert v1.aprovado, v1.resumo()
    assert not v2.aprovado
    assert any(x.criterio == "significancia" for x in v2.vetos)


def test_veredito_lista_todos_os_motivos_nao_so_o_primeiro():
    """Quem lê o relatório precisa ver tudo que está errado."""
    v = portao.avalia(_ev(n_sessoes=1, n_trades=5, expectancia_r=-1.0,
                          mc=None, resultado_vs_baseline=None))
    criterios = {x.criterio for x in v.vetos}
    assert {"amostra_sessoes", "amostra_trades", "expectativa",
            "montecarlo", "incremental"} <= criterios
    assert "REPROVADO" in v.resumo()
