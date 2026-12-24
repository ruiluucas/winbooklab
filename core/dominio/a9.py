from __future__ import annotations

import math

from .parametros import (
    ALVO_PCT, CAMPO, FATOR_AGRESSAO, FILTRO_ZIG, PERNADAS_MIN, STOP_PCT, TICK,
    AGRESSAO_MIN,
    EMA_INCLINACAO_JANELA_S, EMA_MEIA_VIDA_S, EXIGIR_MID_INSTANTANEO,
    EXIGIR_NIVEL_VP, FILTRO_DIRECIONAL, FILTRO_IFR, FILTRO_INSTANTANEO,
    IFR_SOBRECOMPRA, IFR_SOBREVENDA,
    JANELA_INSTANTANEA_S, TOLERANCIA_NIVEL_VP,
)

def pct(arr, p):
    if not arr:
        return None
    s = sorted(arr)
    k = (len(s) - 1) * (p / 100.0)
    lo = int(k)
    hi = -(-int(k * 1000) // 1000)
    if lo == hi:
        return float(s[lo])
    return s[lo] + (s[hi] - s[lo]) * (k - lo)

def zigzag(mid, limiar=FILTRO_ZIG):
    n = len(mid)
    if n < 3:
        return []
    pivos = []
    tend = 1
    ext = mid[0]
    for i in range(1, n):
        v = mid[i]
        if tend > 0:
            if v > ext:
                ext = v
            elif ext - v >= limiar:
                pivos.append(ext)
                tend = -1
                ext = v
        else:
            if v < ext:
                ext = v
            elif v - ext >= limiar:
                pivos.append(ext)
                tend = 1
                ext = v
    amps = []
    for i in range(1, len(pivos)):
        d = abs(pivos[i] - pivos[i - 1])
        if d > 0:
            amps.append(d)
    return amps

def arredonda_tick(v):
    q = v / TICK
    return int(math.floor(q + 0.5)) * TICK

def zonas_de(mids):
    if not mids:
        return []
    cont = {}
    for m in mids:
        p = arredonda_tick(m)
        cont[p] = cont.get(p, 0) + 1
    if not cont:
        return []
    vals = list(cont.values())
    media = sum(vals) / len(vals)
    fortes = sorted(p for p, n in cont.items() if n > media * 1.5)
    zonas = []
    atual = []
    for p in fortes:
        if atual and p - atual[-1] > TICK * 2:
            zonas.append([min(atual), max(atual)])
            atual = []
        atual.append(p)
    if atual:
        zonas.append([min(atual), max(atual)])
    return [z for z in zonas if z[1] - z[0] >= TICK * 2]

def amplitude_percentual(mids_dia):
    pern = zigzag(mids_dia, FILTRO_ZIG)
    if len(pern) < PERNADAS_MIN:
        return None, None, len(pern)
    return pct(pern, ALVO_PCT), pct(pern, STOP_PCT), len(pern)

def decisao_entrada(mid, comp, vend, zonas, alvo, stop):
    if comp + vend < AGRESSAO_MIN:
        return 0, None
    if alvo is None or stop is None:
        return 0, None
    for lo, hi in zonas:
        na_hi = abs(mid - hi) <= CAMPO
        na_lo = abs(mid - lo) <= CAMPO
        if not na_hi and not na_lo:
            continue
        if na_hi and comp >= vend * FATOR_AGRESSAO:
            return 1, hi
        if na_lo and vend >= comp * FATOR_AGRESSAO:
            return -1, lo
    return 0, None

def ema(anterior: float | None, valor: float, alpha: float) -> float:
    if anterior is None:
        return valor
    return alpha * valor + (1.0 - alpha) * anterior

def alpha_de_meia_vida(meia_vida_s: float, dt_s: float) -> float:
    if dt_s <= 0:
        return 1.0
    return 1.0 - 0.5 ** (dt_s / meia_vida_s)

def bloqueia_direcional(mid: float, ema_atual: float | None,
                        ema_passado: float | None) -> bool:
    if not FILTRO_DIRECIONAL or ema_atual is None or ema_passado is None:
        return False
    inclinacao = ema_atual - ema_passado
    return inclinacao > 0 and mid > ema_atual

def bloqueia_direcional_baixa(mid: float, ema_atual: float | None,
                              ema_passado: float | None) -> bool:
    if not FILTRO_DIRECIONAL or ema_atual is None or ema_passado is None:
        return False
    inclinacao = ema_atual - ema_passado
    return inclinacao < 0 and mid < ema_atual

def bloqueia_instantaneo(direcao: int, comp_2s: int, vend_2s: int,
                         mid_atual: float, mid_passado: float | None) -> bool:
    if not FILTRO_INSTANTANEO:
        return False
    if direcao > 0:
        if comp_2s <= vend_2s:
            return True
        if EXIGIR_MID_INSTANTANEO and mid_passado is not None \
                and mid_atual < mid_passado:
            return True
        return False
    if direcao < 0:
        if vend_2s <= comp_2s:
            return True
        if EXIGIR_MID_INSTANTANEO and mid_passado is not None \
                and mid_atual > mid_passado:
            return True
        return False
    return True

def bloqueia_sem_nivel(mid: float, niveis_vp: tuple | list) -> bool:
    if not EXIGIR_NIVEL_VP or not niveis_vp:
        return False
    return min(abs(mid - n) for n in niveis_vp) > TOLERANCIA_NIVEL_VP
