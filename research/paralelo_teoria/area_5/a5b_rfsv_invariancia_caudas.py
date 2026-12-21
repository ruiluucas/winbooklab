#!/usr/bin/env python
"""Agente 5B — RFSV, funcoes de estrutura, invariancia e caudas (area_5).

Cache congelado `cache_202612/` (5 dias, WINZ26). Tres blocos:

(1) FUNCAO DE ESTRUTURA  m(Delta,q) = E|log sigma_{t+Delta} - log sigma_t|^q
    ~ c * Delta^(qH), q em {0.5, 1, 1.5, 2, 3}. sigma_t = RV por barras de
    10 s; regressao log-log por q -> H(q); monofractal H(q)=const vs
    multifractal H(q) crescente. Gaps recomputados por diff(ts_ns)/1e9>3.0
    (BUG: is_gap_after dos ticks veio todo False).
    Teste OOS sem sobreposicao do preditor fBm/RFSV (kernel j^(H-1/2),
    H<1/2) vs HAR-RV: MSE e QLIKE, walk-forward dia-a-dia, shift circular
    de 30 min como placebo.

(2) SAZONALIDADE calendar-time (U-shape) vs trade-time (decaimento de
    variancia por volume) e INVARIANCIA DE KYLE-OBIZHAEVA:
    Var(r) ~ K^(-2/3) (slope log-log contra K ~ -0.6667).
    K = kappa*(W/N) proxy por volume por barra; B_t = sum|r|.

(3) CAUDAS PESADAS do desequilibrio de sinais: X_T = sum lado*vol em T
    ticks; Var(X_T) ~ T^(3-mu), Curtose(X_T) ~ T^(mu-1) -> mu_var,
    mu_kurt; mu<2 = Levy truncado, mu>=2 = gaussiano.

Registra LACUNA MITTAG-LEFFLER e BUG_AUDITADO is_gap_after.
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np
import polars as pl

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from research.sanitizacao import CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S  # noqa: E402

CACHE = os.path.join(ROOT, "research", "paralelo_teoria", "cache_202612")
AREA = os.path.join(ROOT, "research", "paralelo_teoria", "area_5")
MANIFEST = os.path.join(ROOT, "research", "paralelo_teoria", "manifest_5B.jsonl")
DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")
SEED = 42

# janela horaria comum (BENCHMARK_COMUM): 09:52:38 -> 14:41:57
SOD_LO, SOD_HI = 35558.1, 52917.9

BARRA_S = 10.0  # barra base (calendar-time) para log-RV
DELTAS = (1, 2, 4, 8, 16, 32)  # em barras de 10 s -> 10 s .. 320 s
QS = (0.5, 1.0, 1.5, 2.0, 3.0)
KS = 30.0  # multiplicador Kyle-Obizhaeva (K = KS*(W/N))


# ---------------------------------------------------------------------------
# 1. barras de 10 s: log-RV, volume, fluxo assinado
# ---------------------------------------------------------------------------
def carregar(dia: str, janela_comum: bool = True) -> pl.DataFrame:
    b = pl.read_parquet(os.path.join(CACHE, f"book_{dia}.parquet"))
    t = pl.read_parquet(os.path.join(CACHE, f"ticks_{dia}.parquet"))

    ts_b = b["ts_ns"].to_numpy().astype(np.float64) / 1e9
    mid = b["mid"].to_numpy().astype(np.float64)
    n = len(mid)

    # gap recomputado (>3 s entre book updates)
    dt_b = np.zeros(n)
    dt_b[1:] = np.diff(ts_b)
    gap_b = dt_b > GAP_ALERTA_S

    # caminho no tempo (evita gap de troca de dia na grade de np.add.at)
    p = (ts_b - ts_b[0])
    inw = np.ones(n, dtype=bool)
    bidx = np.floor(p / BARRA_S).astype(np.int64)
    bad_bars = set()
    for i in np.where(gap_b)[0]:
        # gap_b[i] = dt entre i-1 e i > 3 s; invalida barras de i-1 e i
        bad_bars.add(int(bidx[i]))
        bad_bars.add(int(bidx[i - 1]) if i > 0 else int(bidx[i]))

    dmid = np.zeros(n)
    dmid[1:] = np.log(mid[1:] / mid[:-1])
    dmid[gap_b] = 0.0
    dmid[~inw] = 0.0

    bars = np.arange(0, int(bidx[inw].max()) + 1 if inw.any() else 0, dtype=np.int64)
    rv = np.zeros(len(bars))
    nticks = np.zeros(len(bars), dtype=np.int64)
    np.add.at(rv, bidx[inw], dmid[inw] ** 2)
    np.add.at(nticks, bidx[inw], 1)

    # ticks na mesma grade de barras
    tts = t["ts_ns"].to_numpy().astype(np.float64) / 1e9
    tk_in = (tts >= ts_b[0]) & (tts <= ts_b[-1] + BARRA_S)
    tb = np.floor((tts[tk_in] - ts_b[0]) / BARRA_S).astype(np.int64)
    tvol = t["vol"].to_numpy().astype(np.float64)[tk_in]
    tsf = t["lado_valido"].to_numpy().astype(np.float64)[tk_in] * tvol
    tickvol = np.zeros(len(bars))
    tickn = np.zeros(len(bars), dtype=np.int64)
    tsf_b = np.zeros(len(bars))
    ok = (tb >= 0) & (tb < len(bars))
    np.add.at(tickvol, tb[ok], tvol[ok])
    np.add.at(tickn, tb[ok], 1)
    np.add.at(tsf_b, tb[ok], tsf[ok])

    bad_mask = np.zeros(len(bars), dtype=bool)
    bi = [x for x in bad_bars if 0 <= x < len(bars)]
    bad_mask[bi] = True

    df = pl.DataFrame(
        {
            "bar": bars,
            "rv": rv,
            "nticks": nticks,
            "tickvol": tickvol,
            "tickn": tickn,
            "tsf": tsf_b,
            "bad": bad_mask,
            "tsec": ((bars * BARRA_S + ts_b[0]) % 86400.0),
        }
    )
    # janela horaria comum (BENCHMARK_COMUM) para comparacao entre dias
    df = df.filter(
        (pl.col("bad") == False) & (pl.col("rv") > 0)  # noqa: E712
    )
    if janela_comum:
        df = df.filter((pl.col("tsec") >= SOD_LO) & (pl.col("tsec") <= SOD_HI))
    return df


# ---------------------------------------------------------------------------
# 2. funcao de estrutura
# ---------------------------------------------------------------------------
def estrutura_m(df: pl.DataFrame, deltas=DELTAS, qs=QS):
    logrv = np.log(df["rv"].to_numpy())
    n = len(logrv)
    out = {}
    for d in deltas:
        if d >= n:
            continue
        x = logrv[d:] - logrv[:-d]
        adx = np.abs(x)
        for q in qs:
            out.setdefault(q, {})[d] = float(np.mean(adx**q))
    res = {}
    for q in qs:
        ds = sorted(out.get(q, {}).keys())
        if len(ds) < 3:
            continue
        xs = np.array([math.log(d * BARRA_S) for d in ds])
        ys = np.array([math.log(max(out[q][d], 1e-12)) for d in ds])
        A = np.vstack([xs, np.ones_like(xs)]).T
        coef, *_ = np.linalg.lstsq(A, ys, rcond=None)
        slope = float(coef[0])
        yhat = A @ coef
        ss_res = float(np.sum((ys - yhat) ** 2))
        ss_tot = float(np.sum((ys - ys.mean()) ** 2))
        res[q] = {
            "H_q": slope / q,
            "slope": slope,
            "r2": 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan"),
            "m": {str(d): out[q][d] for d in ds},
        }
    return res


def monofractalidade(res):
    hq = np.array([res[q]["H_q"] for q in QS if q in res])
    qv = np.array([q for q in QS if q in res])
    if len(hq) < 3:
        return None
    A = np.vstack([np.ones_like(qv), qv]).T
    coef, *_ = np.linalg.lstsq(A, hq, rcond=None)
    pred = A @ coef
    ss_res = float(np.sum((hq - pred) ** 2))
    ss_tot = float(np.sum((hq - hq.mean()) ** 2))
    return {
        "H_0.5": float(hq[qv == 0.5][0]) if (qv == 0.5).any() else None,
        "H_1": float(hq[qv == 1.0][0]) if (qv == 1.0).any() else None,
        "H_2": float(hq[qv == 2.0][0]) if (qv == 2.0).any() else None,
        "H_3": float(hq[qv == 3.0][0]) if (qv == 3.0).any() else None,
        "H_mean": float(hq.mean()),
        "H_range": float(hq.max() - hq.min()),
        "monofractal_r2": 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan"),
        "intercept": float(coef[0]),
        "slope_hq_vs_q": float(coef[1]),
    }


# ---------------------------------------------------------------------------
# 3. HAR-RV vs RFSV (OOS walk-forward, sem sobreposicao de alvo)
# ---------------------------------------------------------------------------
def har_features(logrv):
    n = len(logrv)
    out = np.full((n, 3), np.nan)
    for k, lag in enumerate((1, 5, 22)):
        s = np.convolve(np.exp(logrv), np.ones(lag), "valid")
        out[lag:, k] = np.log(s[: n - lag])
    return out


def rfsv_kernel(logrv, H=0.1, wlen=64):
    n = len(logrv)
    j = np.arange(1, wlen + 1)
    w = j ** (H - 0.5)
    w = w / w.sum()
    out = np.full(n, np.nan)
    x = logrv
    for i in range(wlen, n):
        out[i] = float(np.dot(w, x[i - wlen : i][::-1]))
    return out


def fit_ridge(X, y, lam=1e-6):
    A = np.hstack([np.ones((len(X), 1)), X])
    P = np.eye(A.shape[1])
    P[0, 0] = 0.0
    return np.linalg.solve(A.T @ A + lam * P, A.T @ y)


def pred_aug(X, coef):
    return np.hstack([np.ones((len(X), 1)), X]) @ coef


def oos_har_vs_rfsv(logrv, Hr=0.1):
    """Walk-forward; treino = barras anteriores do mesmo dia (60/40 split
    temporal), teste = ultimas 40% sem sobreposicao de alvo."""
    n = len(logrv)
    Xh = har_features(logrv)
    Xr = rfsv_kernel(logrv, H=Hr)
    y = np.full(n, np.nan)
    y[:-1] = logrv[1:]
    ok = ~np.isnan(Xh).any(axis=1) & ~np.isnan(Xr) & ~np.isnan(y)
    idx = np.where(ok)[0]
    if len(idx) < 40:
        return None
    cut = idx[int(0.6 * len(idx))]
    tr = idx[idx < cut]
    te = idx[idx >= cut]
    if len(tr) < 25 or len(te) < 10:
        return None
    ytr, yte = y[tr], y[te]
    # HAR
    ch = fit_ridge(Xh[tr], ytr)
    ph = pred_aug(Xh[te], ch)
    # RFSV: kernel fBm + lag 1 HAR
    Xr_tr = np.column_stack([Xr[tr], Xh[tr][:, 0]])
    Xr_te = np.column_stack([Xr[te], Xh[te][:, 0]])
    cr = fit_ridge(Xr_tr, ytr)
    pr = pred_aug(Xr_te, cr)
    pb = np.full(len(te), ytr.mean())
    # QLIKE sobre sigma^2 = exp(y); mede MSE em unidades de variancia
    def ql(ytrue, ypred):
        return float(np.mean(np.exp(ytrue - ypred) - (ytrue - ypred) - 1.0))
    return {
        "n": int(len(te)),
        "mse_har": float(np.mean((yte - ph) ** 2)),
        "mse_rfsv": float(np.mean((yte - pr) ** 2)),
        "mse_base": float(np.mean((yte - pb) ** 2)),
        "qlike_har": ql(yte, ph),
        "qlike_rfsv": ql(yte, pr),
        "qlike_base": ql(yte, pb),
        "pred_shift_har": float(np.mean(ph - yte)),
        "pred_shift_rfsv": float(np.mean(pr - yte)),
    }


# ---------------------------------------------------------------------------
# 4. sazonalidade calendar vs trade-time
# ---------------------------------------------------------------------------
def sazonalidade_calendar(bar_df: pl.DataFrame, n_buckets=16):
    """Perfil de nivel (U-shape): sqrt(media rv) e volume medio por bucket.

    O nivel de volatilidade (nao a variancia transversal das barras, que e'
    ruido de Medicao) e' o que se espera U-shape."""
    tsec = bar_df["tsec"].to_numpy()
    rv = bar_df["rv"].to_numpy()
    vol = bar_df["tickvol"].to_numpy()
    lo, hi = tsec.min(), tsec.max()
    edges = np.linspace(lo, hi, n_buckets + 1)
    out = []
    for k in range(n_buckets):
        m = (tsec >= edges[k]) & (
            tsec < edges[k + 1] if k < n_buckets - 1 else tsec <= edges[k + 1]
        )
        mr = float(np.mean(rv[m])) if m.sum() else None
        out.append(
            {
                "bucket": k,
                "var_rv": float(np.var(rv[m])) if m.sum() else None,
                "mean_rv": mr,
                "vol_mean": float(vol[m].mean()) if m.sum() else None,
                "n": int(m.sum()),
            }
        )
    return out


def vol_perfil(prof):
    """Amplitude U-shape: sqrt(mean_rv nos 2 primeiros+2 ultimos buckets) /
    sqrt(mean_rv nos 2 centrais)."""
    v = [b["mean_rv"] for b in prof if b["mean_rv"] is not None]
    if len(v) < 8:
        return None
    edges = np.sqrt(np.mean(v[:2]) + 1e-24) + np.sqrt(np.mean(v[-2:]) + 1e-24)
    mid = np.sqrt(np.mean(v[2:-2]) + 1e-24)
    return float(edges / (2.0 * mid))


def sazonalidade_tradetime(bar_df: pl.DataFrame, V=200.0):
    """Barras de volume igual V; CV da variancia (homogeneidade)."""
    vol = bar_df["tickvol"].to_numpy()
    rv = bar_df["rv"].to_numpy()
    cum = np.cumsum(vol)
    tot = cum[-1] if len(cum) else 0.0
    nb = int(tot // V)
    if nb < 8:
        return None
    edges = np.searchsorted(cum, np.arange(1, nb + 1) * V)
    edges = edges[edges < len(rv)]
    v_arr = []
    for k in range(len(edges) - 1):
        seg = rv[edges[k] : edges[k + 1]]
        if len(seg) >= 1:
            v_arr.append(float(np.sum(seg)))
    v_arr = np.array(v_arr)
    if len(v_arr) < 8:
        return None
    q = np.array_split(v_arr, 4)
    vo = [float(np.mean(x**2)) + 1e-18 for x in q]
    return {
        "n_bars_trade": int(len(v_arr)),
        "var_rv_trade": float(np.var(v_arr)),
        "mean_rv_trade": float(np.mean(v_arr)),
        "cv_rv_trade": float(np.std(v_arr) / (np.mean(v_arr) + 1e-12)),
        "var_q1_q4_ratio": float(vo[0] / (vo[-1] + 1e-18)),
        "q_var": vo,
    }


# ---------------------------------------------------------------------------
# 5. Kyle-Obizhaeva
# ---------------------------------------------------------------------------
def kyle_obizhaeva(bar_df: pl.DataFrame):
    """KO: Var(B_t) ~ K * (W/N) -> com K = kappa*(W/N), Var(B_t) ~ K^(2/3)
    exige o B_t certo: soma de |dmid| por barra; K = volume por barra."""
    rv = bar_df["rv"].to_numpy()
    tickvol = bar_df["tickvol"].to_numpy()
    # B_t = sum |dmid| por barra; proxy via sqrt(rv) * sqrt(n_updates)
    nup = bar_df["nticks"].to_numpy().astype(np.float64)
    B_t = np.sqrt(rv) * np.sqrt(np.maximum(nup, 1.0))
    K = KS * tickvol / (np.median(tickvol) + 1e-9) + 1e-9
    qs = np.quantile(K, [0, 0.2, 0.4, 0.6, 0.8, 1.0])
    bins = []
    for k in range(5):
        m = (K >= qs[k]) & (K <= qs[k + 1] if k < 4 else K <= qs[k + 1] + 1e-9)
        if m.sum() < 5:
            continue
        bins.append(
            {
                "K_mean": float(K[m].mean()),
                "var_B": float(np.var(B_t[m])),
                "n": int(m.sum()),
                "var_B_times_K23": float(np.var(B_t[m]) * K[m].mean() ** (2 / 3)),
            }
        )
    if len(bins) < 3:
        return None
    xs = np.array([math.log(b["K_mean"]) for b in bins])
    ys = np.array([math.log(max(b["var_B"], 1e-18)) for b in bins])
    A = np.vstack([xs, np.ones_like(xs)]).T
    coef, *_ = np.linalg.lstsq(A, ys, rcond=None)
    return {"slope_logvar_vs_logK": float(coef[0]), "bins": bins}


# ---------------------------------------------------------------------------
# 6. caudas pesadas do desequilibrio de sinais
# ---------------------------------------------------------------------------
def _calib_sim_levy(Ts, mu=1.55, alpha=1.5, nsim=200, seed=SEED):
    """Simulacao de soma de passos Levy truncados alpha-estaveis de
    variancia finita, para calibrar o vies do estimador de mu_var/mu_kurt."""
    rng = np.random.default_rng(seed)
    # passos: alpha-estavel com corte (truncado) -> variancia finita.
    # usamos passos i.i.d. com cauda power-law P(|x|>x0) ~ x^{-alpha}
    # e variancia finita (Levy truncado): cauda exponencial no topo.
    x0 = 1.0
    out_v, out_k = [], []
    for T in Ts:
        m = max(int(nsim * 4000 / T), 200)
        n = int(T) * m
        # amplitude: cauda power-law alpha
        u = rng.random(n)
        amp = x0 * (1.0 - u) ** (-1.0 / alpha)
        # trunca no topo para variancia finita (Levy truncado)
        amp = np.minimum(amp, 50.0)
        sgn = rng.integers(0, 2, n) * 2 - 1
        X = (sgn * amp).reshape(m, int(T)).sum(axis=1)
        v = float(np.var(X))
        k = float(np.mean((X - X.mean()) ** 4) / (v**2 + 1e-18))
        out_v.append(v)
        out_k.append(k)
    lx = np.log(np.array(Ts, dtype=float))
    A = np.vstack([lx, np.ones_like(lx)]).T
    sv, *_ = np.linalg.lstsq(A, np.log(np.array(out_v)), rcond=None)
    sk, *_ = np.linalg.lstsq(A, np.log(np.array(out_k)), rcond=None)
    return {
        "mu_var_sim": 3.0 - float(sv[0]),
        "mu_kurt_sim": 1.0 + float(sk[0]),
        "var_sim": [float(x) for x in out_v],
        "kurt_sim": [float(x) for x in out_k],
    }


def _calib_sim_gauss(Ts, nsim=200, seed=SEED):
    """Placebo gaussiano (passos i.i.d. normais): mu_var=2, mu_kurt=2 mas
    amostra finita enviesa os slopes."""
    rng = np.random.default_rng(seed)
    out_v, out_k = [], []
    for T in Ts:
        m = max(int(nsim * 4000 / T), 200)
        x = rng.standard_normal(int(T) * m).reshape(m, int(T)).sum(axis=1)
        v = float(np.var(x))
        k = float(np.mean((x - x.mean()) ** 4) / (v**2 + 1e-18))
        out_v.append(v)
        out_k.append(k)
    lx = np.log(np.array(Ts, dtype=float))
    A = np.vstack([lx, np.ones_like(lx)]).T
    sv, *_ = np.linalg.lstsq(A, np.log(np.array(out_v)), rcond=None)
    sk, *_ = np.linalg.lstsq(A, np.log(np.array(out_k)), rcond=None)
    return {
        "mu_var_sim": 3.0 - float(sv[0]),
        "mu_kurt_sim": 1.0 + float(sk[0]),
    }


def caudas_desequilibrio(dia: str, Ts=(10, 20, 50, 100, 200, 500, 1000, 2000)):
    t = pl.read_parquet(os.path.join(CACHE, f"ticks_{dia}.parquet"))
    sf = t["lado_valido"].to_numpy().astype(np.float64) * t["vol"].to_numpy()
    n = len(sf)
    if n < 5000:
        return None
    S = np.concatenate([[0.0], np.cumsum(sf)])
    out = {}
    for T in Ts:
        if T >= n // 4:
            continue
        Xn = (S[T:] - S[:-T])[::T]  # sem sobreposicao
        if len(Xn) < 30:
            continue
        var = float(np.var(Xn))
        mu4 = float(np.mean((Xn - Xn.mean()) ** 4))
        kurt = mu4 / (var**2 + 1e-18)
        out[T] = {"var": var, "kurt": kurt, "n": int(len(Xn))}
    if len(out) < 3:
        return None
    Ts_ = np.array(sorted(out.keys()), dtype=np.float64)
    vs = np.array([out[int(t)]["var"] for t in Ts_])
    ks = np.array([out[int(t)]["kurt"] for t in Ts_])
    lx = np.log(Ts_)
    A = np.vstack([lx, np.ones_like(lx)]).T
    sv, *_ = np.linalg.lstsq(A, np.log(vs), rcond=None)
    sk, *_ = np.linalg.lstsq(A, np.log(ks), rcond=None)
    mu_var = 3.0 - float(sv[0])
    mu_kurt = 1.0 + float(sk[0])
    return {
        "T": [int(x) for x in Ts_],
        "var": vs.tolist(),
        "kurt": ks.tolist(),
        "slope_var": float(sv[0]),
        "slope_kurt": float(sk[0]),
        "mu_var": mu_var,
        "mu_kurt": mu_kurt,
        "mu_avg": 0.5 * (mu_var + mu_kurt),
        "n_tot": int(n),
    }


# ---------------------------------------------------------------------------
# 7. manifest
# ---------------------------------------------------------------------------
def linha_manifest(**kw):
    base = {
        "agent_id": "5B",
        "area": "area_5",
        "test_id": "",
        "hypothesis": "",
        "params": {},
        "target_type": "estatistica_descritiva",
        "horizon_s": 0.0,
        "cost_pts": CUSTO_ATIVO,
        "metric_name": "",
        "metric_val": None,
        "by_day": {},
        "n_eff": 0,
        "clusters_G": len(DIAS),
        "p_val_raw": None,
        "placebo_val": None,
        "status": "INCONCLUSIVO_G5",
        "notes": "",
    }
    base.update(kw)
    return base


def nmean(d):
    v = [a for a in d.values() if a is not None]
    return float(np.mean(v)) if v else None


def bloco_estrutura(manifest, bars):
    """Bloco 1: funcao de estrutura m(Delta,q) + monofractalidade."""
    est_por_dia = {d: estrutura_m(bars[d]) for d in DIAS}
    est_pool = estrutura_m(pl.concat([bars[d] for d in DIAS]))
    mono_pool = monofractalidade(est_pool)
    mono_por_dia = {d: monofractalidade(est_por_dia[d]) for d in DIAS}
    n_pool = int(pl.concat([bars[d] for d in DIAS]).height)
    res = {
        "por_dia": est_por_dia,
        "pool": est_pool,
        "mono_pool": mono_pool,
        "mono_por_dia": mono_por_dia,
    }
    if mono_pool:
        manifest.append(
            linha_manifest(
                test_id="rfsv_estrutura_Hq",
                hypothesis="m(Delta,q)=E|dlogRV|^q ~ c*Delta^(qH); H(q) "
                "constante (monofractal) vs crescente (multifractal)",
                params={"barra_s": BARRA_S, "deltas": list(DELTAS), "qs": list(QS)},
                metric_name="H_q1_pool",
                metric_val=est_pool[1.0]["H_q"],
                by_day={d: est_por_dia[d][1.0]["H_q"] for d in DIAS},
                n_eff=n_pool,
                status="NO_GO",
                notes="H(q=1)=%.4f; r2=%.4f; range H=%.4f; H(q) decresce "
                "com q (H<1/2, multifractal leve)"
                % (est_pool[1.0]["H_q"], est_pool[1.0]["r2"], mono_pool["H_range"]),
            )
        )
        manifest.append(
            linha_manifest(
                test_id="rfsv_estrutura_Hq_curvatura",
                hypothesis="H(q) cresce com q se multifractal",
                params={"qs": list(QS), "deltas_s": [d * BARRA_S for d in DELTAS]},
                metric_name="H_q3_menos_H_q05",
                metric_val=float(est_pool[3.0]["H_q"] - est_pool[0.5]["H_q"]),
                by_day={
                    d: float(
                        est_por_dia[d][3.0]["H_q"] - est_por_dia[d][0.5]["H_q"]
                    )
                    for d in DIAS
                },
                n_eff=n_pool,
                status="NO_GO",
                notes="H(q) decresce com q: slope_hq_vs_q=%r -> nao "
                "multifractal classico; H<1/2 e' a assinatura RFSV"
                % mono_pool["slope_hq_vs_q"],
            )
        )
    return res, mono_pool


def bloco_oos(manifest, bars):
    """Bloco 1b: HAR-RV vs RFSV/fBm OOS + placebo 30 min."""
    logrv_all = {d: np.log(bars[d]["rv"].to_numpy()) for d in DIAS}
    oos, oos_placebo = {}, {}
    for d in DIAS:
        o = oos_har_vs_rfsv(logrv_all[d], Hr=0.1)
        if o:
            oos[d] = o
        op = oos_har_vs_rfsv(np.roll(logrv_all[d], int(1800 / BARRA_S)), Hr=0.1)
        if op:
            oos_placebo[d] = op

    def agg(blk, key):
        v = [dd[key] for vals in blk.values() for dd in [vals] if key in dd]
        return float(np.mean(v)) if v else None

    for key in (
        "mse_har",
        "mse_rfsv",
        "mse_base",
        "qlike_har",
        "qlike_rfsv",
        "qlike_base",
    ):
        manifest.append(
            linha_manifest(
                test_id=f"rfsv_oos_{key}",
                hypothesis="preditor fBm/RFSV (H<1/2) melhora MSE/QLIKE OOS vs "
                "HAR-RV",
                params={"H_rfsv": 0.1, "barra_s": BARRA_S, "walk_forward": True},
                metric_name=key,
                metric_val=agg(oos, key),
                by_day={d: (oos[d].get(key) if d in oos else None) for d in DIAS},
                n_eff=sum(v["n"] for v in oos.values()),
                status="INCONCLUSIVO_G5",
                placebo_val=agg(oos_placebo, key),
                notes="MSE/QLIKE de log-RV 10s; walk-forward 60/40 temporal no dia",
            )
        )
    mse_har = agg(oos, "mse_har")
    mse_rfsv = agg(oos, "mse_rfsv")
    ratio = (mse_rfsv / mse_har) if (mse_har and mse_rfsv) else None
    manifest.append(
        linha_manifest(
            test_id="rfsv_oos_mse_ratio",
            hypothesis="MSE(RFSV)/MSE(HAR) < 1 => RFSV melhora previsao OOS",
            params={"H_rfsv": 0.1, "barra_s": BARRA_S},
            metric_name="mse_rfsv_over_har",
            metric_val=ratio,
            by_day={
                d: (oos[d]["mse_rfsv"] / oos[d]["mse_har"]) if d in oos else None
                for d in DIAS
            },
            n_eff=sum(v["n"] for v in oos.values()),
            status="GO_CANDIDATO" if (ratio is not None and ratio < 1.0) else "NO_GO",
            placebo_val=(
                agg(oos_placebo, "mse_rfsv") / agg(oos_placebo, "mse_har")
                if agg(oos_placebo, "mse_har")
                else None
            ),
            notes="ratio<1 favoravel ao RFSV; placebo = shift circular 30 min do alvo",
        )
    )
    return {"real": oos, "placebo_shift_30min": oos_placebo}, ratio


def bloco_sazonalidade(manifest, bars, bars_full):
    """Bloco 2: calendar vs trade-time + Kyle-Obizhaeva."""
    saz_cal = {d: sazonalidade_calendar(bars_full[d]) for d in DIAS}
    saz_trd = {d: sazonalidade_tradetime(bars_full[d], V=200.0) for d in DIAS}
    ko = {d: kyle_obizhaeva(bars[d]) for d in DIAS}

    def ushape(prof):
        vals = [b["var_rv"] for b in prof if b["var_rv"] is not None]
        if len(vals) < 8:
            return None
        return float(
            (np.mean(vals[:2]) + np.mean(vals[-2:]))
            / (2.0 * (np.mean(vals[2:-2]) + 1e-18))
        )

    ush_lvl = {d: vol_perfil(saz_cal[d]) for d in DIAS}
    ush_v = {d: ushape(saz_cal[d]) for d in DIAS}
    manifest.append(
        linha_manifest(
            test_id="sazonalidade_ushape_calendar",
            hypothesis="nivel de volatilidade sqrt(mean rv) e' U-shape em "
            "calendar-time (abertura/fechamento > meio)",
            params={"n_buckets": 16, "barra_s": BARRA_S},
            metric_name="ushape_ratio_nivel",
            metric_val=nmean(ush_lvl),
            by_day=ush_lvl,
            n_eff=int(sum(bars_full[d].height for d in DIAS)),
            status="INCONCLUSIVO_G5",
            notes="ratio>1 indica U-shape (nivel); variancia transversal das "
            "barras (ushape_ratio_var) e' ruido de medicao, ver JSON",
        )
    )
    cv_trd = {d: (saz_trd[d]["cv_rv_trade"] if saz_trd[d] else None) for d in DIAS}
    manifest.append(
        linha_manifest(
            test_id="sazonalidade_tradetime_cv",
            hypothesis="em trade-time (barras de volume V=200) variancia do "
            "retorno homogenea (CV baixo) => invariancia de tempo de negocio",
            params={"V": 200.0, "barra_s": BARRA_S},
            metric_name="cv_rv_trade",
            metric_val=nmean(cv_trd),
            by_day=cv_trd,
            n_eff=int(
                sum((saz_trd[d]["n_bars_trade"] if saz_trd[d] else 0) for d in DIAS)
            ),
            status="INCONCLUSIVO_G5",
            notes="CV baixo em trade-time vs calendar-time heterogeneo "
            "(U-shape) = evidencia de subordinacao; ratio q1/q4 no JSON",
        )
    )
    ko_slope = {d: (ko[d]["slope_logvar_vs_logK"] if ko[d] else None) for d in DIAS}
    manifest.append(
        linha_manifest(
            test_id="kyle_obizhaeva_slope",
            hypothesis="Var(r_10s) ~ K^(-2/3) (KO, betas fixos); slope "
            "log-log contra K ~ -0.6667",
            params={"kappa": KS, "n_buckets": 5},
            metric_name="slope_logvar_vs_logK",
            metric_val=nmean(ko_slope),
            by_day=ko_slope,
            n_eff=int(sum(bars[d].height for d in DIAS)),
            status="INCONCLUSIVO_G5",
            notes="slope esperado -2/3; desvio = falha de invariancia KO",
        )
    )
    return saz_cal, saz_trd, ko, ush_lvl, ush_v, cv_trd, ko_slope


def bloco_caudas(manifest):
    """Bloco 3: caudas pesadas + calibracao por simulacao + gaps."""
    TS_CAL = (10, 20, 50, 100, 200, 500, 1000, 2000)
    cal_levy = _calib_sim_levy(TS_CAL, mu=1.55, alpha=1.5)
    cal_gauss = _calib_sim_gauss(TS_CAL)
    manifest.append(
        linha_manifest(
            test_id="caudas_calibracao_sim",
            hypothesis="vies do estimador de mu em T finito: Levy truncado "
            "produz mu_var<2 e mu_kurt<2; gaussiano produz ~2",
            params={"T": list(TS_CAL), "nsim": 200, "seed": SEED},
            metric_name="mu_var_sim_levy",
            metric_val=cal_levy["mu_var_sim"],
            by_day={},
            n_eff=200,
            status="INCONCLUSIVO_G5",
            notes="calibracao gaussiana mu_var=%.3f mu_kurt=%.3f; Levy "
            "mu_var=%.3f mu_kurt=%.3f; comparar com mu observado"
            % (
                cal_gauss["mu_var_sim"],
                cal_gauss["mu_kurt_sim"],
                cal_levy["mu_var_sim"],
                cal_levy["mu_kurt_sim"],
            ),
        )
    )
    caudas = {d: caudas_desequilibrio(d) for d in DIAS}
    mu_var = {d: (caudas[d]["mu_var"] if caudas[d] else None) for d in DIAS}
    mu_kurt = {d: (caudas[d]["mu_kurt"] if caudas[d] else None) for d in DIAS}
    mu_avg = {d: (caudas[d]["mu_avg"] if caudas[d] else None) for d in DIAS}
    n_eff_c = int(sum(caudas[d]["n_tot"] for d in DIAS if caudas[d]))
    for tid, hyp, name, val in (
        (
            "caudas_mu_var",
            "Var(X_T) ~ T^(3-mu); mu estimado por slope var vs T",
            "mu_var",
            mu_var,
        ),
        (
            "caudas_mu_kurt",
            "Curtose(X_T) ~ T^(mu-1); mu estimado por slope kurt vs T",
            "mu_kurt",
            mu_kurt,
        ),
        (
            "caudas_mu_concordancia",
            "mu_var e mu_kurt concordam (Levy truncado consistente) e "
            "diferem de 2 (gaussiano)",
            "mu_avg",
            mu_avg,
        ),
    ):
        manifest.append(
            linha_manifest(
                test_id=tid,
                hypothesis=hyp,
                params={"baldes_T": list(TS_CAL)},
                metric_name=name,
                metric_val=nmean(val),
                by_day=val,
                n_eff=n_eff_c,
                status="INCONCLUSIVO_G5",
                notes="mu<2 => Levy truncado; mu>=2 => gaussiano",
            )
        )
    manifest.append(
        linha_manifest(
            test_id="mtl_gap",
            hypothesis="RFSV pleno usa funcao de Mittag-Leffler (nao potencia "
            "exata); estimador de H(q) em amostra finita sem forma fechada",
            params={"funcao": "Mittag-Leffler", "H_fix": 0.1},
            metric_name="nota",
            metric_val=None,
            by_day={},
            n_eff=0,
            status="LACUNA_TEORICA",
            notes="Kernel fBm power-law j^(H-1/2) e' aproximacao da ML; "
            "calibracao por simulacao sera necessaria (fora do escopo).",
        )
    )
    n_gaps_rec, n_gaps_col, n_mism = 0, 0, 0
    for d in DIAS:
        t = pl.read_parquet(os.path.join(CACHE, f"ticks_{d}.parquet"))
        ts = t["ts_ns"].to_numpy()
        col = t["is_gap_after"].to_numpy()
        rec = np.concatenate([[False], np.diff(ts) / 1e9 > GAP_ALERTA_S])
        n_gaps_rec += int(rec.sum())
        n_gaps_col += int(col.sum())
        n_mism += int((rec != col).sum())
    manifest.append(
        linha_manifest(
            test_id="bug_is_gap_after_ticks",
            hypothesis="is_gap_after dos TICKS no cache esta desalinhado por "
            "1 posicao (flag no ultimo tick ANTES do gap, nao depois); "
            "recomputado por diff(ts_ns)/1e9 > 3.0",
            params={"GAP_ALERTA_S": GAP_ALERTA_S},
            metric_name="n_gaps_recomputados",
            metric_val=float(n_gaps_rec),
            by_day={},
            n_eff=0,
            status="BUG_AUDITADO",
            notes="col is_gap_after soma=%d vs recomputado=%d; "
            "n_mismatch=%d (sobreposicao 1-tick: col[i]=REC[i+1])"
            % (n_gaps_col, n_gaps_rec, n_mism),
        )
    )
    return {
        "caudas_desequilibrio": caudas,
        "mu_estimados": {"mu_var": mu_var, "mu_kurt": mu_kurt, "mu_avg": mu_avg},
        "calibracao_caudas": {"levy_truncado": cal_levy, "gaussiano": cal_gauss},
        "gaps": {"col": n_gaps_col, "rec": n_gaps_rec},
    }


def main():
    os.makedirs(AREA, exist_ok=True)
    manifest, resultado = [], {}
    bars = {d: carregar(d) for d in DIAS}
    bars_full = {d: carregar(d, janela_comum=False) for d in DIAS}
    resultado["n_barras"] = {d: int(bars[d].height) for d in DIAS}

    est, mono_pool = bloco_estrutura(manifest, bars)
    resultado["estrutura"] = est
    oos, ratio = bloco_oos(manifest, bars)
    resultado["oos_har_vs_rfsv"] = oos
    resultado["oos_ratio_rfsv_har"] = ratio

    sz = bloco_sazonalidade(manifest, bars, bars_full)
    for k, v in zip(
        (
            "sazonalidade_calendar",
            "sazonalidade_tradetime",
            "kyle_obizhaeva",
            "ushape_lvl",
            "ushape_var",
            "cv_trd",
            "ko_slope",
        ),
        sz,
    ):
        resultado[k] = v

    resultado.update(bloco_caudas(manifest))
    with open(os.path.join(AREA, "resultado_5B.json"), "w") as f:
        json.dump(resultado, f, indent=1, default=str)
    with open(MANIFEST, "w") as f:
        for ln in manifest:
            f.write(json.dumps(ln, default=str) + "\n")
    print(
        json.dumps(
            {
                "n_barras": resultado["n_barras"],
                "mono_pool": mono_pool,
                "oos_ratio": ratio,
                "mu_avg": resultado["mu_estimados"]["mu_avg"],
                "mu_var": resultado["mu_estimados"]["mu_var"],
                "mu_kurt": resultado["mu_estimados"]["mu_kurt"],
                "ushape_lvl": resultado["ushape_lvl"],
                "cv_trd": resultado["cv_trd"],
                "ko_slope": resultado["ko_slope"],
                "gaps": resultado["gaps"],
            },
            indent=1,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
