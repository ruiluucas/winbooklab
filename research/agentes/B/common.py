from __future__ import annotations

"""Agente B — fluxo e propagador (B1-B3). Utilitarios causais.

Dados: research/cache_loader.py (5 pregoes, janela comum 09:52:38-14:41:57).
Fluxo: sinal de agressao por snapshot = sum(lado*vol) dos ticks em (bts[k-1], bts[k]]
       (par; sinal de tick e' +/-1 em lado_valido, 0 neutro).
Alvo: dmid futuro BRUTO em h segundos.
"""

import os
import sys

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.join(_RAIZ, "research") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research"))

import cache_loader as C  # noqa: E402

LAGS = np.unique(np.round(np.geomspace(1, 300, 60)).astype(int))
LAGS = LAGS[(LAGS >= 1) & (LAGS <= 300)]


def fluxo_snapshot(d):
    """Fluxo assinado (contratos) por snapshot: ticks com ts <= bts[k] desde bts[k-1].

    Causal (so ticks <= bts[k]). Retorna (f, dmid, mid).
    """
    lado = d.lado().astype(np.float64)
    sgn = lado * d.vol
    cs = np.concatenate([[0.0], np.cumsum(sgn)])
    hi = np.searchsorted(d.ts, d.bts, side="right")
    lo = np.concatenate([[0], hi[:-1]])
    f = cs[hi] - cs[lo]
    dmid = np.diff(d.mid, prepend=d.mid[0])
    return f, dmid, d.mid


def alvo_h(d, h):
    """dmid futuro BRUTO em h s: mid[t+h] - mid[t] (NaN se t+h fora do dia)."""
    j = np.searchsorted(d.bts, d.bts + h)
    ok = j < d.n
    fut = np.full(d.n, np.nan)
    fut[ok] = d.mid[j[ok]] - d.mid[ok]
    return fut


def acf_fluxo(f, lags=LAGS):
    """C(l) = corr(f_t, f_{t+l}) em snapshots (l em snapshots)."""
    x = f - f.mean()
    den = float((x * x).sum())
    if den <= 0:
        return np.full(len(lags), np.nan)
    out = np.empty(len(lags))
    for i, l in enumerate(lags):
        out[i] = float((x[l:] * x[:-l]).sum() / den)
    return out


def resposta_mid(mid, f, lags=LAGS, normaliza=False):
    """G(l) = E[dmid_{t+l} * f_t] / var(f), l em snapshots.

    normaliza=False: G em pontos por contrato (impacto por unidade de fluxo).
    """
    dm = np.diff(mid, prepend=mid[0])
    fc = f - f.mean()
    vf = float((fc * fc).mean())
    if vf <= 0:
        return np.full(len(lags), np.nan)
    out = np.empty(len(lags))
    for i, l in enumerate(lags):
        g = np.zeros(len(fc))
        g[:-l] = dm[l:]
        out[i] = float((g * fc).mean() / vf)
    return out


def ajusta_powerlaw(x, y, xmin=1, xmax=300):
    """Regressao log-log y ~ x^(-g): log|y| ~ a - g*log(x). y>0 apenas.

    Retorna (g, a, r2, n).
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(y) & (y > 0) & (x >= xmin) & (x <= xmax)
    if ok.sum() < 5:
        return float("nan"), float("nan"), float("nan"), int(ok.sum())
    lx = np.log(x[ok])
    ly = np.log(y[ok])
    A = np.column_stack([np.ones(len(lx)), lx])
    coef, *_ = np.linalg.lstsq(A, ly, rcond=None)
    pred = A @ coef
    ss_res = float(((ly - pred) ** 2).sum())
    ss_tot = float(((ly - ly.mean()) ** 2).sum())
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return float(-coef[1]), float(coef[0]), r2, int(ok.sum())


def janela_snap(d, h):
    """Indice j = primeiro snapshot >= t+h; usado para alvo e validade."""
    return np.searchsorted(d.bts, d.bts + h)
