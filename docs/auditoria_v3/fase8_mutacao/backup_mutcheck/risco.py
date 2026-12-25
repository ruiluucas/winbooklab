from __future__ import annotations

from dataclasses import dataclass, field

FONTE_CORRETORA = "corretora"
FONTE_INDISPONIVEL = "indisponivel"

@dataclass(frozen=True)
class LimitesRisco:

    perda_dia_pts: float | None = 300.0
    perda_posicao_pts: float | None = 120.0
    exposicao_max_contratos: float | None = 4.0
    perdas_consecutivas_max: int | None = 3
    idade_dado_max_s: float | None = 2.0
    desvio_preco_max_pts: float | None = 50.0

@dataclass
class RetratoRisco:

    resultado_dia_pts: float | None = None
    resultado_posicao_pts: float | None = None
    exposicao_contratos: float | None = None
    perdas_consecutivas: int = 0
    idade_dado_s: float | None = None
    fonte: str = FONTE_INDISPONIVEL
    preco_referencia: float | None = None
    tem_indeterminada: bool = False
    extras: dict = field(default_factory=dict)

@dataclass
class Decisao:

    permitido: bool
    motivo: str = ""
    zerar: bool = False
    regras: list[str] = field(default_factory=list)

def _fmt(v: float | None) -> str:
    return "?" if v is None else f"{v:g}"

def pode_operar(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=False,
            motivo="P&L da corretora indisponivel — sem isso nao se sabe se "
                   "o limite foi estourado, e nao saber nao autoriza operar",
            zerar=False,
            regras=regras,
        )

    if r.tem_indeterminada:
        regras.append("ordem_indeterminada")
        return Decisao(
            permitido=False,
            motivo="ha ordem com resultado INDETERMINADO; reenviar pode "
                   "duplicar a posicao",
            zerar=False, regras=regras)

    if lim.perda_dia_pts is not None and r.resultado_dia_pts is not None:
        if r.resultado_dia_pts <= -abs(lim.perda_dia_pts):
            regras.append("perda_dia")
            return Decisao(
                permitido=False,
                motivo=f"perda do dia {_fmt(r.resultado_dia_pts)} pts "
                       f"atingiu o limite de -{_fmt(abs(lim.perda_dia_pts))}",
                zerar=True, regras=regras)

    if (lim.exposicao_max_contratos is not None
            and r.exposicao_contratos is not None
            and r.exposicao_contratos > lim.exposicao_max_contratos):
        regras.append("exposicao")
        return Decisao(
            permitido=False,
            motivo=f"exposicao {_fmt(r.exposicao_contratos)} contratos acima "
                   f"do limite {_fmt(lim.exposicao_max_contratos)}",
            zerar=True, regras=regras)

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
