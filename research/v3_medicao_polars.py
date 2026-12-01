"""Medição de evento em Polars — o núcleo de `experimento_v3_exaustao`.

O QUE ESTE ARQUIVO PORTA
    `mede_desde` e `mede_alvo_dinamico`: dada uma entrada, percorre o caminho
    de mid até bater no alvo, no stop ou no horizonte. É a função que define o
    resultado de CADA evento da v3 — se ela diverge, todo alpha publicado muda.

TRADUÇÕES QUE IMPORTAM
    s.index.searchsorted(fim, side="right")
        -> coluna ts + search_sorted(fim, side="right") em UTC

    s["mid"].iloc[i0:i_fim].to_numpy()
        -> s["mid"].slice(i0, i_fim - i0).to_numpy()

    O `side="right"` NÃO é detalhe: ele inclui a linha exatamente no instante
    do horizonte. Com "left" um evento que toca o alvo no último segundo vira
    perda. Ver `test_mede_desde_equiv.py`, que testa a borda.

O QUE NÃO É PORTADO AQUI
    Os controles (`controle_horario`, `controle_drift`) dependem de `M.mede`,
    que continua sendo o motor pandas. Portar o controle sem portar o medido
    compararia duas coisas diferentes — é o erro que a v1 cometeu ao comparar
    evento passivo contra controle ativo. Eles ficam para depois do motor.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl


def _ts_utc(ts: pl.Series) -> pl.Series:
    """Mesmo tratamento de fuso do `limpeza_gap_polars._posicao`."""
    return ts.dt.convert_time_zone("UTC") if ts.dtype.time_zone else ts


def _posicao(ts: pl.Series, t: datetime, side: str = "right") -> int:
    """Posição em `ts` para o instante `t` (mesma semântica de searchsorted)."""
    ts_utc = _ts_utc(ts)
    alvo = t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)
    alvo = alvo.astimezone(timezone.utc)
    if not ts.dtype.time_zone:
        alvo = alvo.replace(tzinfo=None)
    return int(ts_utc.search_sorted(alvo, side=side))


def mede_desde(df: pl.DataFrame, ts: pl.Series, i0: int, preco: float,
               lado: int, alvo: float, stop: float,
               horizonte_s: int) -> float | None:
    """Resultado a partir de um preço de entrada explícito.

    Devolve:
        +alvo   se o alvo foi tocado antes do stop
        -stop   se o stop veio primeiro (empate no mesmo segundo => stop)
        mov[-1] se o horizonte acabou sem tocar nenhum dos dois
        0.0     se o horizonte já venceu no instante da entrada
        None    se i0 está fora do dado

    A ordem de verificação é a MESMA do original: primeiro os índices de
    toque, depois a comparação `ia[0] < is_[0]`. Inverter isso (>= em vez de <)
    muda o desempate de todo evento que toca alvo e stop no mesmo instante.
    """
    n = ts.len()
    if i0 >= n:
        return None
    fim = ts[i0] + timedelta(seconds=horizonte_s)
    i_fim = _posicao(ts, fim, side="right")
    if i_fim <= i0:
        return 0.0

    mov = (df["mid"].slice(i0, i_fim - i0).to_numpy() - preco) * lado
    ia = np.flatnonzero(mov >= alvo)
    is_ = np.flatnonzero(mov <= -stop)
    if len(ia) and (not len(is_) or ia[0] < is_[0]):
        return float(alvo)
    if len(is_):
        return float(-stop)
    return float(mov[-1])


def mede_alvo_dinamico(df: pl.DataFrame, ts: pl.Series, i0: int, lado: int,
                       poc: float, vwap: float, stop: float, cap: float,
                       horizonte_s: int) -> tuple[float, str] | None:
    """Stop curto; alvo na estrutura mais próxima NA DIREÇÃO do trade, com cap.

    A ideia: em vez de alvo fixo, sair quando o preço chega na estrutura que
    "deve" ser visitada (rotação à média). Se a estrutura estiver mais longe
    que o cap, usa o cap.

    Devolve (resultado, origem_do_alvo) com origem "estrutura" ou "cap".
    """
    if i0 >= ts.len():
        return None
    p0 = float(df["mid"][i0])
    alvos = [v for v in (poc, vwap) if np.isfinite(v)]
    cand = [(v - p0) * lado for v in alvos]
    cand = [c for c in cand if c > 0]        # só à frente
    alvo = min(min(cand), cap) if cand else cap
    r = mede_desde(df, ts, i0, p0, lado, alvo, stop, horizonte_s)
    if r is None:
        return None
    return r, ("estrutura" if cand and min(cand) <= cap else "cap")
