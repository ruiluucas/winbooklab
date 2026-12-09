"""Inferência por SESSÃO — a correção do erro estatístico central do projeto.

O ERRO (medido, FASE 0 de 09/12/2026)
    `portao.py:109` fazia:

        t = _t_estatistica(ev.expectancia_r, ev.desvio_r, ev.n_trades)

    A unidade do t era a OPERAÇÃO. Mas trades do mesmo pregão não são
    independentes: compartilham regime, caminho de preço e a restrição de
    uma posição por vez. O desvio-padrão entre 65 trades de uma sessão não é
    o desvio de 65 observações independentes — é o desvio de UMA sessão
    medida 65 vezes.

    Efeito medido: com n=65 numa sessão, o t pode estar inflado ~√65 ≈ 8×.
    Foi assim que um "alpha +0,65" apareceu e sumiu com n grande.

A CORREÇÃO
    A unidade é a SESSÃO:
      1. agrega as operações por pregão → uma observação por sessão;
      2. t = média(sessões) / (desvio(sessões) / √n_sessoes);
      3. o desvio entre sessões captura o regime; o ruído intra-sessão
         (que é correlação) fica embutido na variância entre sessões, que é
         a estimativa correta.

MÉTRICAS
    - `t_por_sessao`: o número que o portão deve usar.
    - `t_por_trade`: mantido SÓ para diagnóstico e comparação. Reportá-lo
      como significância é o erro que este módulo existe para impedir.
    - `bootstrap_por_sessao`: IC por reamostragem das SESSÕES (não das
      operações). É o que respeita a dependência temporal.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Resumo:
    """Resultado da inferência. `n_sessoes` é a amostra REAL."""

    n_sessoes: int
    n_trades: int
    media_por_sessao: float
    desvio_por_sessao: float
    t_por_sessao: float
    #: Só diagnóstico. Usar como significância é o erro que este módulo
    #: corrige — por isso o nome diz de onde ele veio.
    t_por_trade_diagnostico: float
    inflacao: float
    observacoes: list[str] = field(default_factory=list)

    @property
    def significativo(self) -> bool:
        """Tradicional `|t| >= 2` — o portão aplica o limiar deflacionado."""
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
    """`{sessao: [valores]}`. Ordem preservada para reprodutibilidade."""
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
    """O cálculo que o portão deve usar.

    `trades` é a lista crua: cada item tem a sessão e o resultado em R.
    Operações da mesma sessão viram UMA observação.
    """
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

    # Diagnóstico: o cálculo ERRADO, para medir o quanto ele inflaria.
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
    """IC 95% da média por sessão, reamostrando SESSÕES.

    POR QUE SESSÕES E NÃO OPERAÇÕES
        Reamostrar operações quebra a dependência intra-sessão e produz um
        IC estreito demais — foi assim que o "alpha" parecia significativo.
        A sessão é a unidade em que as observações são independentes.

    Semente fixa: o resultado tem de ser reproduzível.
    """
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
    """Quantas sessões para detectar `efeito_r` com `t_alvo`.

    Aritmética de poder: n = (t·σ/δ)². Medido: para +0,10R com σ≈1R são
    ~400 sessões; para +0,25R, ~64. É o número que diz se uma agenda de
    coleta é viável — e é por isso que ele está aqui, não num comentário.
    """
    if efeito_r <= 0:
        return math.inf
    return math.ceil((t_alvo * desvio_sessao_r / efeito_r) ** 2)


__all__ = [
    "Resumo", "agrega_por_sessao", "bootstrap_por_sessao", "por_sessao",
    "sessoes_necessarias",
]
