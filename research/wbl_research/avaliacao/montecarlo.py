"""Monte Carlo por blocos, com métricas de sobrevivência.

POR QUE NÃO BOOTSTRAP DE OPERAÇÕES INDIVIDUAIS (spec §3)
    "Isso pode destruir a dependência temporal existente nos resultados."
    E destrói de um jeito que ENGOLE o risco: a perda do A9 não é
    independente — uma sequência ruim (mercado em tendência contra a
    posição) produz perdas consecutivas correlacionadas. Reamostrar
    operações soltas espalha essas perdas e a simulação "esquece" o
    agrupamento. O resultado é uma probabilidade de ruína otimista e
    silenciosa.

    Aqui o blocos são CONTÍGUOS e preservam a ordem interna. O bloco é a
    unidade reamostrada, não a operação.

BLOCOS DE SESSÃO, NÃO SÓ DE OPERAÇÃO
    `blocos_por_sessao` mantém as operações de cada dia juntas e reamostra
    dias. É o cenário "outros três dias parecidos com estes". O modo
    `blocos_por_operacao` é o intra-sessão, mais fino.

LIMITE HONESTO
    Com poucas sessões, o bootstrap de sessão tem poucos blocos distintos e
    as estimativas de cauda (CVaR 99%) são instáveis. O relatório expõe
    `n_blocos` e o portão REJEITA por amostra insuficiente em vez de
    reportar um número preciso que não é.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

VOLUME_PONTO = 0.20        # R$ por ponto do WIN, por contrato


@dataclass(frozen=True)
class TradeDeSimulacao:
    """Uma operação concluída, em pontos líquidos e em R."""
    sessao_id: str
    ordem_na_sessao: int
    pontos_liquidos: float
    risco_pts: float        # distância do stop teórico no momento da entrada
    # Preenchidos pelo runner quando disponíveis: o relatório de hipótese
    # precisa do "porquê" de cada saída, não só do resultado.
    entrada: float = 0.0
    saida: float = 0.0
    direcao: int = 0
    motivo: str = ""
    # Instantes da entrada e da saida. Sem eles nao da para saber QUANTO tempo
    # a posicao durou — e a duracao e o dado que separou os dias ruins dos bons
    # (medido: 55-57% dos trades duram <1 min nos dias negativos e 25% no dia
    # positivo). Vem do `ts` do evento no replay, no fuso do dado (-03).
    # Default None para nao invalidar trade gravado antes deste campo.
    ts_entrada: str | None = None
    ts_saida: str | None = None

    @property
    def em_r(self) -> float:
        if self.risco_pts <= 0:
            return 0.0
        return self.pontos_liquidos / self.risco_pts


@dataclass
class LimitesDeRisco:
    """Limites OBRIGATÓRIOS de sobrevivência (spec §3).

    Configuráveis por experimento, mas não podem faltar — `PlanoDeExperimento`
    recusa plano sem eles.
    """

    capital_inicial: float
    ruina_max: float = 0.01            # P(ruína) aceitável
    drawdown_max: float = 0.20         # DD máximo tolerável (fração do capital)
    folga_margem_min: float = 2.0      # patrimônio / margem requerida
    margem_por_contrato: float = 12_000.0   # R$ (ordem de grandeza WIN)
    contratos_por_operacao: int = 1

    def __post_init__(self):
        if self.capital_inicial <= 0:
            raise ValueError("capital_inicial <= 0")
        if not 0 < self.ruina_max <= 1:
            raise ValueError("ruina_max fora de (0,1]")
        if not 0 < self.drawdown_max <= 1:
            raise ValueError("drawdown_max fora de (0,1]")
        if self.folga_margem_min < 1:
            raise ValueError(
                "folga_margem_min < 1 significa margem acima do patrimônio: "
                "chamada de margem imediata")

    @property
    def margem_requerida(self) -> float:
        return self.margem_por_contrato * self.contratos_por_operacao


def _blocos(values: list, tamanho: int) -> list[list]:
    return [values[i:i + tamanho] for i in range(0, len(values), tamanho)
            if len(values[i:i + tamanho]) == tamanho]


def reamostra_por_blocos(trades: list[TradeDeSimulacao], n_simulacoes: int,
                         rng, tamanho_bloco: int = 5,
                         modo: str = "operacao") -> list[list[TradeDeSimulacao]]:
    """Gera sequências reamostradas preservando agrupamentos de perdas.

    `modo="operacao"`: blocos contíguos de N operações, em qualquer sessão.
    `modo="sessao"`  : blocos = sessões inteiras (preserva a curva do dia).

    Em ambos, a ordem DENTRO do bloco é preservada. É isso que mantém as
    sequências de perda que o bootstrap ingênuo destrói.
    """
    if not trades:
        return []
    if modo == "sessao":
        por_sessao: dict[str, list[TradeDeSimulacao]] = {}
        for t in trades:
            por_sessao.setdefault(t.sessao_id, []).append(t)
        blocos = [por_sessao[s] for s in sorted(por_sessao)]
    elif modo == "operacao":
        blocos = _blocos(trades, max(1, tamanho_bloco))
    else:
        raise ValueError(f"modo desconhecido: {modo} — nunca bootstrap isolado")

    if not blocos:
        return []
    saida = []
    for _ in range(n_simulacoes):
        seq: list[TradeDeSimulacao] = []
        while len(seq) < len(trades):
            seq.extend(blocos[rng.randrange(len(blocos))])
        saida.append(seq[:len(trades)])
    return saida


@dataclass
class ResultadoMonteCarlo:
    n_simulacoes: int
    n_blocos: int
    prob_ruina: float
    prob_chamada_margem: float
    drawdown_medio: float
    drawdown_max: float
    cvar_95_pts: float
    cvar_99_pts: float
    patrimonio_final_medio: float
    patrimonio_final_p5: float
    tempo_recuperacao_max_dias: float
    folga_margem_minima: float
    amostra_suficiente: bool
    avisos: list[str] = field(default_factory=list)


def simula(trades: list[TradeDeSimulacao], limites: LimitesDeRisco, rng,
           n_simulacoes: int = 2_000, tamanho_bloco: int = 5,
           modo: str = "operacao") -> ResultadoMonteCarlo:
    """Roda o Monte Carlo e devolve as métricas de sobrevivência.

    A métrica de folga de margem é medida por simulação como o MÍNIMO ao
    longo do caminho: uma estratégia que só fica confortável no fim do dia
    já teria sido liquidada de manhã.
    """
    sequencias = reamostra_por_blocos(trades, n_simulacoes, rng, tamanho_bloco, modo)
    if not sequencias:
        return _vazio(n_simulacoes, avisos=["sem operações para simular"])

    n_blocos = _conta_blocos(trades, tamanho_bloco, modo)
    avisos = []
    if n_blocos < 30:
        avisos.append(
            f"apenas {n_blocos} blocos distintos: estimativa de cauda "
            "(CVaR) instável. Amostra insuficiente para conclusão.")

    ruinas = margens = 0
    dds, finais, cvars95, cvars99, tempos, folgas = [], [], [], [], [], []
    margem = limites.margem_requerida
    capital = limites.capital_inicial

    for seq in sequencias:
        patr = capital
        pico = capital
        max_dd = 0.0
        min_folga = math.inf
        pior_patr = math.inf
        dia_do_fundo = 0
        dia_do_ultimo_pico = 0

        for i, t in enumerate(seq):
            patr += t.pontos_liquidos * VOLUME_PONTO * limites.contratos_por_operacao
            if patr > pico:
                pico = patr
                dia_do_ultimo_pico = i
            dd = (pico - patr) / pico if pico > 0 else 1.0
            max_dd = max(max_dd, dd)
            if patr < pior_patr:
                pior_patr = patr
                dia_do_fundo = i
            folga = patr / margem if margem > 0 else 0.0
            min_folga = min(min_folga, folga)

            if patr <= capital * 0.5:          # ruína operacional
                ruinas += 1
                break
            if folga < 1.0:                    # patrimônio < margem
                margens += 1
                break

        dds.append(max_dd)
        finais.append(patr)
        folgas.append(min_folga if min_folga is not math.inf else 0.0)
        tail = sorted(x.pontos_liquidos for x in seq)
        cvars95.append(_cvar(tail, 0.05))
        cvars99.append(_cvar(tail, 0.01))
        tempos.append(max(0, dia_do_fundo - dia_do_ultimo_pico))

    return ResultadoMonteCarlo(
        n_simulacoes=len(sequencias),
        n_blocos=n_blocos,
        prob_ruina=ruinas / len(sequencias),
        prob_chamada_margem=margens / len(sequencias),
        drawdown_medio=sum(dds) / len(dds),
        drawdown_max=max(dds),
        cvar_95_pts=_media(cvars95),
        cvar_99_pts=_media(cvars99),
        patrimonio_final_medio=_media(finais),
        patrimonio_final_p5=sorted(finais)[max(0, int(len(finais) * 0.05) - 1)],
        tempo_recuperacao_max_dias=max(tempos),
        folga_margem_minima=min(folgas),
        amostra_suficiente=n_blocos >= 30,
        avisos=avisos,
    )


def _cvar(valores_ord: list[float], alpha: float) -> float:
    """Média da cauda pior: média dos piores `alpha` da distribuição."""
    if not valores_ord:
        return 0.0
    n = max(1, int(len(valores_ord) * alpha))
    return sum(valores_ord[:n]) / n


def _media(xs) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _conta_blocos(trades, tamanho_bloco, modo) -> int:
    if modo == "sessao":
        return len({t.sessao_id for t in trades})
    return len(_blocos(trades, max(1, tamanho_bloco)))


def _vazio(n, avisos) -> ResultadoMonteCarlo:
    return ResultadoMonteCarlo(n, 0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0,
                               0.0, 0.0, False, avisos)


__all__ = ["TradeDeSimulacao", "LimitesDeRisco", "ResultadoMonteCarlo",
           "simula", "reamostra_por_blocos", "VOLUME_PONTO"]
