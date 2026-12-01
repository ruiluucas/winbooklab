"""`limpeza_gap` em Polars — o port que serve de gabarito para os outros.

O QUE ESTE ARQUIVO PROVA
    As funções puras de detecção e janelamento (gap, quarentena, sobreposição
    de janela) não precisam de índice de DataFrame. Em pandas elas dependem de
    `s.index.searchsorted`; em Polars a chave temporal é uma COLUNA, e a busca
    é `search_sorted`, que opera sobre ela.

    É a mesma matemática com o mesmo resultado. O teste de equivalência
    (`testes/test_limpeza_gap_equiv.py`) compara com o original em pandas
    sobre o fixture determinístico.

TRADUÇÕES QUE VALEM REGISTRAR
    pd.Series.diff().dt.total_seconds()  ->  col("ts").diff().dt.total_seconds()
    s.index.searchsorted(t)              ->  df["ts"].search_sorted(t)
    ts.iloc[i-1]                         ->  df["ts"][i-1]
    df iterado por linha                 ->  mantém-se coluna; nada de row[i]

    O ponto perigoso é `searchsorted`: pandas devolve o índice da LINHA,
    Polars devolve a POSIÇÃO na coluna. Como aqui a coluna é ordenada e sem
    buraco, os dois números coincidem — mas isso é uma propriedade do dado,
    não da API. A função `_posicao` abaixo documenta a premissa.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl

GAP_ALERTA_S = 3.0
QUARENTENA_S = 10.0


# ═══════════════════════════════════════════════ detecção de gap
def detecta_gaps(ts: pl.Series) -> list[dict]:
    """Lacunas temporais. `ts` é a coluna de timestamps, ordenada.

    Um `gap` é ausência de dado, não movimento de preço: os dois produzem
    salto no mid e só o relógio distingue.

    Devolve os mesmos dicts do original em pandas, com as mesmas chaves.
    """
    if ts.len() == 0:
        return []
    dt = ts.diff().dt.total_seconds().to_numpy()
    valores = ts.to_list()
    gaps = []
    for i in np.flatnonzero(dt > GAP_ALERTA_S):
        ini = valores[i - 1] if i > 0 else valores[i]
        fim = valores[i]
        dur = float((fim - ini).total_seconds())
        gaps.append({
            "ini": ini, "fim": fim, "dur": dur,
            # quarentena: nada é confiável até 10 s depois da retomada
            "fim_quarentena": fim + timedelta(seconds=QUARENTENA_S),
        })
    return gaps


def cruza_gap(gaps: list[dict], t0: datetime, horizonte_s: float) -> dict | None:
    """A janela [t0, t0+h] toca alguma lacuna? Devolve o gap ou None."""
    t1 = t0 + timedelta(seconds=horizonte_s)
    for g in gaps:
        if t0 <= g["fim_quarentena"] and t1 >= g["ini"]:
            return g
    return None


def _posicao(ts: pl.Series, t: datetime) -> int:
    """Posição da primeira linha com ts >= t.

    PREMISSA: `ts` está ordenada e sem duplicata. `search_sorted` do Polars
    devolve a POSIÇÃO, enquanto `searchsorted` do pandas devolvia o LABEL do
    índice — com índice padrão (0..n-1) os dois coincidem. Se um dia o dado
    vier desordenado, é aqui que o erro aparece primeiro.

    ARMADILHA DE TIMEZONE (medida em 01/12/2026)
        A coluna `ts` pode vir como `datetime[μs, America/Sao_Paulo]` (do
        pandas) ou `datetime[μs, Etc/GMT+3]` (do Windows/MT5, que não conhece
        o fuso brasileiro — e em `Etc/GMT+3` o sinal é invertido em relação ao
        nome: é UTC-3).

        Comparar direto dá:

            InvalidOperationError: could not determine supertype of:
              [datetime[μs, Etc/GMT+3], datetime[μs, UTC]]

        A solução não é adivinhar a representação: é converter AMBOS para UTC,
        que é o único eixo em que dois instantes sempre são comparáveis. O
        custo é uma alocação por chamada; a alternativa é um erro silencioso
        de 3 horas, que aqui significa procurar a linha num pregão diferente.
    """
    ts_utc = ts.dt.convert_time_zone("UTC") if ts.dtype.time_zone else ts
    alvo = t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)
    alvo = alvo.astimezone(timezone.utc)
    if not ts.dtype.time_zone:
        alvo = alvo.replace(tzinfo=None)
    return int(ts_utc.search_sorted(alvo, side="left"))


def mede_ativos(s, i0: int, lado: int):
    """Delegado ao motor; a assinatura é a mesma do original."""
    # import tardio: o motor ainda é pandas nesta etapa da migração
    from limpeza_gap import mede_ativos as _pandas_mede
    return _pandas_mede(s, i0, lado)


def controle_horario(df: pl.DataFrame, ts: pl.Series, ts0: datetime,
                     lado: int, rng, gaps: list[dict],
                     n_controle: int, horizonte_s: float) -> float:
    """Controle pareado por horário, em Polars.

    A lógica é idêntica à do original: sorteia um instante ±120 s, descarta se
    a janela cruza gap, mede no primeiro ponto disponível, e devolve a média.
    """
    vals = []
    for _ in range(n_controle):
        t = ts0 + timedelta(seconds=int(rng.integers(-120, 121)))
        if cruza_gap(gaps, t, horizonte_s):
            continue
        i = _posicao(ts, t)
        if i >= ts.len():
            continue
        v = mede_ativos(df, i, lado)
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else float("nan")


def controle_drift(df: pl.DataFrame, ts: pl.Series, lado: int, rng,
                   gaps: list[dict], n: int, horizonte_s: float) -> float:
    """Controle de drift: instantes aleatórios do dia, mesma barreira."""
    vals = []
    tentativas = 0
    total = ts.len()
    while len(vals) < n and tentativas < n * 20:
        tentativas += 1
        i = int(rng.integers(0, total))
        t = ts[i]
        if cruza_gap(gaps, t, horizonte_s):
            continue
        v = mede_ativos(df, i, lado)
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else float("nan")
