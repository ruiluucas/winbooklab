from __future__ import annotations

from dataclasses import dataclass, field

FONTE_CORRETORA = "corretora"
FONTE_INDISPONIVEL = "indisponivel"
from mutmut.mutation.trampoline import wrap_in_trampoline as _mutmut_mutated, MutantDict


from mutmut.mutation.trampoline import get_class_attribute as _mutmut_get_class_attribute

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
mutants_x__fmt__mutmut: MutantDict = {}  # type: ignore # mutmut generated

@_mutmut_mutated(mutants_x__fmt__mutmut)
def _fmt(v: float | None) -> str:
    return "?" if v is None else f"{v:g}"

def x__fmt__mutmut_orig(v: float | None) -> str:
    return "?" if v is None else f"{v:g}"

def x__fmt__mutmut_1(v: float | None) -> str:
    return "?" if (v is None) and False else f"{v:g}"

def x__fmt__mutmut_2(v: float | None) -> str:
    return "?" if (v is None) or True else f"{v:g}"

def x__fmt__mutmut_3(v: float | None) -> str:
    return "XX?XX" if v is None else f"{v:g}"

def x__fmt__mutmut_4(v: float | None) -> str:
    return "?" if v is not None else f"{v:g}"

mutants_x__fmt__mutmut['_mutmut_orig'] = x__fmt__mutmut_orig # type: ignore # mutmut generated
mutants_x__fmt__mutmut['x__fmt__mutmut_1'] = x__fmt__mutmut_1 # type: ignore # mutmut generated
mutants_x__fmt__mutmut['x__fmt__mutmut_2'] = x__fmt__mutmut_2 # type: ignore # mutmut generated
mutants_x__fmt__mutmut['x__fmt__mutmut_3'] = x__fmt__mutmut_3 # type: ignore # mutmut generated
mutants_x__fmt__mutmut['x__fmt__mutmut_4'] = x__fmt__mutmut_4 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut: MutantDict = {}  # type: ignore # mutmut generated

@_mutmut_mutated(mutants_x_pode_operar__mutmut)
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

def x_pode_operar__mutmut_orig(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_1(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = None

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

def x_pode_operar__mutmut_2(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte == FONTE_CORRETORA:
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

def x_pode_operar__mutmut_3(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append(None)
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

def x_pode_operar__mutmut_4(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("XXpnl_indisponivelXX")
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

def x_pode_operar__mutmut_5(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("PNL_INDISPONIVEL")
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

def x_pode_operar__mutmut_6(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is not None:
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

def x_pode_operar__mutmut_7(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append(None)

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

def x_pode_operar__mutmut_8(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("XXpnl_indisponivelXX")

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

def x_pode_operar__mutmut_9(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("PNL_INDISPONIVEL")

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

def x_pode_operar__mutmut_10(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=None,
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

def x_pode_operar__mutmut_11(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=False,
            motivo=None,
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

def x_pode_operar__mutmut_12(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=None,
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

def x_pode_operar__mutmut_13(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras=None,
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

def x_pode_operar__mutmut_14(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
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

def x_pode_operar__mutmut_15(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=False,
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

def x_pode_operar__mutmut_16(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_17(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_18(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=True,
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

def x_pode_operar__mutmut_19(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=False,
            motivo="XXP&L da corretora indisponivel — sem isso nao se sabe se XX"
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

def x_pode_operar__mutmut_20(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=False,
            motivo="p&l da corretora indisponivel — sem isso nao se sabe se "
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

def x_pode_operar__mutmut_21(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=False,
            motivo="P&L DA CORRETORA INDISPONIVEL — SEM ISSO NAO SE SABE SE "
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

def x_pode_operar__mutmut_22(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=False,
            motivo="P&L da corretora indisponivel — sem isso nao se sabe se "
                   "XXo limite foi estourado, e nao saber nao autoriza operarXX",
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

def x_pode_operar__mutmut_23(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
    regras: list[str] = []

    if r.fonte != FONTE_CORRETORA:
        regras.append("pnl_indisponivel")
    elif r.resultado_dia_pts is None:
        regras.append("pnl_indisponivel")

    if regras:
        return Decisao(
            permitido=False,
            motivo="P&L da corretora indisponivel — sem isso nao se sabe se "
                   "O LIMITE FOI ESTOURADO, E NAO SABER NAO AUTORIZA OPERAR",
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

def x_pode_operar__mutmut_24(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=True,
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

def x_pode_operar__mutmut_25(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        regras.append(None)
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

def x_pode_operar__mutmut_26(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        regras.append("XXordem_indeterminadaXX")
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

def x_pode_operar__mutmut_27(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        regras.append("ORDEM_INDETERMINADA")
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

def x_pode_operar__mutmut_28(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            permitido=None,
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

def x_pode_operar__mutmut_29(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            motivo=None,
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

def x_pode_operar__mutmut_30(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=None, regras=regras)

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

def x_pode_operar__mutmut_31(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=False, regras=None)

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

def x_pode_operar__mutmut_32(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_33(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_34(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras=regras)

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

def x_pode_operar__mutmut_35(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=False, )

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

def x_pode_operar__mutmut_36(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            permitido=True,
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

def x_pode_operar__mutmut_37(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            motivo="XXha ordem com resultado INDETERMINADO; reenviar pode XX"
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

def x_pode_operar__mutmut_38(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            motivo="ha ordem com resultado indeterminado; reenviar pode "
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

def x_pode_operar__mutmut_39(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            motivo="HA ORDEM COM RESULTADO INDETERMINADO; REENVIAR PODE "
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

def x_pode_operar__mutmut_40(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                   "XXduplicar a posicaoXX",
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

def x_pode_operar__mutmut_41(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                   "DUPLICAR A POSICAO",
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

def x_pode_operar__mutmut_42(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=True, regras=regras)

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

def x_pode_operar__mutmut_43(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    if lim.perda_dia_pts is not None or r.resultado_dia_pts is not None:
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

def x_pode_operar__mutmut_44(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    if lim.perda_dia_pts is None and r.resultado_dia_pts is not None:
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

def x_pode_operar__mutmut_45(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    if lim.perda_dia_pts is not None and r.resultado_dia_pts is None:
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

def x_pode_operar__mutmut_46(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        if r.resultado_dia_pts < -abs(lim.perda_dia_pts):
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

def x_pode_operar__mutmut_47(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        if r.resultado_dia_pts <= +abs(lim.perda_dia_pts):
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

def x_pode_operar__mutmut_48(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        if r.resultado_dia_pts <= -abs(None):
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

def x_pode_operar__mutmut_49(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras.append(None)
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

def x_pode_operar__mutmut_50(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras.append("XXperda_diaXX")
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

def x_pode_operar__mutmut_51(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras.append("PERDA_DIA")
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

def x_pode_operar__mutmut_52(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                permitido=None,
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

def x_pode_operar__mutmut_53(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                motivo=None,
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

def x_pode_operar__mutmut_54(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=None, regras=regras)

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

def x_pode_operar__mutmut_55(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=True, regras=None)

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

def x_pode_operar__mutmut_56(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_57(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_58(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                regras=regras)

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

def x_pode_operar__mutmut_59(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=True, )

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

def x_pode_operar__mutmut_60(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                permitido=True,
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

def x_pode_operar__mutmut_61(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                motivo=f"perda do dia {_fmt(None)} pts "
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

def x_pode_operar__mutmut_62(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                       f"atingiu o limite de -{_fmt(None)}",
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

def x_pode_operar__mutmut_63(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                       f"atingiu o limite de -{_fmt(abs(None))}",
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

def x_pode_operar__mutmut_64(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=False, regras=regras)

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

def x_pode_operar__mutmut_65(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            and r.exposicao_contratos is not None or r.exposicao_contratos > lim.exposicao_max_contratos):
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

def x_pode_operar__mutmut_66(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    if (lim.exposicao_max_contratos is not None or r.exposicao_contratos is not None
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

def x_pode_operar__mutmut_67(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    if (lim.exposicao_max_contratos is None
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

def x_pode_operar__mutmut_68(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            and r.exposicao_contratos is None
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

def x_pode_operar__mutmut_69(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            and r.exposicao_contratos >= lim.exposicao_max_contratos):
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

def x_pode_operar__mutmut_70(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        regras.append(None)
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

def x_pode_operar__mutmut_71(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        regras.append("XXexposicaoXX")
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

def x_pode_operar__mutmut_72(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        regras.append("EXPOSICAO")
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

def x_pode_operar__mutmut_73(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            permitido=None,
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

def x_pode_operar__mutmut_74(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            motivo=None,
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

def x_pode_operar__mutmut_75(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=None, regras=regras)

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

def x_pode_operar__mutmut_76(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=True, regras=None)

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

def x_pode_operar__mutmut_77(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_78(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_79(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras=regras)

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

def x_pode_operar__mutmut_80(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=True, )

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

def x_pode_operar__mutmut_81(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            permitido=True,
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

def x_pode_operar__mutmut_82(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            motivo=f"exposicao {_fmt(None)} contratos acima "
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

def x_pode_operar__mutmut_83(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                   f"do limite {_fmt(None)}",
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

def x_pode_operar__mutmut_84(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=False, regras=regras)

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

def x_pode_operar__mutmut_85(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    if lim.idade_dado_max_s is None:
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

def x_pode_operar__mutmut_86(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        if r.idade_dado_s is not None:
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

def x_pode_operar__mutmut_87(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras.append(None)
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

def x_pode_operar__mutmut_88(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras.append("XXdado_ausenteXX")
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

def x_pode_operar__mutmut_89(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras.append("DADO_AUSENTE")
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

def x_pode_operar__mutmut_90(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                permitido=None,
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

def x_pode_operar__mutmut_91(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                motivo=None,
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

def x_pode_operar__mutmut_92(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=None, regras=regras)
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

def x_pode_operar__mutmut_93(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=False, regras=None)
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

def x_pode_operar__mutmut_94(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_95(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_96(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                regras=regras)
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

def x_pode_operar__mutmut_97(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=False, )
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

def x_pode_operar__mutmut_98(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                permitido=True,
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

def x_pode_operar__mutmut_99(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                motivo="XXsem dado de mercado recente — nao se entra no escuroXX",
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

def x_pode_operar__mutmut_100(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                motivo="SEM DADO DE MERCADO RECENTE — NAO SE ENTRA NO ESCURO",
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

def x_pode_operar__mutmut_101(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=True, regras=regras)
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

def x_pode_operar__mutmut_102(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        if r.idade_dado_s >= lim.idade_dado_max_s:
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

def x_pode_operar__mutmut_103(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras.append(None)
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

def x_pode_operar__mutmut_104(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras.append("XXdado_velhoXX")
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

def x_pode_operar__mutmut_105(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras.append("DADO_VELHO")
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

def x_pode_operar__mutmut_106(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                permitido=None,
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

def x_pode_operar__mutmut_107(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                motivo=None,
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

def x_pode_operar__mutmut_108(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=None, regras=regras)

    if (lim.perdas_consecutivas_max is not None
            and r.perdas_consecutivas >= lim.perdas_consecutivas_max):
        regras.append("perdas_consecutivas")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_109(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=False, regras=None)

    if (lim.perdas_consecutivas_max is not None
            and r.perdas_consecutivas >= lim.perdas_consecutivas_max):
        regras.append("perdas_consecutivas")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_110(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_111(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

def x_pode_operar__mutmut_112(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                regras=regras)

    if (lim.perdas_consecutivas_max is not None
            and r.perdas_consecutivas >= lim.perdas_consecutivas_max):
        regras.append("perdas_consecutivas")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_113(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=False, )

    if (lim.perdas_consecutivas_max is not None
            and r.perdas_consecutivas >= lim.perdas_consecutivas_max):
        regras.append("perdas_consecutivas")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_114(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                permitido=True,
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

def x_pode_operar__mutmut_115(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                motivo=f"dado de mercado com {_fmt(None)}s "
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

def x_pode_operar__mutmut_116(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                       f"(limite {_fmt(None)}s)",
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

def x_pode_operar__mutmut_117(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
                zerar=True, regras=regras)

    if (lim.perdas_consecutivas_max is not None
            and r.perdas_consecutivas >= lim.perdas_consecutivas_max):
        regras.append("perdas_consecutivas")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_118(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    if (lim.perdas_consecutivas_max is not None or r.perdas_consecutivas >= lim.perdas_consecutivas_max):
        regras.append("perdas_consecutivas")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_119(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    if (lim.perdas_consecutivas_max is None
            and r.perdas_consecutivas >= lim.perdas_consecutivas_max):
        regras.append("perdas_consecutivas")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_120(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            and r.perdas_consecutivas > lim.perdas_consecutivas_max):
        regras.append("perdas_consecutivas")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_121(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        regras.append(None)
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_122(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        regras.append("XXperdas_consecutivasXX")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_123(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
        regras.append("PERDAS_CONSECUTIVAS")
        return Decisao(
            permitido=False,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_124(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            permitido=None,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_125(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            motivo=None,
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_126(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=None, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_127(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=False, regras=None)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_128(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_129(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_130(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_131(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=False, )

    return Decisao(permitido=True)

def x_pode_operar__mutmut_132(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            permitido=True,
            motivo=f"{r.perdas_consecutivas} perdas seguidas (limite "
                   f"{lim.perdas_consecutivas_max}) — pausa obrigatoria",
            zerar=False, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_133(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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
            zerar=True, regras=regras)

    return Decisao(permitido=True)

def x_pode_operar__mutmut_134(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    return Decisao(permitido=None)

def x_pode_operar__mutmut_135(r: RetratoRisco, lim: LimitesRisco) -> Decisao:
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

    return Decisao(permitido=False)

mutants_x_pode_operar__mutmut['_mutmut_orig'] = x_pode_operar__mutmut_orig # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_1'] = x_pode_operar__mutmut_1 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_2'] = x_pode_operar__mutmut_2 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_3'] = x_pode_operar__mutmut_3 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_4'] = x_pode_operar__mutmut_4 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_5'] = x_pode_operar__mutmut_5 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_6'] = x_pode_operar__mutmut_6 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_7'] = x_pode_operar__mutmut_7 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_8'] = x_pode_operar__mutmut_8 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_9'] = x_pode_operar__mutmut_9 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_10'] = x_pode_operar__mutmut_10 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_11'] = x_pode_operar__mutmut_11 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_12'] = x_pode_operar__mutmut_12 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_13'] = x_pode_operar__mutmut_13 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_14'] = x_pode_operar__mutmut_14 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_15'] = x_pode_operar__mutmut_15 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_16'] = x_pode_operar__mutmut_16 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_17'] = x_pode_operar__mutmut_17 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_18'] = x_pode_operar__mutmut_18 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_19'] = x_pode_operar__mutmut_19 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_20'] = x_pode_operar__mutmut_20 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_21'] = x_pode_operar__mutmut_21 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_22'] = x_pode_operar__mutmut_22 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_23'] = x_pode_operar__mutmut_23 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_24'] = x_pode_operar__mutmut_24 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_25'] = x_pode_operar__mutmut_25 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_26'] = x_pode_operar__mutmut_26 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_27'] = x_pode_operar__mutmut_27 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_28'] = x_pode_operar__mutmut_28 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_29'] = x_pode_operar__mutmut_29 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_30'] = x_pode_operar__mutmut_30 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_31'] = x_pode_operar__mutmut_31 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_32'] = x_pode_operar__mutmut_32 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_33'] = x_pode_operar__mutmut_33 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_34'] = x_pode_operar__mutmut_34 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_35'] = x_pode_operar__mutmut_35 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_36'] = x_pode_operar__mutmut_36 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_37'] = x_pode_operar__mutmut_37 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_38'] = x_pode_operar__mutmut_38 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_39'] = x_pode_operar__mutmut_39 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_40'] = x_pode_operar__mutmut_40 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_41'] = x_pode_operar__mutmut_41 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_42'] = x_pode_operar__mutmut_42 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_43'] = x_pode_operar__mutmut_43 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_44'] = x_pode_operar__mutmut_44 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_45'] = x_pode_operar__mutmut_45 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_46'] = x_pode_operar__mutmut_46 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_47'] = x_pode_operar__mutmut_47 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_48'] = x_pode_operar__mutmut_48 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_49'] = x_pode_operar__mutmut_49 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_50'] = x_pode_operar__mutmut_50 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_51'] = x_pode_operar__mutmut_51 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_52'] = x_pode_operar__mutmut_52 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_53'] = x_pode_operar__mutmut_53 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_54'] = x_pode_operar__mutmut_54 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_55'] = x_pode_operar__mutmut_55 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_56'] = x_pode_operar__mutmut_56 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_57'] = x_pode_operar__mutmut_57 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_58'] = x_pode_operar__mutmut_58 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_59'] = x_pode_operar__mutmut_59 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_60'] = x_pode_operar__mutmut_60 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_61'] = x_pode_operar__mutmut_61 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_62'] = x_pode_operar__mutmut_62 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_63'] = x_pode_operar__mutmut_63 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_64'] = x_pode_operar__mutmut_64 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_65'] = x_pode_operar__mutmut_65 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_66'] = x_pode_operar__mutmut_66 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_67'] = x_pode_operar__mutmut_67 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_68'] = x_pode_operar__mutmut_68 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_69'] = x_pode_operar__mutmut_69 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_70'] = x_pode_operar__mutmut_70 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_71'] = x_pode_operar__mutmut_71 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_72'] = x_pode_operar__mutmut_72 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_73'] = x_pode_operar__mutmut_73 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_74'] = x_pode_operar__mutmut_74 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_75'] = x_pode_operar__mutmut_75 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_76'] = x_pode_operar__mutmut_76 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_77'] = x_pode_operar__mutmut_77 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_78'] = x_pode_operar__mutmut_78 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_79'] = x_pode_operar__mutmut_79 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_80'] = x_pode_operar__mutmut_80 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_81'] = x_pode_operar__mutmut_81 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_82'] = x_pode_operar__mutmut_82 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_83'] = x_pode_operar__mutmut_83 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_84'] = x_pode_operar__mutmut_84 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_85'] = x_pode_operar__mutmut_85 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_86'] = x_pode_operar__mutmut_86 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_87'] = x_pode_operar__mutmut_87 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_88'] = x_pode_operar__mutmut_88 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_89'] = x_pode_operar__mutmut_89 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_90'] = x_pode_operar__mutmut_90 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_91'] = x_pode_operar__mutmut_91 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_92'] = x_pode_operar__mutmut_92 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_93'] = x_pode_operar__mutmut_93 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_94'] = x_pode_operar__mutmut_94 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_95'] = x_pode_operar__mutmut_95 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_96'] = x_pode_operar__mutmut_96 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_97'] = x_pode_operar__mutmut_97 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_98'] = x_pode_operar__mutmut_98 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_99'] = x_pode_operar__mutmut_99 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_100'] = x_pode_operar__mutmut_100 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_101'] = x_pode_operar__mutmut_101 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_102'] = x_pode_operar__mutmut_102 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_103'] = x_pode_operar__mutmut_103 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_104'] = x_pode_operar__mutmut_104 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_105'] = x_pode_operar__mutmut_105 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_106'] = x_pode_operar__mutmut_106 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_107'] = x_pode_operar__mutmut_107 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_108'] = x_pode_operar__mutmut_108 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_109'] = x_pode_operar__mutmut_109 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_110'] = x_pode_operar__mutmut_110 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_111'] = x_pode_operar__mutmut_111 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_112'] = x_pode_operar__mutmut_112 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_113'] = x_pode_operar__mutmut_113 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_114'] = x_pode_operar__mutmut_114 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_115'] = x_pode_operar__mutmut_115 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_116'] = x_pode_operar__mutmut_116 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_117'] = x_pode_operar__mutmut_117 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_118'] = x_pode_operar__mutmut_118 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_119'] = x_pode_operar__mutmut_119 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_120'] = x_pode_operar__mutmut_120 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_121'] = x_pode_operar__mutmut_121 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_122'] = x_pode_operar__mutmut_122 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_123'] = x_pode_operar__mutmut_123 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_124'] = x_pode_operar__mutmut_124 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_125'] = x_pode_operar__mutmut_125 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_126'] = x_pode_operar__mutmut_126 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_127'] = x_pode_operar__mutmut_127 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_128'] = x_pode_operar__mutmut_128 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_129'] = x_pode_operar__mutmut_129 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_130'] = x_pode_operar__mutmut_130 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_131'] = x_pode_operar__mutmut_131 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_132'] = x_pode_operar__mutmut_132 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_133'] = x_pode_operar__mutmut_133 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_134'] = x_pode_operar__mutmut_134 # type: ignore # mutmut generated
mutants_x_pode_operar__mutmut['x_pode_operar__mutmut_135'] = x_pode_operar__mutmut_135 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut: MutantDict = {}  # type: ignore # mutmut generated

@_mutmut_mutated(mutants_x_deve_fechar_posicao__mutmut)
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

def x_deve_fechar_posicao__mutmut_orig(r: RetratoRisco,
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

def x_deve_fechar_posicao__mutmut_1(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA and r.resultado_posicao_pts is None:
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

def x_deve_fechar_posicao__mutmut_2(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte == FONTE_CORRETORA or r.resultado_posicao_pts is None:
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

def x_deve_fechar_posicao__mutmut_3(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is not None:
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

def x_deve_fechar_posicao__mutmut_4(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=None,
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

def x_deve_fechar_posicao__mutmut_5(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo=None)

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_6(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_7(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       )

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_8(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=False,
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

def x_deve_fechar_posicao__mutmut_9(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="XXsem P&L da posicao — nao fecha as cegasXX")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_10(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem p&l da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_11(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="SEM P&L DA POSICAO — NAO FECHA AS CEGAS")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_12(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = None
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_13(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is not None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_14(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=None)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_15(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=False)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_16(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts < -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_17(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= +abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_18(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(None):
        return Decisao(
            permitido=False, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_19(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=None, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_20(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=None, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_21(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=None,
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_22(r: RetratoRisco,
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
            motivo=None)
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_23(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_24(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_25(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_26(r: RetratoRisco,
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
            )
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_27(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=True, zerar=True, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_28(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=False, regras=["perda_posicao"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_29(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["XXperda_posicaoXX"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_30(r: RetratoRisco,
                        lim: LimitesRisco) -> Decisao:
    if r.fonte != FONTE_CORRETORA or r.resultado_posicao_pts is None:
        return Decisao(permitido=True,
                       motivo="sem P&L da posicao — nao fecha as cegas")

    teto = lim.perda_posicao_pts
    if teto is None:
        return Decisao(permitido=True)
    if r.resultado_posicao_pts <= -abs(teto):
        return Decisao(
            permitido=False, zerar=True, regras=["PERDA_POSICAO"],
            motivo=f"posicao com {_fmt(r.resultado_posicao_pts)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_31(r: RetratoRisco,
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
            motivo=f"posicao com {_fmt(None)} pts "
                   f"(limite -{_fmt(abs(teto))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_32(r: RetratoRisco,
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
                   f"(limite -{_fmt(None)})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_33(r: RetratoRisco,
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
                   f"(limite -{_fmt(abs(None))})")
    return Decisao(permitido=True)

def x_deve_fechar_posicao__mutmut_34(r: RetratoRisco,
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
    return Decisao(permitido=None)

def x_deve_fechar_posicao__mutmut_35(r: RetratoRisco,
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
    return Decisao(permitido=False)

mutants_x_deve_fechar_posicao__mutmut['_mutmut_orig'] = x_deve_fechar_posicao__mutmut_orig # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_1'] = x_deve_fechar_posicao__mutmut_1 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_2'] = x_deve_fechar_posicao__mutmut_2 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_3'] = x_deve_fechar_posicao__mutmut_3 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_4'] = x_deve_fechar_posicao__mutmut_4 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_5'] = x_deve_fechar_posicao__mutmut_5 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_6'] = x_deve_fechar_posicao__mutmut_6 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_7'] = x_deve_fechar_posicao__mutmut_7 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_8'] = x_deve_fechar_posicao__mutmut_8 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_9'] = x_deve_fechar_posicao__mutmut_9 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_10'] = x_deve_fechar_posicao__mutmut_10 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_11'] = x_deve_fechar_posicao__mutmut_11 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_12'] = x_deve_fechar_posicao__mutmut_12 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_13'] = x_deve_fechar_posicao__mutmut_13 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_14'] = x_deve_fechar_posicao__mutmut_14 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_15'] = x_deve_fechar_posicao__mutmut_15 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_16'] = x_deve_fechar_posicao__mutmut_16 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_17'] = x_deve_fechar_posicao__mutmut_17 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_18'] = x_deve_fechar_posicao__mutmut_18 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_19'] = x_deve_fechar_posicao__mutmut_19 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_20'] = x_deve_fechar_posicao__mutmut_20 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_21'] = x_deve_fechar_posicao__mutmut_21 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_22'] = x_deve_fechar_posicao__mutmut_22 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_23'] = x_deve_fechar_posicao__mutmut_23 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_24'] = x_deve_fechar_posicao__mutmut_24 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_25'] = x_deve_fechar_posicao__mutmut_25 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_26'] = x_deve_fechar_posicao__mutmut_26 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_27'] = x_deve_fechar_posicao__mutmut_27 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_28'] = x_deve_fechar_posicao__mutmut_28 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_29'] = x_deve_fechar_posicao__mutmut_29 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_30'] = x_deve_fechar_posicao__mutmut_30 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_31'] = x_deve_fechar_posicao__mutmut_31 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_32'] = x_deve_fechar_posicao__mutmut_32 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_33'] = x_deve_fechar_posicao__mutmut_33 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_34'] = x_deve_fechar_posicao__mutmut_34 # type: ignore # mutmut generated
mutants_x_deve_fechar_posicao__mutmut['x_deve_fechar_posicao__mutmut_35'] = x_deve_fechar_posicao__mutmut_35 # type: ignore # mutmut generated
