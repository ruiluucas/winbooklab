"""Portão de aprovação — a parte que recusa.

A SPEC DIZ: "essa capacidade de rejeitar estratégias ruins é tão importante
quanto encontrar uma boa".

Este módulo é construído para dizer NÃO. Um portão que só sabe aprovar não é
portão. Cada critério devolve um `Veto` com o motivo, e o veredito padrão na
dúvida é REPROVAR — nunca "aprovar com ressalvas".

POR QUE A AMOSTRA INSUFICIENTE REPROVA (e não passa com aviso)
    Com 3 sessões de dados não existe base de cauda. Aprovar seria afirmar
    uma probabilidade de ruína que os dados não sustentam. O portão exige
    `MIN_SESSOES` e `MIN_TRADES` e reprova abaixo disso, mesmo que o lucro
    seja grande — porque lucro grande em amostra pequena é justamente o
    ruído que a spec quer impedir.

DEFLAÇÃO POR MÚLTIPLOS TESTES
    Buscar 200 combinações e escolher a melhor infla a estatística. O portão
    exige que o resultado sobreviva a uma correção pelo número de tentativas
    do JOURNAL (não do último plano): a busca é contínua e o denominador é
    tudo que já foi tentado.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

MIN_SESSOES = 20
MIN_TRADES = 100
MIN_R = 0.10          # expectativa líquida mínima em R por operação
MIN_T = 2.0           # estatística t mínima crua (antes da deflação)


@dataclass(frozen=True)
class Veto:
    criterio: str
    motivo: str

    def __str__(self) -> str:
        return f"[{self.criterio}] {self.motivo}"


@dataclass
class Evidencia:
    """Tudo que o portão pode olhar. Campos ausentes = veto."""

    n_sessoes: int
    n_trades: int
    expectancia_r: float
    desvio_r: float
    mc: object | None = None                # ResultadoMonteCarlo
    limites: object | None = None           # LimitesDeRisco
    tentativas_declaradas: int = 1
    resultado_vs_baseline: float | None = None   # delta em R/operação
    regime_estavel: bool | None = None
    #: Média de R POR SESSÃO (uma entrada por pregão). É a unidade correta
    #: do t: trades do mesmo dia não são independentes (FASE 0, 09/12/2026).
    #: `None` = quem chamou não agregou por sessão — cai no cálculo antigo,
    #: que é registrado como observação para não passar despercebido.
    medias_por_sessao: list[float] | None = None


@dataclass
class Veredito:
    aprovado: bool
    vetos: list[Veto] = field(default_factory=list)
    observacoes: list[str] = field(default_factory=list)

    def resumo(self) -> str:
        if self.aprovado:
            return "APROVADO pelo portão (elegível para a próxima etapa)"
        linhas = ["REPROVADO:", *[f"  - {v}" for v in self.vetos]]
        if self.observacoes:
            linhas += ["observações:", *[f"  - {o}" for o in self.observacoes]]
        return "\n".join(linhas)


def _t_estatistica(media: float, desvio: float, n: int) -> float:
    if n < 2 or desvio <= 0:
        return 0.0
    return media / (desvio / math.sqrt(n))


def limiar_deflacionado(t_cru: float, tentativas: int) -> float:
    """Limiar t exigido depois de `tentativas` tentativas de busca.

    Aproximação conservadora ao ajuste de múltiplos testes (família
    Bonferroni-normal): para `k` tentativas, o máximo de `k` normais padrão
    tem média ~sqrt(2·ln k). Exigimos superar esse máximo esperado do ruído.
    """
    if tentativas <= 1:
        return t_cru
    return max(t_cru, math.sqrt(2.0 * math.log(tentativas)))


def avalia(ev: Evidencia, *, exigir_baseline: bool = True) -> Veredito:  # noqa: PLR0912
    """Aplica todos os critérios. Qualquer veto reprova."""
    vetos: list[Veto] = []
    obs: list[str] = []

    # 6 — amostra suficiente para concluir algo estatisticamente.
    if ev.n_sessoes < MIN_SESSOES:
        vetos.append(Veto(
            "amostra_sessoes",
            f"{ev.n_sessoes} sessões; o mínimo é {MIN_SESSOES}. "
            "Walk-forward e teste entre regimes não existem abaixo disso."))
    if ev.n_trades < MIN_TRADES:
        vetos.append(Veto(
            "amostra_trades",
            f"{ev.n_trades} operações; o mínimo é {MIN_TRADES}. Com menos, "
            "a expectativa medida é dominada por ruído de amostra."))

    # 1 — expectativa líquida positiva com incerteza avaliada.
    #
    # UNIDADE DO t (correção de 09/12/2026, FASE 0)
    #   Antes: `_t_estatistica(expectancia, desvio, n_TRADES)`. Trades do
    #   mesmo pregão compartilham regime e caminho de preço; tratá-los como
    #   amostras independentes infla o t em ~√(n_trades/n_sessoes) — com 65
    #   trades numa sessão, até ~8×. Foi assim que um "alpha +0,65" apareceu
    #   e sumiu com n grande.
    #
    #   Agora a unidade é a SESSÃO, quando quem chama agregou. Sem a série,
    #   usa-se o cálculo antigo MAS isso vira observação explícita: um
    #   número inflado não pode passar em silêncio.
    obs_unidade = ""
    if ev.medias_por_sessao:
        n_s = len(ev.medias_por_sessao)
        media_s = sum(ev.medias_por_sessao) / n_s
        if n_s >= 2:
            var_s = sum((m - media_s) ** 2 for m in ev.medias_por_sessao) / (n_s - 1)
            desvio_s = math.sqrt(var_s)
        else:
            desvio_s = 0.0
        t = _t_estatistica(media_s, desvio_s, n_s)
        obs_unidade = f"t por SESSÃO sobre {n_s} pregão(ões)"
    else:
        t = _t_estatistica(ev.expectancia_r, ev.desvio_r, ev.n_trades)
        obs.append(
            "t calculado POR TRADE: sem a série por sessão não há como "
            "corrigir a dependência intra-pregão. O número pode estar "
            "inflado — reportar como significância é o erro a evitar.")
        obs_unidade = "t por trade (unidade frágil)"
    if ev.expectancia_r <= 0:
        vetos.append(Veto(
            "expectativa",
            f"expectativa líquida {ev.expectancia_r:+.4f} R por operação; "
            "não é positiva depois dos custos."))
    elif ev.expectancia_r < MIN_R:
        vetos.append(Veto(
            "expectativa_minima",
            f"{ev.expectancia_r:+.4f} R < {MIN_R} R exigidos."))

    t_necessario = limiar_deflacionado(MIN_T, ev.tentativas_declaradas)
    if t < t_necessario:
        vetos.append(Veto(
            "significancia",
            f"t = {t:.2f} ({obs_unidade}) < {t_necessario:.2f} exigido "
            f"para {ev.tentativas_declaradas} tentativa(s). O resultado "
            "não se distingue do ruído de busca."))
    elif ev.tentativas_declaradas > 1:
        obs.append(f"t = {t:.2f} sobrevive à deflação para "
                   f"{ev.tentativas_declaradas} tentativas "
                   f"(limiar {t_necessario:.2f})")

    # 5 — sobrevivência (Monte Carlo dentro dos limites).
    if ev.mc is None:
        vetos.append(Veto("montecarlo", "sem simulação de sobrevivência. "
                                         "Caixa-preta não passa."))
    elif ev.limites is None:
        vetos.append(Veto("montecarlo", "sem limites de risco declarados."))
    else:
        mc, lim = ev.mc, ev.limites
        if not getattr(mc, "amostra_suficiente", False):
            vetos.append(Veto(
                "montecarlo_amostra",
                f"{getattr(mc, 'n_blocos', 0)} blocos; o mínimo é 30. "
                "CVaR e ruína não são estimáveis com essa base."))
        if mc.prob_ruina > lim.ruina_max:
            vetos.append(Veto(
                "ruina", f"P(ruína) = {mc.prob_ruina:.3%} > "
                         f"{lim.ruina_max:.1%}"))
        if mc.drawdown_max > lim.drawdown_max:
            vetos.append(Veto(
                "drawdown", f"DD máximo {mc.drawdown_max:.1%} > "
                            f"{lim.drawdown_max:.1%}"))
        if mc.folga_margem_minima < lim.folga_margem_min:
            vetos.append(Veto(
                "margem", f"folga mínima {mc.folga_margem_minima:.2f}x < "
                          f"{lim.folga_margem_min:.2f}x exigido"))

    # 2 — consistência entre períodos/regimes.
    if ev.regime_estavel is False:
        vetos.append(Veto(
            "regime", "resultado não se sustenta entre os períodos "
                      "avaliados."))

    # 7 — contribuição incremental sobre a baseline.
    if exigir_baseline:
        if ev.resultado_vs_baseline is None:
            vetos.append(Veto(
                "incremental",
                "sem comparação com a baseline: um componente que não bate "
                "o A9 não provou alpha incremental."))
        elif ev.resultado_vs_baseline <= 0:
            vetos.append(Veto(
                "incremental",
                f"delta {ev.resultado_vs_baseline:+.4f} R/operação sobre a "
                "baseline; não é contribuição."))

    return Veredito(aprovado=not vetos, vetos=vetos, observacoes=obs)


__all__ = ["Evidencia", "Veredito", "Veto", "avalia", "limiar_deflacionado",
           "MIN_SESSOES", "MIN_TRADES"]
