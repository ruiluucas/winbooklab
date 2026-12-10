from __future__ import annotations

from dataclasses import dataclass

@dataclass(slots=True)
class EstadoNaEntrada:

    n_zonas: int
    zonas_largura: tuple[float, ...]
    zona_atual_pct: float | None
    pernadas: int
    pernada_mediana: float | None
    alvo: float | None
    stop: float | None
    sigma: float | None
    aggressao_compra: int
    aggressao_venda: int
    spread: float | None = None

    def como_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}  # type: ignore[attr-defined]

def tirar_foto(sessao_a9, *, mid: float, spread: float | None = None) -> dict:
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
