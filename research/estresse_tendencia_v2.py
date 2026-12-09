"""Estresse direcional da Exaustão v2 — 08/12 com drift injetado (08/12/2026).

A PERGUNTA

    Toda a evidência da V2-Rev vem de UM dia lateral (+50 pts de variação,
    1.720 de amplitude). O experimento `saidas_variaveis_v2` mostrou o fixo
    150/75/900 em +28,37/op — mas este é exatamente o regime mais favorável
    para reversão: o preço voltou ao ponto de partida, então qualquer aposta
    contra o extremo acabou "certa".

    Este script testa o inverso: o MESMO microestrutura real de 08/12, com um
    drift linear adicionado ao longo do pregão. Se a estratégia morre num dia
    de tendência, ela não serve — porque a maioria dos dias tem tendência.

O QUE É SEMI-SINTÉTICO E O QUE É REAL

    REAL:  ticks (last, volume), book completo (bid0..2, ask0..2 e as filas),
           a sequência de eventos que o gatilho vê.
    SINTÉTICO: um deslocamento linear somado ao preço.

    O deslocamento é aplicado ao `last`, ao `mid` e a TODOS os níveis do book
    (bid0..2, ask0..2) — inclusive nos dados que alimentam as âncoras e a VWAP.
    Se só o `mid` fosse deslocado, o gatilho veria um book incoerente e o
    teste mediria um artefato.

    Sintético por quê: não temos um dia direcional coletado. Usar 08/12 como
    proxy de tendência é a única opção honesta disponível, MAS o resultado
    NÃO é um dia real — é "08/12 + drift", e é isso que se reporta.

O DRIFT

    Linear e contínuo de 0 no início (09:30) até `d` no fim (16:00). Cenários:
        d = 0      (controle: reproduz o resultado do dia)
        d = +1.000 (tendência de alta)
        d = -1.000 (tendência de queda)

    Somar linear é o teste mais generoso para a estratégia: um drift suave
    dá chance de a reversão "encaixar" várias vezes. Um salto (gap) seria
    ainda mais letal e não é testado aqui.

FILTRO DE REGIME

    Duas leituras, testadas separadamente sobre o cenário direcional:
        F1  |mid - vwap| > 250 pts  -> bloqueia entrada CONTRA a VWAP
        F2  inclinação da VWAP nos últimos 30 min > limiar -> bloqueia contra

    O critério de aceitação é DUPLO e este é o ponto do experimento:
    reduzir o drawdown no dia direcional SEM destruir o resultado de 08/12.

USO
    DSN='...' python research/estresse_tendencia_v2.py [--data 2026-12-08]
"""
from __future__ import annotations

import argparse
import datetime
import os
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402
import saidas_variaveis_v2 as SV  # noqa: E402
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

DIA_PADRAO = "2026-12-08"
CUSTO = float(CUSTO_SEM_SPREAD)

CENARIOS = [(0.0, "controle"), (1000.0, "alta"), (-1000.0, "queda")]

#: filtros de regime — (nome, função que devolve True quando BLOQUEIA)
LIMIAR_VWAP_PTS = 250.0
LIMIAR_INCLINACAO_PTS = 60.0     # pts de deslocamento da VWAP em 30 min
JANELA_INCLINACAO_S = 1800


# ══════════════════════════════════════════════ série sintética
def aplica_drift(ticks: pd.DataFrame, book_pivot: pd.DataFrame,
                 d: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Soma deslocamento linear de 0 (início) a `d` (fim) em preços e book.

    CAUSALIDADE
        O deslocamento em `t` depende só de `t` (posição no pregão), nunca do
        futuro. É uma rampa determinística: `d * (t - t0) / (t1 - t0)`.
        Somar a mesma rampa em `last` e no book mantém o spread e a coerência
        entre o preço negociado e o que está na tela.

    POR QUE DESLOCAR O BOOK INTEIRO
        O gatilho compara `qask0`/`qbid0` (filas) e a VWAP vem de `last`.
        Deslocar só o `mid` deixaria `ask0` abaixo de `mid` — o `pivot_book`
        já filtra `ask0 > bid0`, e o resultado seria um book inconsistente,
        medindo um artefato em vez da estratégia.
    """
    t0 = ticks["ts"].min()
    t1 = ticks["ts"].max()
    span = (t1 - t0).total_seconds()

    def rampa(ts_series: pd.Series) -> np.ndarray:
        frac = (ts_series - t0).dt.total_seconds() / span
        return d * frac.to_numpy()

    tk = ticks.copy()
    tk["last"] = tk["last"].astype(float) + rampa(tk["ts"])

    bk = book_pivot.copy()
    # book_pivot tem índice = ts; reconstruo a rampa sobre o índice
    idx = pd.Series(bk.index, index=bk.index)
    frac = (idx - t0).dt.total_seconds() / span
    off = (d * frac).to_numpy()
    for col in ("bid0", "bid1", "bid2", "ask0", "ask1", "ask2"):
        if col in bk.columns:
            bk[col] = bk[col].astype(float) + off
    return tk, bk


# ══════════════════════════════════════════════ filtros de regime
def bloqueia_vwap(s: pd.DataFrame, i: int, direcao: int) -> bool:
    """F1: bloqueia entrada CONTRA uma VWAP muito distante.

    Se o preço está 250+ pts ACIMA da VWAP, a tendência do dia é de alta;
    entrar short (direcao −1) é rema contra a maré dominante.

    Por que 250: é ~1/7 da amplitude de 08/12 e ~2,5× o stop de 100. Abaixo
    disso o filtro bloquearia trade legítimo de reversão de curto prazo.
    """
    v = s["vwap"].to_numpy()
    mid = s["mid"].to_numpy()
    if not np.isfinite(v[i]):
        return False
    desvio = mid[i] - v[i]
    if direcao < 0 and desvio > LIMIAR_VWAP_PTS:      # short com preço muito acima
        return True
    if direcao > 0 and desvio < -LIMIAR_VWAP_PTS:     # long com preço muito abaixo
        return True
    return False


def bloqueia_inclinacao(s: pd.DataFrame, i: int, direcao: int) -> bool:
    """F2: bloqueia entrada CONTRA a inclinação da VWAP dos últimos 30 min.

    CAUSALIDADE
        Compara `vwap[i]` com `vwap` de até 30 min ATRÁS. Só passado.
    """
    v = s["vwap"].to_numpy()
    ts = s.index
    j = int(ts.searchsorted(ts[i] - datetime.timedelta(seconds=JANELA_INCLINACAO_S)))
    if j < 0 or j >= i or not np.isfinite(v[j]) or not np.isfinite(v[i]):
        return False
    incl = v[i] - v[j]                       # >0 = VWAP subindo
    if direcao < 0 and incl > LIMIAR_INCLINACAO_PTS:
        return True
    if direcao > 0 and incl < -LIMIAR_INCLINACAO_PTS:
        return True
    return False


# ══════════════════════════════════════════════ backtest por modelo
def roda(s, ev, atr, modelo, poc, vwap, filtro=None):
    """Mesma regra de `saidas_variaveis_v2._roda_um`, com filtro opcional."""
    trades = []
    ocupado_ate = None
    for e in ev:
        if ocupado_ate is not None and e["ts"] <= ocupado_ate:
            continue
        i, d = e["i"], e["direcao"]
        a = atr[i]
        if not np.isfinite(a):
            continue
        if filtro is not None and filtro(s, i, d):
            continue

        if modelo == "fixo":
            r, i_saida = SV.executa_fixo_i(s, i, d, *SV.FIXO)
        else:  # "C" = trailing ATR, a melhor saída variável de 08/12
            dist_c = float(np.clip(SV.MULT_STOP * a, SV.STOP_MIN, SV.STOP_MAX))
            r, i_saida = SV.executa_trailing_i(
                s, i, d, dist_c, SV.MULT_ALVO_C * dist_c, dist_c, SV.HORIZONTE_S)

        trades.append({**r, "direcao": d, "ts": e["ts"]})
        ocupado_ate = s.index[min(i_saida, len(s) - 1)]
    return trades


def max_drawdown(trades: list[dict]) -> float:
    """Drawdown máximo da curva de PnL líquido, em pts.

    Roda o acumulado na ORDEM DE ENTRADA. Como é uma posição por vez, a curva
    de equity só se move quando um trade fecha — então isto é o drawdown
    realizado, não o flutuante. Drawdown flutuante exigiria marcar a posição
    aberta a mercado a cada tick; é maior e não é medido aqui.
    """
    eq = 0.0
    pico = 0.0
    dd = 0.0
    for t in trades:
        eq += t["bruto"] - CUSTO
        pico = max(pico, eq)
        dd = max(dd, pico - eq)
    return dd


def resumo(trades: list[dict]) -> dict:
    if not trades:
        return {"n": 0, "bruto": 0.0, "liq": 0.0, "acerto": 0.0,
                "dd": 0.0, "total": 0.0, "long_n": 0, "long_liq": 0.0,
                "short_n": 0, "short_liq": 0.0}
    br = [t["bruto"] for t in trades]
    liq = [x - CUSTO for x in br]
    lo = [x - CUSTO for t in trades if t["direcao"] > 0
          for x in [t["bruto"]]]
    sh = [x - CUSTO for t in trades if t["direcao"] < 0
          for x in [t["bruto"]]]
    return {
        "n": len(trades),
        "bruto": statistics.fmean(br),
        "liq": statistics.fmean(liq),
        "acerto": 100.0 * sum(1 for x in liq if x > 0) / len(liq),
        "dd": max_drawdown(trades),
        "total": sum(liq),
        "long_n": len(lo),
        "long_liq": statistics.fmean(lo) if lo else 0.0,
        "short_n": len(sh),
        "short_liq": statistics.fmean(sh) if sh else 0.0,
    }


MODELOS = [("fixo", "FIXO 150/75/900"), ("C", "C trailing ATR")]
FILTROS = [(None, "sem filtro"),
           (bloqueia_vwap, f"F1 |mid-vwap|>{LIMIAR_VWAP_PTS:.0f}"),
           (bloqueia_inclinacao, f"F2 incl.VWAP30m>{LIMIAR_INCLINACAO_PTS:.0f}")]


def principal() -> int:
    ap = argparse.ArgumentParser(
        description="Estresse direcional: 08/12 com drift linear injetado.")
    ap.add_argument("--data", default=DIA_PADRAO)
    a = ap.parse_args()
    dia = a.data

    print(f"carregando {dia}…", flush=True)
    cur = M.conecta().cursor()
    ticks0 = M.carrega_ticks(cur, dia)
    book0 = M.carrega_book(cur, dia)
    if ticks0.empty:
        raise SystemExit(f"sem ticks para {dia}")
    if book0.empty or book0["lado"].nunique() < 2:
        raise SystemExit("book sem os DOIS lados")
    pivot0 = M.pivot_book(book0)
    print(f"  ticks {len(ticks0):,} | book {len(pivot0):,}", flush=True)

    for d, nome in CENARIOS:
        print()
        print("=" * 112)
        print(f"CENÁRIO {nome.upper()}  (drift {d:+.0f} pts de 09:30 a 16:00)")
        print("=" * 112)
        tk, bk = aplica_drift(ticks0, pivot0, d)
        s = M.monta_sensores(tk, bk)
        atr = SV.atr_15m(tk, s.index)

        poc_t, _, _ = M.estruturas_progressivas(tk)
        ts_ticks = pd.DatetimeIndex(tk["ts"])
        ts_g = pd.DatetimeIndex(s.index)
        pos = np.clip(ts_ticks.searchsorted(ts_g, side="right") - 1,
                      0, len(tk) - 1)
        poc = poc_t.to_numpy()[pos]
        vwap = s["vwap"].to_numpy()

        ev_base = SV.trava(SV.gatilho_rev(s))
        print(f"  sensores {len(s):,} | eventos pós-cooldown {len(ev_base)}")

        for modelo, rot in MODELOS:
            print()
            print(f"  {rot}")
            print(f"  {'filtro':24s} {'n':>4s} {'acerto':>7s} {'bruto':>8s}"
                  f" {'liquid':>8s} {'total':>9s} {'DD':>8s}"
                  f" {'long n/liq':>14s} {'short n/liq':>14s}")
            for f, rot_f in FILTROS:
                tr = roda(s, ev_base, atr, modelo, poc, vwap, filtro=f)
                m = resumo(tr)
                print(f"  {rot_f:24s} {m['n']:4d} {m['acerto']:6.1f}%"
                      f" {m['bruto']:+8.2f} {m['liq']:+8.2f} {m['total']:+9.1f}"
                      f" {m['dd']:8.1f}"
                      f" {m['long_n']:5d}/{m['long_liq']:+7.1f}"
                      f" {m['short_n']:6d}/{m['short_liq']:+6.1f}")

    print()
    print("=" * 112)
    print("LEITURA")
    print("  O cenário CONTROLE (drift 0) tem de reproduzir o resultado do dia.")
    print("  Se não reproduzir, o pipeline sintético está errado e nada abaixo vale.")
    print("  'transferência' = drift aplicado ao book inteiro, não só ao mid.")
    print("  NÃO é um dia real: é 08/12 + rampa. Um gap seria mais letal.")
    print("=" * 112)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
