"""Retrato do estado do A9 no instante da entrada.

POR QUE GUARDAR
    Saber que o trade deu +40 pts não diz se ele entrou numa zona fraca, com
    alvo grande, ou no fim de uma sequência de pernadas longas. Sem esse
    retrato, filtrar entrada por condição de A9 vira chute — não dá para
    separar "o A9 errou a direção" de "o A9 acertou a direção e o alvo era
    desproporcional".

O QUE JÁ EXISTE E NÃO É GRAVADO
    `SessaoA9.estado()` (core/aplicacao/sessao.py) tem quase tudo. Mas ele
    inclui `trades[-30:]` e `stats` — o histórico da SESSÃO, não o estado do
    instante. Copiar o dict inteiro por trade multiplicaria a base pelo
    tamanho da sessão. Aqui só os campos que descrevem o A9 NAQUELE momento.

CUIDADO COM A ORDEM
    Chamar `tirar_foto` DEPOIS de `estrategia.ao_livro(ev)` devolve o estado
    que decidiu a entrada (o mercado já está na janela). Chamar ANTES devolve
    o estado do snapshot anterior. O runner chama depois, de propósito.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class EstadoNaEntrada:
    """Resumo do A9 no snap que decidiu. Sempre números, nunca objetos."""

    n_zonas: int
    zonas_largura: tuple[float, ...]
    zona_atual_pct: float | None     # onde o preço está na faixa [min, max] das zonas
    pernadas: int
    pernada_mediana: float | None
    alvo: float | None
    stop: float | None
    sigma: float | None
    aggressao_compra: int            # contagem, unidade do A9
    aggressao_venda: int
    spread: float | None = None

    def como_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}  # type: ignore[attr-defined]


def tirar_foto(sessao_a9, *, mid: float, spread: float | None = None) -> dict:
    """Extrai o estado SEM chamar `estado()` (que carrega o histórico).

    `zonas` em `SessaoA9` é lista de tuplas `(lo, hi)` em preço. Guardar as
    4 larguras + a posição relativa do mid dá para separar "zona onde entrou"
    de "zona que o mercado estava atravessando sem respeitar" — sem gravar
    coordenadas absolutas que não se comparam entre dias.
    """
    zon = list(getattr(sessao_a9, "zonas", []) or [])
    larguras = [round(float(hi) - float(lo), 1) for lo, hi in zon]
    atual = None
    if zon:
        lo_min = min(float(lo) for lo, _ in zon)
        hi_max = max(float(hi) for _, hi in zon)
        if hi_max > lo_min:
            atual = round((float(mid) - lo_min) / (hi_max - lo_min), 3)

    perm = list(getattr(sessao_a9, "pernadas", []) or [])
    median = None
    if perm:
        vals = sorted(float(p) for p in perm)
        median = vals[len(vals) // 2]

    try:
        comp, vend = sessao_a9.agressao()
    except Exception:
        comp = vend = 0

    def _r(x):
        return None if x is None else round(float(x), 1)

    return EstadoNaEntrada(
        n_zonas=len(zon),
        zonas_largura=tuple(larguras),
        zona_atual_pct=atual,
        pernadas=len(perm),
        pernada_mediana=_r(median),
        alvo=_r(getattr(sessao_a9, "alvo", None)),
        stop=_r(getattr(sessao_a9, "stop", None)),
        sigma=_r(getattr(sessao_a9, "sigma", None)),
        aggressao_compra=int(comp), aggressao_venda=int(vend),
        spread=None if spread is None else round(float(spread), 1),
    ).como_dict()


__all__ = ["EstadoNaEntrada", "tirar_foto"]
