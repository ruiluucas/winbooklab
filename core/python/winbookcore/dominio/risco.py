"""Limites de risco: puros, independentes da estratégia.

POR QUE AQUI E NÃO NA ESTRATÉGIA (02/12/2026)
    A estratégia PEDE para abrir posição; ela nunca pode impedir que a camada
    de risco feche. Se os limites morassem dentro do A9, um bug no A9
    desativaria a própria proteção que existe para conter bugs no A9.

    Este módulo é puro: não lê relógio, não fala com a corretora, não escreve
    em disco. Recebe um retrato do estado e diz se pode ou não operar — e por
    quê. Testável sem nenhum mock.

ESCOPO (decisão registrada, não default implícito)
    Zerar TODA a conta fecha operação manual e de outros robôs. Zerar todo o
    símbolo faz o mesmo com qualquer outro sistema naquele contrato.

    O padrão aqui é o escopo do winbooklab: `magic` próprio + símbolo. O
    `magic` era fixo e sem função; passa a ser o selo que distingue as
    nossas ordens das alheias. Emergência GLOBAL existe, mas é ação explícita
    do operador — nunca disparada por limite.

MEDIDA DE P&L
    O P&L do modelo (`bruto - CUSTO`) é virtual: ele sabe o que o A9 *acha*
    que ganhou, não o que a conta *tem*. Um kill switch alimentado por ele
    desliga tarde ou nunca.

    Por isso `RetratoRisco` carrega `fonte`, e `pode_operar()` trata
    `indisponivel` como BLOQUEIO. Ficar cego não é licença para operar.
"""
from __future__ import annotations

from dataclasses import dataclass, field

#: Origem do P&L lido. `corretora` = positions_get/deals (fato).
#: `indisponivel` = não deu para perguntar — NÃO é zero.
FONTE_CORRETORA = "corretora"
FONTE_INDISPONIVEL = "indisponivel"


@dataclass(frozen=True)
class LimitesRisco:
    """Tesouras configuráveis. Valores em PONTOS, não em reais.

    POR QUE PONTOS
        O contrato tem valor fixo por ponto (R$ 1,00 no WIN cheio, R$ 0,20 no
        mini). Limitar em pontos desacopla do tamanho do contrato; a conversão
        para R$ acontece onde o valor do ponto é conhecido.

    PADRÃO É CONSERVADOR DE PROPÓSITO
        `None` = desligado. Estes números são um começo para o modo real
        pequeno, não uma recomendação: com CUSTO de 10,06 pts por round-trip,
        uma perda diária de 300 pts equivale a ~30 operações perdedoras
        seguidas — acima disso, o problema já não é o limite.
    """

    #: Perda máxima no dia (realizada + aberta). Estourou -> bloqueia e zera.
    perda_dia_pts: float | None = 300.0
    #: Perda máxima de UMA posição aberta. Estourou -> fecha a posição.
    perda_posicao_pts: float | None = 120.0
    #: Exposição máxima em contratos, somando posições abertas do nosso escopo.
    exposicao_max_contratos: float | None = 4.0
    #: Perdas seguidas até pausa obrigatória (não zera, só bloqueia entrada).
    perdas_consecutivas_max: int | None = 3
    #: Idade máxima (s) do dado de mercado. Acima -> não entra.
    #: O ciclo é 100 ms; 2 s já é 20 ciclos sem tick — perto demais de "morto".
    idade_dado_max_s: float | None = 2.0
    #: Distância máxima do preço de ordem à referência, em pontos.
    #: Protege contra executar com book furado ou preço digitado errado.
    desvio_preco_max_pts: float | None = 50.0


@dataclass
class RetratoRisco:
    """O que a camada de risco enxerga num instante. Sem I/O, sem suposição.

    Todo campo que pode faltar tem o par explícito: `None` = não sei, e
    `None` em campo decisivo BLOQUEIA (ver `pode_operar`).
    """

    #: P&L realizado do dia + P&L aberto, em PONTOS. `None` = não sei.
    resultado_dia_pts: float | None = None
    #: P&L da posição aberta, em pontos. `None` = não sei/ sem posição.
    resultado_posicao_pts: float | None = None
    #: Contratos abertos no nosso escopo.
    exposicao_contratos: float | None = None
    #: Perdas seguidas no dia.
    perdas_consecutivas: int = 0
    #: Idade do último dado de mercado, em segundos. `None` = não sei.
    idade_dado_s: float | None = None
    #: De onde veio o P&L (ver `FONTE_*`).
    fonte: str = FONTE_INDISPONIVEL
    #: Preço de referência para checar desvio.
    preco_referencia: float | None = None
    #: Já há ordem com resultado indeterminado? (proteção contra duplicidade)
    tem_indeterminada: bool = False
    #: Detalhes livres para o motivo do bloqueio.
    extras: dict = field(default_factory=dict)


@dataclass
class Decisao:
    """Resultado da avaliação. `permitido` + o porquê, sempre."""

    permitido: bool
    motivo: str = ""
    #: `True` quando o motivo é perda estourada (zera), não só "não entra".
    zerar: bool = False
    #: Regras que dispararam, na ordem de severidade.
    regras: list[str] = field(default_factory=list)


def _fmt(v: float | None) -> str:
    return "?" if v is None else f"{v:g}"


def pode_operar(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    """Avalia o retrato. Só diz NÃO; nunca envia ordem.

    Ordem de severidade:
      1. resultado do dia estourado  -> zera (o dano já aconteceu)
      2. exposição acima do limite   -> zera (não pode nem continuar assim)
      3. dados ausentes/velhos       -> bloqueia entrada, NÃO zera
      4. perdas consecutivas         -> bloqueia entrada, NÃO zera
      5. ordem indeterminada         -> bloqueia (duplicidade)

    "Não zera" é decisão consciente: zerar por dado velho fecharia posição
    por um problema de instrumentação, realizando perda que não era
    necessária.
    """
    regras: list[str] = []

    # 1. P&L indisponível. Não é zero — é cegueira.
    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=False,
            motivo="P&L da corretora indisponivel — sem isso nao se sabe se "
                   "o limite foi estourado, e nao saber nao autoriza operar",
            zerar=False,            # cego: não zera às cegas
            regras=regras,
        )

    # 2. Ordem com resultado indeterminado: nunca acumular em cima.
    if r.tem_indeterminada:
        regras.append("ordem_indeterminada")
        return Decisao(
            permitido=False,
            motivo="ha ordem com resultado INDETERMINADO; reenviar pode "
                   "duplicar a posicao",
            zerar=False, regras=regras)

    # 3. Perda do dia.
    if lim.perda_dia_pts is not None and r.resultado_dia_pts is not None:
        if r.resultado_dia_pts <= -abs(lim.perda_dia_pts):
            regras.append("perda_dia")
            return Decisao(
                permitido=False,
                motivo=f"perda do dia {_fmt(r.resultado_dia_pts)} pts "
                       f"atingiu o limite de -{_fmt(abs(lim.perda_dia_pts))}",
                zerar=True, regras=regras)

    # 4. Exposição.
    if (lim.exposicao_max_contratos is not None
            and r.exposicao_contratos is not None
            and r.exposicao_contratos > lim.exposicao_max_contratos):
        regras.append("exposicao")
        return Decisao(
            permitido=False,
            motivo=f"exposicao {_fmt(r.exposicao_contratos)} contratos acima "
                   f"do limite {_fmt(lim.exposicao_max_contratos)}",
            zerar=True, regras=regras)

    # 5. Dado velho ou ausente.
    if lim.idade_dado_max_s is not None:
        if r.idade_dado_s is None:
            regras.append("dado_ausente")
            return Decisao(
                permitido=False,
                motivo="sem dado de mercado recente — nao se entra no escuro",
                zerar=False, regras=regras)
        if r.idade_dado_s > lim.idade_dado_max_s:
            regras.append("dado_velho")
            return Decisao(
                permitido=False,
                motivo=f"dado de mercado com {_fmt(r.idade_dado_s)}s "
                       f"(limite {_fmt(lim.idade_dado_max_s)}s)",
                zerar=False, regras=regras)

    # 6. Perdas consecutivas.
    if (lim.perdas_consecutivas_max is not None
            and r.perdas_consecutivas >= lim.perdas_consecutivas_max):
        regras.append("perdas_consecutivas")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)


def deve_fechar_posicao(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    """Só a perda DA POSIÇÃO — não bloqueia entrada, encerra a aberta.

    Separado de `pode_operar` porque são decisões diferentes: uma impede
    abrir, a outra manda fechar o que já existe.
    """
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)
