"""Ferramentas comuns do Agente A (OFI/MLOFI e desequilibrio).

Construcao dos eventos e dos sinais CAUSAIS (feature em t usa so dados <= t):

- evento em t = snapshot do book (indice k) na grade regular de 1 s
  (`grade`). A grade e' pre-registrada e fixa para os 4 horizontes.
  Pontos de grade cujo [t, t+h] contem lacuna > 3 s (mascara_sem_gap) sao
  removidos: uma parada longa (ex.: 5453 s em 14/12) gera centenas de pontos
  com o mesmo snapshot e alvo = salto de reabertura (|dmid| ~ 300 pts), o que
  infla o IC de qualquer feature (micro 0.03 -> 0.68 em 14/12).
- sinais:
    ofi_h(d, k, h)   = OFI CKS (Cont-Kukanov-Stoikov) dos k primeiros
                       niveis, acumulado na janela (t-h, t] (pts/h)
    ofi_series(d, k) = OFI do snapshot corrente (delta t-1 -> t)
    deseq_top(d)     = I = (Qb0-Qa0)/(Qb0+Qa0) no topo
    microprice_mid(d)= (Qa0*pb0 + Qb0*pa0)/(Qb0+Qa0) - mid
                       (= I*spread/2, identico a I a menos do spread)
    beta_cks_60(d)   = cov(dmid, ofi5)/var(ofi5) na janela (t-60 s, t]
                       (beta CKS, MODERADOR de regime, nao direcao)
- alvo(d, idx, h) = mid[t+h] - mid[t] em BRUTO (pts).
"""

from __future__ import annotations

import numpy as np


# ---------------------------------------------------------------------------
# OFI (Cont-Kukanov-Stoikov)
# ---------------------------------------------------------------------------
def _ofi_nivel(pb_prev, qb_prev, pa_prev, qa_prev, pb_cur, qb_cur, pa_cur, qa_cur):
    """OFI de 1 nivel entre snapshots consecutivos (CKS)."""
    dw_b = np.where(pb_cur > pb_prev, qb_cur,
                    np.where(pb_cur == pb_prev, qb_cur - qb_prev, -qb_prev))
    dw_a = np.where(pa_cur > pa_prev, -qa_prev,
                    np.where(pa_cur == pa_prev, qa_cur - qa_prev, qa_cur))
    return dw_b - dw_a


def ofi_series(d, k=1):
    """OFI (k primeiros niveis) por snapshot; (n,) com 0.0 no primeiro.

    ofi[t] = contribuicao t-1 -> t (soma de k niveis CKS).
    """
    n = d.n
    out = np.zeros(n, dtype=float)
    pb, qb, pa, qa = d.pb, d.qb, d.pa, d.qa
    s = _ofi_nivel(pb[:-1, 0], qb[:-1, 0], pa[:-1, 0], qa[:-1, 0],
                   pb[1:, 0], qb[1:, 0], pa[1:, 0], qa[1:, 0])
    for j in range(1, k):
        s = s + _ofi_nivel(pb[:-1, j], qb[:-1, j], pa[:-1, j], qa[:-1, j],
                           pb[1:, j], qb[1:, j], pa[1:, j], qa[1:, j])
    out[1:] = s
    return out


def ofi_h(d, k, h):
    """OFI de k niveis acumulado em (t-h, t] para cada snapshot t (causal)."""
    bts = d.bts
    n = d.n
    x = ofi_series(d, k)
    c = np.concatenate([[0.0], np.cumsum(x)])
    i1 = np.arange(n)
    i0 = np.searchsorted(bts, bts - h, side="right")
    return c[i1 + 1] - c[np.minimum(i0 + 1, n)]


# ---------------------------------------------------------------------------
# Desequilibrio e microprice
# ---------------------------------------------------------------------------
def deseq_top(d):
    """I = (Qb0 - Qa0)/(Qb0 + Qa0)."""
    qb = d.qb[:, 0]
    qa = d.qa[:, 0]
    return (qb - qa) / np.maximum(qb + qa, 1.0)


def microprice_mid(d):
    """(Qa0*Bid0 + Qb0*Ask0)/(Qb0+Qa0) - mid (convencao do pre-registro)."""
    qb = d.qb[:, 0]
    qa = d.qa[:, 0]
    micro = (qa * d.pb[:, 0] + qb * d.pa[:, 0]) / np.maximum(qb + qa, 1.0)
    return micro - d.mid


# ---------------------------------------------------------------------------
# beta_CKS (moderador de regime) em janela de 60 s
# ---------------------------------------------------------------------------
def beta_cks_60(d, janela=60.0):
    """beta_CKS = cov(dmid, ofi5)/var(ofi5) em (t-janela, t] (causal).

    Usa dmid e ofi5 do snapshot corrente e anteriores. Var=0 -> NaN.
    """
    bts = d.bts
    n = d.n
    dm = np.zeros(n)
    dm[1:] = np.diff(d.mid)
    of = ofi_series(d, 5)
    i1 = np.arange(n)
    i0 = np.searchsorted(bts, bts - janela, side="right")
    cum = {
        "x": np.concatenate([[0.0], np.cumsum(dm)]),
        "y": np.concatenate([[0.0], np.cumsum(of)]),
        "xx": np.concatenate([[0.0], np.cumsum(dm * dm)]),
        "yy": np.concatenate([[0.0], np.cumsum(of * of)]),
        "xy": np.concatenate([[0.0], np.cumsum(dm * of)]),
    }
    lo = np.minimum(i0, n - 1)
    sx = cum["x"][i1] - cum["x"][lo]
    sy = cum["y"][i1] - cum["y"][lo]
    sxx = cum["xx"][i1] - cum["xx"][lo]
    syy = cum["yy"][i1] - cum["yy"][lo]
    sxy = cum["xy"][i1] - cum["xy"][lo]
    m = np.maximum(i1 - lo, 1).astype(float)
    cov = sxy / m - (sx / m) * (sy / m)
    var = syy / m - (sy / m) ** 2
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where(var > 0, cov / var, np.nan)
    return out


# ---------------------------------------------------------------------------
# Eventos na grade regular (1 s) e alvo
# ---------------------------------------------------------------------------
def grade(bts, passo=1.0):
    """Indices do snapshot em cada instante da grade t0 + j*passo."""
    ts = np.arange(bts[0], bts[-1], passo)
    idx = np.searchsorted(bts, ts)
    return idx[idx < len(bts)]


def alvo(d, idx, h):
    """Delta mid BRUTO em t+h (pts), para os indices `idx` da grade."""
    bts = d.bts
    n = d.n
    te = bts[idx] + h
    j = np.searchsorted(bts, te)
    ok = j < n
    a = np.full(len(idx), np.nan)
    a[ok] = d.mid[j[ok]] - d.mid[idx[ok]]
    return a


def mascara_sem_gap(d, idx, h, limiar=3.0):
    """True para indice da grade cujo [t, t+h] NAO contem lacuna > limiar s."""
    bts = d.bts
    n = d.n
    j = np.searchsorted(bts, bts + h)
    dt = np.concatenate([[0.0], np.diff(bts)])
    cbig = np.concatenate([[0.0], np.cumsum(dt > limiar)])
    ok = j < n
    jj = np.minimum(j, n - 1)
    return ok[idx] & ((cbig[jj[idx]] - cbig[idx]) == 0)


def eventos(d, sinais, h, passo=1.0):
    """Arrays (sinais..., alvo, t0, dia) na grade, sem lacuna no [t, t+h].

    `sinais` = {nome: fn(d, idx) -> vetor}.
    """
    idx = grade(d.bts, passo)
    alvo_v = alvo(d, idx, h)
    ok = np.isfinite(alvo_v) & mascara_sem_gap(d, idx, h)
    idx = idx[ok]
    out = {"alvo": alvo_v[ok], "t0": d.bts[idx],
           "dia": np.full(len(idx), d.dia)}
    for nome, fn in sinais.items():
        out[nome] = np.asarray(fn(d, idx), dtype=float)
    return out


def concat_dias(partes, chaves):
    """Concatena os 5 dias num vetor unico (ordem dos dias explicita)."""
    return {k: np.concatenate([p[k] for p in partes]) for k in chaves}
