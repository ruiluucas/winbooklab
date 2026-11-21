"""Agressão no instante da entrada — medo de comprar/vender no lado errado.

POR QUE ISSO FALTA
    `EstrategiaA9.ao_tick` chama `SessaoA9.empurra_tick(ts, lado)` e descarta
    o VOLUME (o A9 mede agressão em CONTAGEM de negócios, ADR-0003). O runner
    mantém `fluxo_no_intervalo`, mas ele é zerado a cada ordem e só serve ao
    simulador. Resultado: do momento da entrada não se sabe se o mercado
    estava comprando ou vendendo — e é exatamente essa a pergunta
    "entrei com o fluxo ou contra ele?".

UNIDADES, SEM MISTURA
    O A9 mede contagem (`AGRESSAO_MIN = 50` conta negócios). Aqui a janela
    grava AS DUAS coisas, separadas por nome:
        neg_*  -> contagem de negócios (+1/-1)
        vol_*  -> contratos negociados
    Uma hipótese nova pode usar volume sem tocar na regra medida.

JANELA DA REGRA x JANELA DA CAPTURA
    `JANELA_AGRESSAO = 30 s` (core/estrategia.py) é a janela que o A9 usa
    para decidir. A captura replica 30 s para ficar comparável e soma mais
    duas: 5 s (o instante) e 1 s (o toque). Três números, uma passada.

DE ONDE VEM O `lado`
    Do `lado_inferido` do MT5 — compara o preço do negócio com o book do
    instante. Um negócio dentro do spread fica `0` e NÃO entra em nenhum dos
    dois lados (o v5 fazia igual). Por isso o campo `indefinido` existe: se
    ele domina a janela, a razão compra/venda mede pouca coisa.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass


@dataclass(slots=True)
class AgressaoEntre:
    """Agressão agregada em [desde, agora]. `n` = 0 significa sem dado."""

    n: int = 0
    neg_compra: int = 0
    neg_venda: int = 0
    neg_indefinido: int = 0
    vol_compra: float = 0.0
    vol_venda: float = 0.0

    def soma(self, lado: int, volume: float) -> None:
        self.n += 1
        if lado > 0:
            self.neg_compra += 1
            self.vol_compra += volume
        elif lado < 0:
            self.neg_venda += 1
            self.vol_venda += volume
        else:
            self.neg_indefinido += 1

    def como_dict(self) -> dict:
        tot = self.neg_compra + self.neg_venda
        return {
            "n": self.n,
            "neg_compra": self.neg_compra, "neg_venda": self.neg_venda,
            "neg_indefinido": self.neg_indefinido,
            "vol_compra": round(self.vol_compra, 1),
            "vol_venda": round(self.vol_venda, 1),
            # Razão de CONTAGEM (unidade do A9) e de VOLUME, separadas.
            # None quando não houve negócio definido — não é 0,5.
            "razao_neg": (self.neg_compra / tot) if tot else None,
            "razao_vol": (self.vol_compra / (self.vol_compra + self.vol_venda))
            if (self.vol_compra + self.vol_venda) else None,
        }


class JanelaDeAgressao:
    """Fita dos últimos N segundos, podada por tempo. Espaço O(ticks na janela).

    Reusa o desenho de `SessaoA9._poda_agressao`, mas independente: a captura
    NÃO deve compartilhar o deque da estratégia — se a estratégia mudar a
    janela, a captura não pode mudar junto sem ninguém notar.
    """

    def __init__(self, janela_s: float = 35.0):
        self.janela_s = janela_s
        self._ticks: deque[tuple[float, int, float]] = deque()
        self._ultimo_ts: float | None = None

    def empurra(self, ts_s: float, lado: int, volume: float = 0.0) -> None:
        # `lado == 0` NÃO é descartado: é um negócio real dentro do spread, e
        # sumindo com ele a fração de indefinidos na janela vira invisível —
        # justo a medida de "essa leitura de agressão vale alguma coisa".
        # A regra do A9 continua descartando (empurra_tick só guarda `if lado`).
        if self._ultimo_ts is not None and ts_s < self._ultimo_ts:
            raise RuntimeError(
                f"fita fora de ordem: {ts_s} depois de {self._ultimo_ts}. "
                "Reordenar a fita esconde a sequência que decide a leitura.")
        self._ultimo_ts = ts_s
        self._ticks.append((float(ts_s), int(lado), float(volume or 0.0)))
        corte = ts_s - self.janela_s
        while self._ticks and self._ticks[0][0] < corte:
            self._ticks.popleft()

    def entre(self, segundos: float, *, agora: float | None = None) -> AgressaoEntre:
        """Agrega os negócios dos últimos `segundos`. `n == 0` = sem dado."""
        ref = self._ultimo_ts if agora is None else float(agora)
        res = AgressaoEntre()
        if ref is None:
            return res
        corte = ref - segundos
        # Varre do FIM: os últimos segundos são o fim da deque.
        for ts, lado, vol in reversed(self._ticks):
            if ts < corte:
                break
            res.soma(lado, vol)
        return res

    def __len__(self) -> int:
        return len(self._ticks)


def agressao_na_entrada(janela: JanelaDeAgressao, *,
                        segundos_instante: float = 1.0,
                        segundos_curto: float = 5.0,
                        segundos_regra: float = 30.0) -> dict:
    """Retrato da agressão no instante da entrada. Três escalas, uma passada.

    `segundos_regra` deve ser `JANELA_AGRESSAO` do core para o número ser o
    mesmo que a regra viu. Se divergir, a captura continua válida — mas não é
    "a agressão do A9"; é por isso que o campo é nomeado `janela_30s` e não
    `agressao_a9`.
    """
    return {
        "toque_1s": janela.entre(segundos_instante).como_dict(),
        "janela_5s": janela.entre(segundos_curto).como_dict(),
        "janela_30s": janela.entre(segundos_regra).como_dict(),
        "n_fita_na_janela": len(janela),
    }


def desequilibrio(a: AgressaoEntre) -> float | None:
    """log2(compra/venda) com suavização — simétrico e sem divisão por zero.

    A razão crua satura em 1,0 quando não há venda nenhuma, o que confunde
    "fluxo total de compra" com "amostra pequena de dois negócios". O log
    com +1 em cada lado deixa 10x e 0,1x simétricos e mantém 0 = neutro.
    """
    comp = a.neg_compra + a.vol_compra
    vend = a.neg_venda + a.vol_venda
    if comp + vend <= 0:
        return None
    if comp <= 0 or vend <= 0:
        return None          # um lado vazio: sem denominador honesto
    return math.log2(comp / vend)


__all__ = ["AgressaoEntre", "JanelaDeAgressao", "agressao_na_entrada",
           "desequilibrio"]
