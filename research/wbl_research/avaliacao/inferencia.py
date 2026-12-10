from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

@dataclass(frozen=True)
class Resumo:

    n_sessoes: int
    n_trades: int
    media_por_sessao: float
    desvio_por_sessao: float
    t_por_sessao: float
    t_por_trade_diagnostico: float
    inflacao: float
    observacoes: list[str] = field(default_factory=list)

    @property
    def significativo(self) -> bool:
        return abs(self.t_por_sessao) >= 2.0

def _t(media: float, desvio: float, n: int) -> float:
    if n < 2 or desvio <= 0:
        return 0.0
    return media / (desvio / math.sqrt(n))

def agrega_por_sessao(
    trades: list[dict],
    *,
    sessao_de: str = "sessao_id",
    valor_de: str = "r",
) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for t in trades:
        sid = str(t.get(sessao_de, "?"))
        v = t.get(valor_de)
        if v is None:
            continue
        out.setdefault(sid, []).append(float(v))
    return out

def por_sessao(trades: list[dict], *, sessao_de: str = "sessao_id",
               valor_de: str = "r") -> Resumo:
    grupos = agrega_por_sessao(trades, sessao_de=sessao_de, valor_de=valor_de)
    medias = [sum(v) / len(v) for v in grupos.values() if v]
    n_s = len(medias)
    n_tr = sum(len(v) for v in grupos.values())

    med = sum(medias) / n_s if n_s else 0.0
    if n_s >= 2:
        var = sum((m - med) ** 2 for m in medias) / (n_s - 1)
        desv = math.sqrt(var)
    else:
        desv = 0.0

    t_sessao = _t(med, desv, n_s)

    todos = [x for v in grupos.values() for x in v]
    med_tr = sum(todos) / len(todos) if todos else 0.0
    if len(todos) >= 2:
        var_tr = sum((x - med_tr) ** 2 for x in todos) / (len(todos) - 1)
        desv_tr = math.sqrt(var_tr)
    else:
        desv_tr = 0.0
    t_trade = _t(med_tr, desv_tr, len(todos))

    obs: list[str] = []
    if n_s < 2:
        obs.append(
            f"{n_s} sessão(ões): não há variância entre sessões. "
            "t por sessão é indefinido, não 'zero'.")
    if t_sessao == 0.0 and t_trade != 0.0:
        obs.append(
            "t por sessão = 0 enquanto o por trade ≠ 0: uma única sessão "
            "não produz inferência, por melhor que o número pareça.")
    inflacao = (abs(t_trade) / abs(t_sessao)) if t_sessao else float("inf")
    if n_s > 0 and inflacao > 2:
        obs.append(
            f"o t por trade infla {inflacao:.1f}× — use o por sessão.")

    return Resumo(
        n_sessoes=n_s, n_trades=n_tr, media_por_sessao=med,
        desvio_por_sessao=desv, t_por_sessao=t_sessao,
        t_por_trade_diagnostico=t_trade, inflacao=inflacao,
        observacoes=obs,
    )

def bootstrap_por_sessao(
    trades: list[dict],
    *,
    n: int = 2000,
    semente: int = 7,
    sessao_de: str = "sessao_id",
    valor_de: str = "r",
) -> tuple[float, float]:
    grupos = agrega_por_sessao(trades, sessao_de=sessao_de, valor_de=valor_de)
    medias = [sum(v) / len(v) for v in grupos.values() if v]
    if len(medias) < 2:
        return (float("nan"), float("nan"))

    rng = random.Random(semente)
    k = len(medias)
    amostras = []
    for _ in range(n):
        escolha = [medias[rng.randrange(k)] for _ in range(k)]
        amostras.append(sum(escolha) / k)
    amostras.sort()
    lo = amostras[int(0.025 * n)]
    hi = amostras[int(0.975 * n)]
    return (lo, hi)

def sessoes_necessarias(efeito_r: float, desvio_sessao_r: float = 1.0,
                        t_alvo: float = 2.0) -> int | float:
    if efeito_r <= 0:
        return math.inf
    return math.ceil((t_alvo * desvio_sessao_r / efeito_r) ** 2)

__all__ = [
    "Resumo", "agrega_por_sessao", "bootstrap_por_sessao", "por_sessao",
    "sessoes_necessarias",
]
