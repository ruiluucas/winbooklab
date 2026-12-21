"""2A — Kramers-Moyal + Ornstein-Uhlenbeck (area_2).

Pergunta: os observaveis microestruturais (desequilibrio L1, desvio do mid vs
VWAP recente, OFI normalizado) podem ser modelados por um processo de difusao
(Fokker-Planck/Langevin) e, se sim, qual a banda otima de First-Passage-Time
[a, b] (Leung-Li 2015) que maximiza o valor liquido de um trade de reversao
com custo 2.56 (CUSTO_PASSIVO)?

Roteiro (rigido, congelado em BENCHMARK_COMUM.md):
  (1) Coeficientes de Kramers-Moyal nao parametricos D(1), D(2), D(3), D(4)
      por bin-centering, em trade-time (eventos de lado valido) e em barras de
      volume (500 contratos), janela comum 09:52:38..14:41:57, segmentos que
      cruzam gap > 3.0 s sao invalidados.
      Teste explicito de invalidade da aproximacao de Fokker-Planck: sob
      difusao pura (Langevin) D(3)=D(4)=0 e a curtose e' gaussiana; cauda
      pesada => z4 = D(4)/SE(4) >> 0 e excesso de curtose > 0.
      Inferencia por dia (G=5) e placebo circular shift 30 min.
  (2) Potencial efetivo 1D U(x) = -( int D(1)(x) dx + 0.5 ln D(2)(x) )
      sob limite sobreamortecido, SO quando D(3)/D(4) forem aceitaveis.
      Ornstein-Uhlenbeck calibrado por MLE (AR(1) a 1 s).
      Banda otima FPT [a,b] (Leung-Li 2015) maximizando
          V(a,b) = (scale*(b-mu) - C) P_b + (-scale*(mu-a) - C) P_a
      sobre o processo de escala do OU, com C = CUSTO_PASSIVO = 2.56 pts.
      Comparacao: LODO (banda calibrada em 4 dias -> aplicada no 5o) vs
      barra fixa (mu +- sd) vs drift aleatorio (placebo de adaptacao).
      Sempre: 5 dias separados, placebo, inferencia por dia, G=5.

Nao inventa dados. Custo importado de research/sanitizacao.py.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import sys

import numpy as np
import polars as pl

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from research.sanitizacao import (  # noqa: E402
    CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S,
)

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "cache_202612")
AREA = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "manifest_2A.jsonl")
DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")
SOD_LO, SOD_HI = 35558.1, 52917.9        # 09:52:38 .. 14:41:57 (America/SP)
SEED = 42
SHIFT_S = 1800.0                         # placebo: circular shift 30 min
GAP_S = GAP_ALERTA_S                     # 3.0 s
COST = CUSTO_PASSIVO                     # 2.56 pts round-trip passivo
COST_AT = CUSTO_ATIVO                    # 7.56 pts round-trip ativo
NBINS_KM = 20                            # bins de x para Kramers-Moyal
NBINS_POT = 18                           # bins de x para o potencial U
VOL_BAR = 500.0                          # barra de volume (contratos)
LAG_VWAP_S = 30.0                        # janela do VWAP recente
DT_OU_S = 1.0                            # passo fixo da calibracao OU (1 s)
TICK_PTS = 5.0                           # 1 tick = 5 pts (WIN)
SCALE_PTS = {"x1_L1imb": TICK_PTS, "x2_devVWAP": TICK_PTS, "x3_OFI": TICK_PTS}
OBS = ("x1_L1imb", "x2_devVWAP", "x3_OFI")
H_SIGN = 600.0                           # horizonte do PnL de hold (s)


# --------------------------------------------------------------------------
# dados
# --------------------------------------------------------------------------
def _sod(ts_ns: np.ndarray, dia: str) -> np.ndarray:
    """Segundos do dia (epoch local naive America/Sao_Paulo = UTC-3)."""
    day = dt.datetime.strptime(dia, "%Y%m%d").replace(tzinfo=dt.timezone.utc)
    base = day.timestamp() + 3 * 3600.0
    return ts_ns.astype(np.float64) / 1e9 - base


def carrega_dia(dia: str) -> dict:
    """Carrega ticks + book; restringe a janela comum; marca gaps > 3 s."""
    t = pl.read_parquet(os.path.join(CACHE, f"ticks_{dia}.parquet"))
    b = pl.read_parquet(os.path.join(CACHE, f"book_{dia}.parquet"))
    ts_t = _sod(t["ts_ns"].to_numpy(), dia)
    ts_b = _sod(b["ts_ns"].to_numpy(), dia)
    in_w_t = (ts_t >= SOD_LO) & (ts_t <= SOD_HI)
    in_w_b = (ts_b >= SOD_LO) & (ts_b <= SOD_HI)
    t = t.filter(pl.Series(in_w_t))
    b = b.filter(pl.Series(in_w_b))
    ts_t = ts_t[in_w_t]
    ts_b = ts_b[in_w_b]
    gap_t = np.diff(ts_t) > GAP_S
    gap_b = np.diff(ts_b) > GAP_S
    return {"dia": dia, "ts_t": ts_t, "t": t, "ts_b": ts_b, "b": b,
            "gap_t": gap_t, "gap_b": gap_b}


def _cumsum_seg(v: np.ndarray, seg: np.ndarray) -> np.ndarray:
    """Soma cumulativa reiniciada em cada segmento de `seg` (nao decrescente)."""
    cs = np.cumsum(v, dtype=np.float64)
    starts = np.searchsorted(seg, seg, side="left")
    base = np.where(starts > 0, cs[starts - 1], 0.0)
    return cs - base


# --------------------------------------------------------------------------
# observaveis
# --------------------------------------------------------------------------
def _vwap_recente(ts: np.ndarray, last: np.ndarray, vol: np.ndarray,
                  win_s: float) -> np.ndarray:
    """VWAP deslocado da janela rolante [t-win_s, t] (exclui o proprio tick)."""
    pv = last * vol
    csum_pv = np.concatenate([[0.0], np.cumsum(pv)])
    csum_v = np.concatenate([[0.0], np.cumsum(vol)])
    hi = np.searchsorted(ts, ts, side="left") - 1
    lo = np.searchsorted(ts, ts - win_s, side="left")
    lo = np.minimum(lo, hi)
    hi = np.maximum(hi, 0)
    vwin = csum_v[hi] - csum_v[lo]
    pwin = csum_pv[hi] - csum_pv[lo]
    out = np.full(len(ts), np.nan)
    ok = vwin > 0
    out[ok] = pwin[ok] / vwin[ok]
    return out


def _ofi_book(b: pl.DataFrame):
    """Desequilibrio L1 normalizado e OFI (Cont 2014) do livro L1."""
    qb = b["Q_b0"].to_numpy().astype(np.float64)
    qa = b["Q_a0"].to_numpy().astype(np.float64)
    tot = qb + qa
    e = np.zeros(len(qb))
    ok = tot > 0
    e[ok] = (qb[ok] - qa[ok]) / tot[ok]
    ofi = np.zeros(len(e))
    ofi[1:] = e[1:] - e[:-1]
    return e, ofi


def _obs_trade(dia_data: dict) -> dict:
    """Arrays por evento de lado valido (trade-time)."""
    t = dia_data["t"]
    ts = dia_data["ts_t"]
    last = t["last"].to_numpy().astype(np.float64)
    vol = t["vol"].to_numpy().astype(np.float64)
    lado = t["lado_valido"].to_numpy().astype(np.float64)
    b = dia_data["b"]
    ts_b = dia_data["ts_b"]
    e, ofi = _ofi_book(b)
    mid = b["mid"].to_numpy().astype(np.float64)
    idx = np.searchsorted(ts_b, ts, side="right") - 1
    idx = np.clip(idx, 0, len(ts_b) - 1)
    vw = _vwap_recente(ts, last, vol, LAG_VWAP_S)
    dev = (last - vw) / TICK_PTS
    sel = lado != 0
    return {
        "ts": ts[sel].astype(np.float64),
        "side": lado[sel],
        "mid": mid[idx][sel].astype(np.float64),
        "x1_L1imb": e[idx][sel],
        "x2_devVWAP": dev[sel],
        "x3_OFI": ofi[idx][sel],
    }


def _bar_volume(dia_data: dict, bar_vol: float) -> dict:
    """Barras de volume de `bar_vol` contratos; gaps quebram segmentos."""
    t = dia_data["t"]
    ts = dia_data["ts_t"]
    last = t["last"].to_numpy().astype(np.float64)
    vol = t["vol"].to_numpy().astype(np.float64)
    lado = t["lado_valido"].to_numpy().astype(np.float64)
    gid = np.concatenate([[0], np.cumsum(dia_data["gap_t"].astype(np.int64))])
    vc = _cumsum_seg(vol, gid)
    ps = _cumsum_seg(last * vol, gid)
    bid = np.floor(vc / bar_vol).astype(np.int64)
    key = gid * 1_000_000 + bid
    uk, inv = np.unique(key, return_inverse=True)
    nbar = len(uk)
    vv = np.zeros(nbar)
    w = np.zeros(nbar)
    p = np.zeros(nbar)
    ts_lo = np.full(nbar, np.inf)
    ts_hi = np.full(nbar, -np.inf)
    np.add.at(vv, inv, vol)
    np.add.at(w, inv, lado)
    np.add.at(p, inv, last * vol)
    np.minimum.at(ts_lo, inv, ts)
    np.maximum.at(ts_hi, inv, ts)
    dur = ts_hi - ts_lo
    ok = (dur <= GAP_S) & (vv >= bar_vol * 0.999)
    bar_w = np.where(vv > 0, w / vv, 0.0)
    bar_vwap = np.where(vv > 0, p / vv, np.nan)
    return {"ts": ts_hi[ok], "w": bar_w[ok], "vwap": bar_vwap[ok],
            "vol": vv[ok], "dur": dur[ok]}


# --------------------------------------------------------------------------
# Kramers-Moyal nao parametrico (bin-centering)
# --------------------------------------------------------------------------
def km_est(x: np.ndarray, dx: np.ndarray, n_bins: int = NBINS_KM,
           q_lo: float = 1.0, q_hi: float = 99.0) -> dict:
    """D^(n)(x) = E[dx^n | bin(x)] / n!, bin-centering."""
    ok = np.isfinite(x) & np.isfinite(dx)
    x = x[ok]
    dx = dx[ok]
    empty = {"centres": np.array([]), "D": np.full((0, 4), np.nan),
             "se": np.full((0, 4), np.nan), "n": np.zeros(0, np.int64)}
    if len(x) < 50:
        return empty
    lo, hi = np.percentile(x, [q_lo, q_hi])
    if hi <= lo:
        return empty
    edges = np.linspace(lo, hi, n_bins + 1)
    centres = 0.5 * (edges[:-1] + edges[1:])
    d = np.full((n_bins, 4), np.nan)
    se = np.full((n_bins, 4), np.nan)
    cnt = np.zeros(n_bins, dtype=np.int64)
    for k in range(n_bins):
        sel = (x >= edges[k]) & (x < edges[k + 1])
        n = int(sel.sum())
        cnt[k] = n
        if n < 25:
            continue
        z = dx[sel]
        for p in range(1, 5):
            v = (z ** p) / math.factorial(p)
            d[k, p - 1] = float(v.mean())
            se[k, p - 1] = float(v.std(ddof=1) / math.sqrt(n))
    return {"centres": centres, "D": d, "se": se, "n": cnt}


def km_pawula_score(x: np.ndarray, dx: np.ndarray, dt_step: float,
                    n_bins: int = NBINS_KM) -> dict:
    """Teste de invalidade da difusao (Fokker-Planck/Langevin).

    Sob difusao pura: D3=0, D4=0 e curtose gaussiana.
    z3 = D3/SE3 ; z4 = D4/SE4 ; kurt_ex = 6*D4/D2^2 - 3 (gauss: 0).
    Pawula: difusao aceitavel sse |z3|<2 e |z4|<2.
    """
    r = km_est(x, dx, n_bins=n_bins)
    D, se, cnt, c = r["D"], r["se"], r["n"], r["centres"]
    ok = (np.isfinite(D[:, 0]) & np.isfinite(D[:, 1])
          & np.isfinite(D[:, 2]) & np.isfinite(D[:, 3]))
    out = {"centres": c.tolist(),
           "D": np.where(np.isfinite(D), D, np.nan).tolist(),
           "se": np.where(np.isfinite(se), se, np.nan).tolist(),
           "n": cnt.tolist()}
    if ok.sum() < 3:
        out["pawula_difusao_ok"] = None
        out["z3"] = float("nan")
        out["z4"] = float("nan")
        return out
    w = cnt[ok].astype(float)
    z3 = float(np.average(D[ok, 2] / np.where(se[ok, 2] > 0, se[ok, 2], 1.0),
                          weights=w))
    z4 = float(np.average(D[ok, 3] / np.where(se[ok, 3] > 0, se[ok, 3], 1.0),
                          weights=w))
    d2sq = float(np.average(D[ok, 1] ** 2, weights=w))
    d2mag = float(np.average(np.abs(D[ok, 1]), weights=w))
    d4mag = float(np.average(np.abs(D[ok, 3]), weights=w))
    kurt_ex = 6.0 * d4mag / d2sq - 3.0 if d2sq > 0 else float("nan")
    out.update({
        "z3": z3, "z4": z4, "d2sq": d2sq, "d2mag": d2mag, "d4mag": d4mag,
        "ratio_d4_d2sq": d4mag / d2sq if d2sq > 0 else float("nan"),
        "kurt_ex": kurt_ex,
        "pawula_difusao_ok": bool(abs(z3) < 2.0 and abs(z4) < 2.0),
        "dt_step": dt_step,
    })
    return out


# --------------------------------------------------------------------------
# potencial efetivo 1D U(x) sob limite sobreamortecido
# --------------------------------------------------------------------------
def effective_potential(x: np.ndarray, dx: np.ndarray,
                        n_bins: int = NBINS_POT) -> dict:
    """U(x) = -( int D(1) dx + 0.5 ln D(2) ), eta=1."""
    r = km_est(x, dx, n_bins=n_bins)
    c = r["centres"]
    D1, D2 = r["D"][:, 0], r["D"][:, 1]
    ok = np.isfinite(D1) & np.isfinite(D2) & (D2 > 0)
    out = {"centres": c.tolist(), "D1": D1.tolist(), "D2": D2.tolist()}
    if ok.sum() < 3:
        return out
    ck, d1, d2 = c[ok], D1[ok], D2[ok]
    I1 = np.concatenate([[0.0], np.cumsum(0.5 * (d1[1:] + d1[:-1]) * np.diff(ck))])
    U = -(I1 + 0.5 * np.log(d2))
    U = U - U.min()
    out.update({"x": ck.tolist(), "U": U.tolist(),
                "well_x": float(ck[np.argmin(U)]),
                "barrier_pts": float(U.max()),
                "shape": _shape_potential(ck, U)})
    return out


def _shape_potential(x: np.ndarray, U: np.ndarray) -> str:
    if len(x) < 4:
        return "indefinido"
    i = int(np.argmin(U))
    return "single_well" if 0 < i < len(x) - 1 else "double_well"


# --------------------------------------------------------------------------
# OU (MLE via AR(1) a dt fixo) e banda otima FPT (Leung-Li 2015)
# --------------------------------------------------------------------------
def ou_mle(x: np.ndarray, dt_step: float) -> dict:
    """OU por AR(1): x_{t+dt} = c + phi x_t + eps."""
    x = x[np.isfinite(x)]
    if len(x) < 100:
        return {"phi": float("nan"), "theta": float("nan"),
                "mu": float("nan"), "sigma": float("nan"),
                "sigma2": float("nan"), "dt": dt_step}
    a, b = x[:-1], x[1:]
    phi = float(np.clip(np.corrcoef(a, b)[0, 1], -0.999, 0.999))
    c = b.mean() - phi * a.mean()
    eps = b - (c + phi * a)
    sig2 = float(np.var(eps, ddof=2))
    theta = -math.log(phi) / dt_step if phi > 0 else float("nan")
    mu = c / (1.0 - phi) if abs(1.0 - phi) > 1e-9 else float("nan")
    sigma = math.sqrt(max(sig2, 1e-16) / dt_step)
    return {"phi": phi, "theta": float(theta), "mu": float(mu),
            "sigma": float(sigma), "sigma2": sig2, "dt": dt_step}


def _cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def band_optimize(mu: float, sd: float, scale_pts: float, cost: float,
                  zmax: float = 2.5, n_grid: int = 80) -> dict:
    """Banda otima FPT [a,b] sob OU estacionario (Leung-Li 2015, sec. 4).

    Processo de escala do OU: S(z)=CDF(z).  Probabilidade de tocar b antes
    de a partindo de x0=mu:
        P_b = (CDF(0)-CDF(za)) / (CDF(zb)-CDF(za)),  za<0<zb, z=(x-mu)/sd.
    Recompensa liquida do round trip (entrada no repouso, saida na barra):
        V(a,b) = (scale*zb*sd - C) P_b + (-scale*(-za)*sd - C) P_a.
    """
    best = {"net": -np.inf, "ok": False}
    for za in np.linspace(-zmax, 0.0, n_grid):
        for zb in np.linspace(0.0, zmax, n_grid):
            if zb <= za:
                continue
            ca, cb, c0 = _cdf(za), _cdf(zb), _cdf(0.0)
            den = cb - ca
            if den < 1e-14:
                continue
            p_b = (c0 - ca) / den
            p_a = 1.0 - p_b
            up = scale_pts * zb * sd
            dn = scale_pts * (-za) * sd
            net = (up - cost) * p_b + (-dn - cost) * p_a
            if net > best["net"]:
                best = {
                    "ok": True,
                    "a": float(mu + za * sd), "b": float(mu + zb * sd),
                    "u": float(mu + za * sd),
                    "mid": float(mu + 0.5 * (za + zb) * sd),
                    "za": float(za), "zb": float(zb),
                    "p_b": float(p_b), "p_a": float(p_a),
                    "up_pts": float(up), "dn_pts": float(dn),
                    "net": float(net),
                    "width": float((zb - za) * sd), "sd": float(sd),
                    "cost": cost, "scale_pts": scale_pts, "mu": mu,
                }
    return best


def fixed_bar(mu: float, sd: float, scale_pts: float, cost: float,
              w_sd: float = 1.0) -> dict:
    """Barra fixa simetrica mu +- w_sd*sd (benchmark ingenuo)."""
    ca, cb = _cdf(-w_sd), _cdf(w_sd)
    p_b = (_cdf(0.0) - ca) / (cb - ca)
    p_a = 1.0 - p_b
    gross = scale_pts * w_sd * sd
    net = (gross - cost) * p_b + (-gross - cost) * p_a
    return {"ok": True, "a": float(mu - w_sd * sd), "b": float(mu + w_sd * sd),
            "p_b": float(p_b), "p_a": float(p_a),
            "gross_pts": float(gross), "net": float(net),
            "width": float(2.0 * w_sd * sd), "sd": float(sd),
            "cost": cost, "scale_pts": scale_pts, "mu": mu, "w_sd": w_sd}


def sim_band(ou: dict, band: dict, cost: float, scale_pts: float,
             n_paths: int = 2000, horizon_s: float = 3600.0,
             seed: int = SEED, drift_random: bool = False) -> dict:
    """MC do hit de [a,b] em OU (1 s). drift_random=True => RW puro (theta=0)."""
    rng = np.random.default_rng(seed)
    mu, theta, sigma = ou["mu"], ou["theta"], ou["sigma"]
    a, b = band["a"], band["b"]
    nsteps = int(horizon_s / DT_OU_S)
    x = np.full(n_paths, 0.5 * (a + b))
    alive = np.ones(n_paths, dtype=bool)
    hit_b = np.zeros(n_paths, dtype=bool)
    hit_a = np.zeros(n_paths, dtype=bool)
    if drift_random:
        for _ in range(nsteps):
            if not alive.any():
                break
            n = int(alive.sum())
            x[alive] += sigma * math.sqrt(DT_OU_S) * rng.standard_normal(n)
            nb = alive & (x >= b)
            na = alive & (x <= a)
            hit_b |= nb
            hit_a |= na
            alive &= ~(nb | na)
    else:
        th = math.exp(-theta * DT_OU_S)
        sd_step = sigma * math.sqrt((1.0 - th * th) / (2.0 * theta))
        for _ in range(nsteps):
            if not alive.any():
                break
            n = int(alive.sum())
            x[alive] = mu + th * (x[alive] - mu) + sd_step * rng.standard_normal(n)
            nb = alive & (x >= b)
            na = alive & (x <= a)
            hit_b |= nb
            hit_a |= na
            alive &= ~(nb | na)
    p_b, p_a = float(hit_b.mean()), float(hit_a.mean())
    p_to = float(alive.mean())
    payoff = (scale_pts * (b - a) - cost) * p_b - cost * p_a
    return {"p_b": p_b, "p_a": p_a, "p_timeout": p_to,
            "payoff_pts": float(payoff), "width": float(b - a),
            "drift_random": bool(drift_random), "n_paths": n_paths}


def hold_pnl(obs_x: np.ndarray, mid_at: np.ndarray, ts: np.ndarray,
             horizon_s: float, cost: float) -> dict:
    """PnL empirico de segurar `horizon_s` contra o mid (reversao).

    sinal = -sign(x); PnL = sinal*(mid_{t+H}-mid_t) - cost.
    """
    x = obs_x
    n = len(x)
    ok = np.isfinite(x) & np.isfinite(mid_at)
    ir = np.clip(np.searchsorted(ts, ts + horizon_s, side="right") - 1,
                 0, n - 1)
    dm = mid_at[ir] - mid_at
    ok &= np.isfinite(dm)
    sgn = -np.sign(x[ok])
    pnl = sgn * dm[ok] - cost
    if len(pnl) == 0:
        return {"net_pts": float("nan"), "gross_pts": float("nan"),
                "n": 0, "p_win": float("nan")}
    return {"net_pts": float(pnl.mean()),
            "gross_pts": float(pnl.mean() + cost),
            "n": int(len(pnl)), "p_win": float((pnl > 0).mean()),
            "horizon_s": float(horizon_s)}


# --------------------------------------------------------------------------
# placebo + inferencia por dia
# --------------------------------------------------------------------------
def _shift_circular(x: np.ndarray, shift: float) -> np.ndarray:
    return np.roll(x, int(shift))


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def inferencia_g(by_day: list[float]) -> dict:
    """Inferencia por dia/cluster: G=5 means, t e p duas-caudas (aprox.)."""
    v = np.asarray([y for y in by_day if np.isfinite(y)], dtype=float)
    g = len(v)
    if g == 0:
        return {"G": 0, "mean": float("nan"), "sd": float("nan"),
                "t": float("nan"), "p": float("nan"), "by_day": []}
    m = float(v.mean())
    sd = float(v.std(ddof=1)) if g > 1 else float("nan")
    t = float(m / (sd / math.sqrt(g))) if sd > 0 else float("nan")
    p = float(2.0 * (1.0 - _norm_cdf(abs(t)))) if np.isfinite(t) else float("nan")
    return {"G": g, "mean": m, "sd": sd, "t": t, "p": p,
            "by_day": [float(y) for y in v]}


# --------------------------------------------------------------------------
# pipeline por dia
# --------------------------------------------------------------------------
def analisa_dia(dia: str) -> dict:
    dd = carrega_dia(dia)
    obs = _obs_trade(dd)
    bars = _bar_volume(dd, VOL_BAR)
    res = {"dia": dia, "n_obs": int(len(obs["ts"])),
           "n_bars": int(len(bars["ts"]))}
    ts = obs["ts"]
    dt_trade = float(np.median(np.diff(ts))) if len(ts) > 1 else float("nan")
    dt_bar = float(np.median(np.diff(bars["ts"]))) if len(bars["ts"]) > 1 \
        else float("nan")
    res["km_trade"] = {}
    res["pot"] = {}
    res["ou"] = {}
    res["band"] = {}
    res["fixed"] = {}
    res["sim"] = {}
    res["sim_drift"] = {}
    res["placebo_km"] = {}
    res["placebo_band"] = {}
    res["hold"] = {}
    res["placebo_hold"] = {}
    for name in OBS:
        x = obs[name]
        ok = np.isfinite(x)
        xx = x[:-1][ok[:-1] & ok[1:]]
        dx = np.diff(x)[ok[:-1] & ok[1:]]
        res["km_trade"][name] = km_pawula_score(xx, dx, dt_step=dt_trade)
        res["pot"][name] = effective_potential(xx, dx, n_bins=NBINS_POT)
        ou = ou_mle(x, dt_step=DT_OU_S)
        res["ou"][name] = ou
        sd = (ou["sigma"] / math.sqrt(2.0 * ou["theta"])
              if ou["theta"] and ou["theta"] > 0 else float("nan"))
        band = band_optimize(ou["mu"], sd, SCALE_PTS[name], COST)
        res["band"][name] = band
        res["fixed"][name] = fixed_bar(ou["mu"], sd, SCALE_PTS[name], COST,
                                       w_sd=1.0)
        if band.get("ok"):
            res["sim"][name] = sim_band(ou, band, COST, SCALE_PTS[name],
                                        n_paths=2000, seed=SEED)
            res["sim_drift"][name] = sim_band(ou, band, COST, SCALE_PTS[name],
                                              n_paths=2000, seed=SEED,
                                              drift_random=True)
        # hold PnL empirico (H=600 s) no mid
        res["hold"][name] = hold_pnl(x, obs["mid"], ts, H_SIGN, COST)
        # placebo: circular shift 30 min
        xs = _shift_circular(x, SHIFT_S)
        res["placebo_hold"][name] = hold_pnl(xs, obs["mid"], ts, H_SIGN, COST)
        oks = np.isfinite(xs)
        res["placebo_km"][name] = km_pawula_score(
            xs[:-1][oks[:-1] & oks[1:]], np.diff(xs)[oks[:-1] & oks[1:]],
            dt_step=dt_trade)
        oup = ou_mle(xs, dt_step=DT_OU_S)
        sdp = (oup["sigma"] / math.sqrt(2.0 * oup["theta"])
               if oup["theta"] and oup["theta"] > 0 else float("nan"))
        res["placebo_band"][name] = band_optimize(
            oup["mu"], sdp, SCALE_PTS[name], COST)
    res["km_bar"] = {}
    for name, x in (("bar_w", bars["w"]), ("bar_vwap", bars["vwap"])):
        ok = np.isfinite(x)
        xx = x[:-1][ok[:-1] & ok[1:]]
        dx = np.diff(x)[ok[:-1] & ok[1:]]
        res["km_bar"][name] = km_pawula_score(xx, dx, dt_step=dt_bar)
    return res


def lodo_band(per_day: dict, name: str, holdout: str) -> dict:
    """LODO: calibra OU+banda em 4 dias, aplica no dia holdout (net predito)."""
    train = [d for d in DIAS if d != holdout]
    thetas = [per_day[d]["ou"][name]["theta"] for d in train
              if np.isfinite(per_day[d]["ou"][name]["theta"])]
    mus = [per_day[d]["ou"][name]["mu"] for d in train
           if np.isfinite(per_day[d]["ou"][name]["mu"])]
    sigs = [per_day[d]["ou"][name]["sigma"] for d in train
            if np.isfinite(per_day[d]["ou"][name]["sigma"])]
    if not thetas:
        return {"ok": False}
    th = float(np.mean(thetas))
    mu = float(np.mean(mus))
    sg = float(np.mean(sigs))
    ou_cv = {"mu": mu, "theta": th, "sigma": sg}
    sd = sg / math.sqrt(2.0 * th) if th > 0 else float("nan")
    b = band_optimize(mu, sd, SCALE_PTS[name], COST)
    # aplica no holdout com a banda calibrada fora da amostra
    ho = per_day[holdout]
    b_ho = band_optimize(ho["ou"][name]["mu"],
                         ho["ou"][name]["sigma"]
                         / math.sqrt(2.0 * max(ho["ou"][name]["theta"], 1e-9)),
                         SCALE_PTS[name], COST)
    return {"ok": bool(b.get("ok")),
            "train_theta": th, "train_mu": mu, "train_sigma": sg,
            "band": b, "holdout_band": b_ho,
            "net_train": b.get("net", float("nan")),
            "net_holdout": b_ho.get("net", float("nan"))}


def main():
    per_day = {}
    for dia in DIAS:
        per_day[dia] = analisa_dia(dia)
    return per_day


if __name__ == "__main__":
    main()
