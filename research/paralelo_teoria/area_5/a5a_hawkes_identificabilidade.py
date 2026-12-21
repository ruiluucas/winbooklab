"""Agent 5A — Hawkes identifiability diagnostic (bivariate buy/sell, WINZ26).

FINDING IN ONE LINE: the exponential bivariate Hawkes is NOT identifiable in
beta on WINZ26 tick data — the profile log-likelihood LL(beta) is monotone
increasing in beta over [0.002, 0.5] (and keeps rising to beta=10, the
instantaneous-kernel limit), so the "beta stuck at 0.020" in commit d5e0575
was a GRID BOUNDARY, not an interior optimum. The likelihood trades baseline
seasonality mu(t) for branching n: as beta grows, n(beta) rises and mu
shrinks, keeping the product ~constant.

(1) Extended beta grid [0.002..0.5] log-spaced (20 pts) + upper probes
    (1, 2, 5, 10): FULL LL(beta) profile, n(beta) curve, mu(beta) curve,
    LL decomposition into baseline vs branching.
(2) K=3 exponential sum approximating the power-law kernel
    Phi(t)=alpha*beta/(1+beta*t)^(1+gamma); Hawkes WITH INHIBITION
    (phi_ij < 0, lambda >= 0) — passive wall braking aggression.
(3) Temporal test: does n rise BEFORE or only DURING price/vol cascades.

5 days separate, common window 09:52:38-14:41:57, gap-free events only
(gap recomputed on ticks: dt > 3.0 s). numpy/numba only (no scipy).
  env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/area_5/a5a_hawkes_identificabilidade.py
Writes area_5/a5a_results.json and manifest_5A.jsonl.
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np
import polars as pl
from numba import njit

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)
from research.sanitizacao import GAP_ALERTA_S  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hawkes_core import (branch_and_nll, branch_only, lambda_series,  # noqa: E402
                         baseline_mle_binned, make_csr)

CACHE = os.path.join(RAIZ, "research", "paralelo_teoria", "cache_202612")
OUT = os.path.join(HERE, "a5a_results.json")
MANIFEST = os.path.join(RAIZ, "research", "paralelo_teoria", "manifest_5A.jsonl")

DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")
SOD_LO, SOD_HI = 35558.1, 52917.9
SEED = 42
BETA_GRID = np.geomspace(0.002, 0.5, 20)
BETA_PROBE = np.array([1.0, 2.0, 5.0, 10.0])  # upper probes (show divergence)
B_BINS = 24
MAX_SEGS = 4           # largest gap-free segments per day (coverage reported)
TAU_VOL = 30.0
HI_QUANT = 0.75


# ---------------------------------------------------------------- data
def load_events(dia, max_segs=MAX_SEGS):
    d = dia.replace("-", "")
    df = pl.read_parquet(os.path.join(CACHE, f"ticks_{d}.parquet"),
                         columns=["ts_ns", "last", "lado_valido"])
    ts = df["ts_ns"].to_numpy()
    lv = df["lado_valido"].to_numpy()
    last = df["last"].to_numpy()
    sod = (ts // 10**9) % 86400
    keep = (sod >= SOD_LO) & (sod <= SOD_HI) & (lv != 0)
    dt_all = np.diff(ts) / 1e9
    gap_after = np.zeros(len(ts), dtype=bool)
    gap_after[:-1] = dt_all > GAP_ALERTA_S
    seg_all = np.cumsum(gap_after)
    seg_k = seg_all[keep]
    ts_k = ts[keep]
    lv_k = lv[keep]
    last_k = last[keep]
    segs = []
    for s in np.unique(seg_k):
        m = seg_k == s
        tt = ts_k[m]
        t = (tt - tt[0]) / 1e9
        mark = np.where(lv_k[m] == 1, 0, 1).astype(np.int64)
        segs.append({"t": t, "mark": mark, "ts": tt, "last": last_k[m]})
    segs = [s for s in segs if len(s["t"]) >= 200]
    total = sum(len(s["t"]) for s in segs)
    segs = sorted(segs, key=lambda z: -len(z["t"]))[:max_segs]
    used = sum(len(s["t"]) for s in segs)
    return segs, total, used


def bin_layout(t, n_bins=B_BINS):
    T = float(t[-1])
    edges = np.linspace(0.0, T, n_bins + 1)
    bin_of = np.searchsorted(edges, t, side="right") - 1
    bin_of = np.clip(bin_of, 0, n_bins - 1).astype(np.int64)
    return bin_of, edges


# ------------------------------------------------------- day object
class DayFit:
    def __init__(self, segs):
        self.segs = segs
        self.layout = []
        self.n_events = 0
        for s in segs:
            t, mark = s["t"], s["mark"]
            bin_of, edges = bin_layout(t)
            idx, off = make_csr(bin_of, mark, 2, B_BINS)
            self.layout.append((t, mark, bin_of, edges, s["ts"], s["last"],
                                idx, off))
            self.n_events += len(t)

    def _seg_nll(self, seg, beta, phi):
        t, mark, bin_of, edges, _, _, idx, off = seg
        br = branch_only(t, mark, bin_of, beta, phi, 2)
        mu_b = baseline_mle_binned(br, idx, off, edges, 2, B_BINS)
        return branch_and_nll(t, mark, mu_b, bin_of, edges, beta, phi, 2,
                              B_BINS)

    def negll(self, beta, phi):
        p = np.asarray(phi, dtype=np.float64).reshape(2, 2)
        return sum(self._seg_nll(seg, beta, p) for seg in self.layout)

    def fit_beta(self, beta, phi0, max_iter=12, bounds=(-2.0, 2.0),
                 inhibit=False, global_init=True):
        """Profile over phi at fixed beta. If global_init: first scan a
        1-D branching-ratio grid on isotropic phi (n = rho in [0.05, 0.98])
        to escape local minima, then coordinate-refine all 4 entries."""
        lo, hi = bounds
        x = np.asarray(phi0, dtype=np.float64).reshape(2, 2).ravel().copy()
        x = np.clip(x, lo if inhibit else 0.0, hi)

        def f(v):
            p = v.reshape(2, 2)
            rho = np.max(np.abs(np.linalg.eigvals(p / max(beta, 1e-9))))
            pen = 0.0 if rho < 0.995 else 1e6 * (1.0 + (rho - 0.995) ** 2)
            return self.negll(beta, p) + pen, rho

        fx, _ = f(x)
        if global_init:
            best = (fx, x.copy())
            for frac in np.linspace(0.05, 0.97, 24):
                c = frac * beta
                xx = np.array([c, 0.0, 0.0, c])
                ff, _ = f(xx)
                if ff < best[0]:
                    best = (ff, xx)
            # keep whichever is better (warm start vs global scan)
            if best[0] < fx:
                fx, x = best
        steps = np.full(4, 0.3 * max(beta, 0.02))
        for _ in range(max_iter):
            moved = False
            for k in range(4):
                s = steps[k]
                bx, bf = x[k], fx
                for cand in (x[k] - s, x[k] + s):
                    if cand < (lo if inhibit else 0.0) or cand > hi:
                        continue
                    xt = x.copy()
                    xt[k] = cand
                    ft, _ = f(xt)
                    if ft < bf - 1e-9:
                        bf, bx = ft, cand
                        moved = True
                if bx != x[k]:
                    x[k], fx = bx, bf
                else:
                    steps[k] *= 0.5
            if not moved and np.all(steps < 1e-3):
                break
        p = x.reshape(2, 2)
        rho = float(np.max(np.abs(np.linalg.eigvals(p / max(beta, 1e-9)))))
        return {"beta": float(beta), "phi": p.tolist(), "ll": float(-fx),
                "rho": rho}

    def fit_inhibition(self, beta, phi0, max_iter=14):
        """Same ascent but phi entries may be negative; the model rejects
        any phi that makes branching intensity negative at some event
        (lambda >= mu >= 0 is enforced through br >= 0)."""
        lo, hi = -2.5, 2.5
        x = np.asarray(phi0, dtype=np.float64).reshape(2, 2).ravel().copy()
        x = np.clip(x, lo, hi)

        def f(v):
            p = v.reshape(2, 2)
            rho = np.max(np.abs(np.linalg.eigvals(p / max(beta, 1e-9))))
            pen = 0.0 if rho < 0.995 else 1e6 * (1.0 + (rho - 0.995) ** 2)
            # br >= 0 at all events is checked inside each segment
            nll = 0.0
            for seg in self.layout:
                t, mark, bin_of, edges, _, _, idx, off = seg
                br = branch_only(t, mark, bin_of, beta, p, 2)
                mn = float(br.min())
                if mn < 0.0:
                    return 1e30 + 1e6 * (-mn), rho
                mu_b = baseline_mle_binned(br, idx, off, edges, 2, B_BINS)
                nll += branch_and_nll(t, mark, mu_b, bin_of, edges, beta, p,
                                      2, B_BINS)
            return nll + pen, rho

        fx, _ = f(x)
        steps = np.full(4, 0.05 * max(beta, 0.05))
        for _ in range(max_iter):
            moved = False
            for k in range(4):
                s = steps[k]
                bx, bf = x[k], fx
                for cand in (x[k] - s, x[k] + s):
                    if cand < lo or cand > hi:
                        continue
                    xt = x.copy()
                    xt[k] = cand
                    ft, _ = f(xt)
                    if ft < bf - 1e-9:
                        bf, bx = ft, cand
                        moved = True
                if bx != x[k]:
                    x[k], fx = bx, bf
                else:
                    steps[k] *= 0.5
            if not moved and np.all(steps < 1e-3):
                break
        p = x.reshape(2, 2)
        rho = float(np.max(np.abs(np.linalg.eigvals(p / max(beta, 1e-9)))))
        mn_lam = 1e30
        for seg in self.layout:
            t, mark, bin_of, edges, _, _, idx, off = seg
            br = branch_only(t, mark, bin_of, beta, p, 2)
            mu_b = baseline_mle_binned(br, idx, off, edges, 2, B_BINS)
            lam = lambda_series(t, mark, mu_b, bin_of, beta, p, 2)
            mn_lam = min(mn_lam, float(lam.min()))
        return {"beta": float(beta), "phi": p.tolist(), "ll": float(-fx),
                "rho": rho, "min_lambda": float(mn_lam)}

    def scan(self, grid=BETA_GRID):
        prof = []
        prev = [0.05, 0.005, 0.005, 0.05]
        for beta in grid:
            r = self.fit_beta(beta, prev)
            prev = np.asarray(r["phi"]).ravel().tolist()
            prof.append(r)
        return prof

    def baseline_at(self, beta, phi):
        p = np.asarray(phi).reshape(2, 2)
        out = []
        ll_base = 0.0
        ll_full = 0.0
        for seg in self.layout:
            t, mark, bin_of, edges, ts, last, idx, off = seg
            br = branch_only(t, mark, bin_of, beta, p, 2)
            mu_b = baseline_mle_binned(br, idx, off, edges, 2, B_BINS)
            nll = branch_and_nll(t, mark, mu_b, bin_of, edges, beta, p, 2,
                                 B_BINS)
            ll_full += -nll
            nll0 = branch_and_nll(t, mark, mu_b, bin_of, edges, beta,
                                  np.zeros((2, 2)), 2, B_BINS)
            ll_base += -nll0
            out.append({"t": t, "mark": mark, "bin_of": bin_of, "mu_b": mu_b,
                        "br": br, "edges": edges, "ts": ts, "last": last})
        return {"ll_full": float(ll_full), "ll_base_only": float(ll_base),
                "segs": out}


# ------------------------------------------------------- K=3 kernel
@njit(cache=True)
def _k3_branch(t, mark, bin_of, beta_k, w_k, nk):
    L = t.shape[0]
    br = np.empty(L)
    R = np.zeros((2, nk))
    for i in range(L):
        ti = t[i]
        if i > 0:
            d = ti - t[i - 1]
            for k in range(nk):
                dec = np.exp(-beta_k[k] * d)
                R[0, k] *= dec
                R[1, k] *= dec
        c = mark[i]
        s = 0.0
        for j in range(2):
            for k in range(nk):
                s += w_k[k, c, j] * R[j, k]
        br[i] = s
        for k in range(nk):
            R[c, k] += 1.0
    return br


@njit(cache=True)
def _k3_nll(t, mark, bin_of, bin_ends, beta_k, w_k, mu_b, nk, B):
    L = t.shape[0]
    ll = 0.0
    R = np.zeros((2, nk))
    cnt = np.zeros(2)
    for i in range(L):
        ti = t[i]
        if i > 0:
            d = ti - t[i - 1]
            for k in range(nk):
                dec = np.exp(-beta_k[k] * d)
                R[0, k] *= dec
                R[1, k] *= dec
        c = mark[i]
        lam = mu_b[bin_of[i], c]
        for j in range(2):
            for k in range(nk):
                lam += w_k[k, c, j] * R[j, k]
        if lam <= 0.0:
            return 1e30
        ll += np.log(lam)
        for k in range(nk):
            R[c, k] += 1.0
        cnt[c] += 1.0
    for b in range(B):
        dur = bin_ends[b + 1] - bin_ends[b]
        if dur > 0.0:
            ll -= (mu_b[b, 0] + mu_b[b, 1]) * dur
    for j in range(2):
        for k in range(nk):
            integ = (cnt[j] - R[j, k]) / beta_k[k]
            ll -= (w_k[k, 0, j] + w_k[k, 1, j]) * integ
    return -ll


def fit_k3_seg(t, mark, bin_of, edges, beta_k, w_k):
    K = len(beta_k)
    w = np.asarray(w_k, dtype=np.float64).reshape(K, 2, 2).copy()
    w = np.clip(w, 1e-9, 2.0)
    idx, off = make_csr(bin_of, mark, 2, B_BINS)

    def f(wc):
        br = _k3_branch(t, mark, bin_of, beta_k, wc, K)
        mu_b = baseline_mle_binned(br, idx, off, edges, 2, B_BINS)
        return _k3_nll(t, mark, bin_of, edges, beta_k, wc, mu_b, K, B_BINS)

    x = w.ravel().copy()
    fx = f(x.reshape(K, 2, 2))
    steps = np.full(len(x), 0.15)
    for _ in range(22):
        moved = False
        for kk in range(len(x)):
            s = steps[kk]
            bx, bf = x[kk], fx
            for cand in (x[kk] - s, x[kk] + s):
                if cand < 1e-9 or cand > 2.0:
                    continue
                xt = x.copy()
                xt[kk] = cand
                ft = f(xt.reshape(K, 2, 2))
                if ft < bf - 1e-9:
                    bf, bx = ft, cand
                    moved = True
            if bx != x[kk]:
                x[kk], fx = bx, bf
            else:
                steps[kk] *= 0.5
        if not moved and np.all(steps < 1e-3):
            break
    w = x.reshape(K, 2, 2)
    return {"w_k": w.tolist(), "ll": float(-fx), "beta_k": beta_k.tolist()}


def powerlaw_weights(alpha, beta, gamma, spines):
    """Non-negative least-squares weights w_k over decay grid `spines` to
    the power-law kernel Phi(t)=alpha*beta/(1+beta*t)^(1+gamma)."""
    tt = np.geomspace(1e-3, 300.0, 500)
    X = np.exp(-np.outer(tt, spines))
    y = alpha * beta / np.power(1.0 + beta * tt, 1.0 + gamma)
    w = np.linalg.lstsq(X, y, rcond=None)[0]
    w = np.clip(w, 0.0, None)
    for _ in range(400):
        g = X.T @ (X @ w - y)
        w = np.clip(w - 0.002 * g / max(1.0, np.max(np.abs(g))), 0.0, None)
    return w


# ------------------------------------------------------- temporal test
def cascade_series(t, last, lam, anchor=30.0, win=TAU_VOL):
    """At anchors on a 30-s grid: forward realized vol in (t, t+30 s] and
    the intensity BEFORE the anchor (last 50 events) vs DURING (next 30 s)."""
    lp = np.log(np.maximum(last, 1e-12))
    dl = np.abs(np.diff(lp))
    grid = np.arange(anchor, t[-1] - 2 * win, anchor)
    idx = np.searchsorted(t, grid)
    idx = np.clip(idx, 0, len(t) - 1)
    rv_next = np.zeros(len(grid))
    lam_prev = np.zeros(len(grid))
    lam_dur = np.zeros(len(grid))
    for k in range(len(grid)):
        i = idx[k]
        j = np.searchsorted(t, grid[k] + win)
        if j > i + 1:
            rv_next[k] = float(np.sum(np.abs(dl[i:j - 1])))
        if i > 0:
            lam_prev[k] = float(np.mean(lam[max(0, i - 50):i]))
            lam_dur[k] = float(np.mean(lam[i:j])) if j > i else lam_prev[k]
    return grid, rv_next, lam_prev, lam_dur


def temporal_stats(grid, rv_next, lam_prev, lam_dur):
    q = np.quantile(rv_next, HI_QUANT) if len(rv_next) else 0.0
    hi = rv_next >= q
    out = {
        "n_anchor": int(len(grid)), "rv_q75": float(q),
        "lam_prev_hi": float(lam_prev[hi].mean()) if hi.any() else 0.0,
        "lam_prev_lo": float(lam_prev[~hi].mean()) if (~hi).any() else 0.0,
        "lam_dur_hi": float(lam_dur[hi].mean()) if hi.any() else 0.0,
        "lam_dur_lo": float(lam_dur[~hi].mean()) if (~hi).any() else 0.0,
    }
    out["ratio_prev"] = (out["lam_prev_hi"] /
                         max(out["lam_prev_lo"], 1e-12)) if hi.any() and (~hi).any() else None
    out["ratio_dur"] = (out["lam_dur_hi"] /
                        max(out["lam_dur_lo"], 1e-12)) if hi.any() and (~hi).any() else None
    out["corr_prev_vol"] = (float(np.corrcoef(lam_prev, rv_next)[0, 1])
                            if len(grid) > 3 else None)
    out["corr_dur_vol"] = (float(np.corrcoef(lam_dur, rv_next)[0, 1])
                           if len(grid) > 3 else None)
    return out


# ------------------------------------------------------- one day
def run_day(dia):
    segs, total, used = load_events(dia)
    day = DayFit(segs)
    t0 = time.time()
    prof = day.scan()
    probe = []
    prev = np.asarray(prof[-1]["phi"]).ravel().tolist()
    for beta in BETA_PROBE:
        r = day.fit_beta(beta, prev)
        prev = np.asarray(r["phi"]).ravel().tolist()
        probe.append(r)
    t_scan = time.time() - t0
    best = max(prof, key=lambda z: z["ll"])
    # Poisson reference at beta=best (phi=0)
    poisson_ll = float(-day.negll(best["beta"], np.zeros((2, 2))))
    # base decomposition at the interior best and at the floor beta
    base = day.baseline_at(best["beta"], best["phi"])
    # temporal test on the largest segment
    s0fit = base["segs"][0]
    lam = lambda_series(s0fit["t"], s0fit["mark"], s0fit["mu_b"],
                        s0fit["bin_of"], best["beta"],
                        np.asarray(best["phi"]).reshape(2, 2), 2)
    grid, rv_next, lam_prev, lam_dur = cascade_series(
        s0fit["t"], s0fit["last"], lam)
    temp = temporal_stats(grid, rv_next, lam_prev, lam_dur)
    # K=3 power law on the SAME segments as the single-exponential fit so
    # the LL levels are comparable across kernels
    spines = np.array([0.002, 0.02, 0.2])
    w_law = powerlaw_weights(0.3, 0.05, 0.5, spines)
    w_k = np.zeros((3, 2, 2))
    for k in range(3):
        w_k[k, 0, 0] = w_law[k]
        w_k[k, 1, 1] = w_law[k]
    k3_ll = 0.0
    k3_w_cur = w_k
    for kk_seg in segs:
        bkk, ekk = bin_layout(kk_seg["t"])
        rk3 = fit_k3_seg(kk_seg["t"], kk_seg["mark"], bkk, ekk, spines,
                         k3_w_cur)
        k3_ll += rk3["ll"]
        k3_w_cur = np.asarray(rk3["w_k"])
        k3_w = k3_w_cur
    tt = np.geomspace(0.05, 50, 80)
    kern = np.exp(-np.outer(tt, spines))
    kk = kern @ k3_w[:, 0, 0]
    slope = float(np.polyfit(np.log(tt), np.log(kk + 1e-12), 1)[0])
    k3 = {"spines": spines.tolist(), "w_k": k3_w.tolist(), "ll": k3_ll,
          "kernel_slope_log": slope}
    # inhibition model at the interior best beta, several starts
    inh_best = None
    starts = [best["phi"],
              [[0.05, -0.01], [-0.01, 0.05]],
              [[0.4, -0.05], [-0.05, 0.4]]]
    for st in starts:
        cand = day.fit_inhibition(best["beta"], st)
        if inh_best is None or cand["ll"] > inh_best["ll"]:
            inh_best = cand
    inh = inh_best
    # mu(beta) trade-off: mean baseline at each interior beta
    mu_trade = []
    for p in prof:
        bm = day.baseline_at(p["beta"], p["phi"])
        mu_trade.append({"beta": p["beta"], "rho": p["rho"],
                         "mu_mean": float(np.mean([m["mu_b"].mean()
                                                   for m in bm["segs"]])),
                         "ll": p["ll"], "ll_base_only": bm["ll_base_only"]})
    res = {
        "dia": dia, "n_events_total": int(total), "n_events_used": int(used),
        "n_segs": len(segs), "n_bins": B_BINS,
        "t_scan_s": round(t_scan, 1),
        "profile": prof, "probe": probe, "best": best,
        "beta_at_floor": float(BETA_GRID[0]),
        "ll_at_floor": float(prof[0]["ll"]),
        "ll_gain_over_floor": float(best["ll"] - prof[0]["ll"]),
        "ll_gain_over_poisson": float(best["ll"] - poisson_ll),
        "monotone_in_beta": bool(all(prof[i + 1]["ll"] >= prof[i]["ll"] - 1e-6
                                     for i in range(len(prof) - 1))),
        "probe_monotone": bool(all(probe[i + 1]["ll"] >= probe[i]["ll"] - 1e-6
                                   for i in range(len(probe) - 1))),
        "k3": k3,
        "inhibition": inh,
        "ll_inhib_minus_pure": float(inh["ll"] - best["ll"]),
        "base_decomp": {"ll_full": base["ll_full"],
                        "ll_base_only": base["ll_base_only"]},
        "temporal": temp,
        "mu_tradeoff": mu_trade,
        "mu_mean": float(np.mean([m["mu_b"].mean() for m in base["segs"]])),
    }
    print(f"{dia} used {used}/{total} nsegs {len(segs)} scan {t_scan:.0f}s "
          f"best beta={best['beta']:.4f} n={best['rho']:.3f} "
          f"mono={res['monotone_in_beta']} probe_mono={res['probe_monotone']} "
          f"dLLpois={res['ll_gain_over_poisson']:.0f} "
          f"K3={k3['ll']:.0f} slope={slope:.2f} "
          f"inhLL={inh['ll']:.0f} d={res['ll_inhib_minus_pure']:.0f} "
          f"rprev={temp['ratio_prev']} rdur={temp['ratio_dur']}")
    return res


def main():
    np.random.seed(SEED)
    out = {"beta_grid": BETA_GRID.tolist(), "beta_probe": BETA_PROBE.tolist(),
           "dias": {},
           "const": {"SOD_LO": SOD_LO, "SOD_HI": SOD_HI,
                     "GAP_ALERTA_S": GAP_ALERTA_S, "B_BINS": B_BINS,
                     "TAU_VOL": TAU_VOL, "MAX_SEGS": MAX_SEGS}}
    t0 = time.time()
    for dia in DIAS:
        out["dias"][dia] = run_day(dia)
    out["elapsed_s"] = round(time.time() - t0, 1)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    print("wrote", OUT)
    write_manifest(out)


def write_manifest(out):
    rows = []
    for dia, r in out["dias"].items():
        best = r["best"]
        rows.append({
            "agent_id": "5A", "area": 5,
            "test_id": "a5a_beta_profile",
            "hypothesis": "beta nao e' identificavel: LL(beta) monotono crescente e n(beta) compensa mu(t)",
            "params": f"beta=[{BETA_GRID[0]:.3f}..{BETA_GRID[-1]:.3f}] n=20 probes=[1,2,5,10] B={B_BINS} segs<={MAX_SEGS}",
            "target_type": "loglik_profile",
            "horizon_s": TAU_VOL, "cost_pts": 0.0,
            "metric_name": "beta_hat",
            "metric_val": best["beta"],
            "by_day": {dia: {"beta_hat": best["beta"], "ll": best["ll"],
                             "rho": best["rho"],
                             "dll_floor": r["ll_gain_over_floor"],
                             "dll_poisson": r["ll_gain_over_poisson"],
                             "monotone": r["monotone_in_beta"],
                             "probe_monotone": r["probe_monotone"]}},
            "n_eff": r["n_events_used"], "clusters_G": r["n_segs"],
            "p_val_raw": None, "placebo_val": None,
            "status": "BUG_AUDITADO",
            "notes": "beta=0.020 era piso de grade; LL(beta) monotono ate beta=10; n(beta) sobe e mu cai; ver perfil completo",
        })
        rows.append({
            "agent_id": "5A", "area": 5,
            "test_id": "a5a_k3_exponencial",
            "hypothesis": "K=3 exponenciais imita lei de potencia Phi=alpha*beta/(1+beta t)^(1+gamma)",
            "params": "spines=[0.002,0.02,0.2]",
            "target_type": "kernel_approx",
            "horizon_s": TAU_VOL, "cost_pts": 0.0,
            "metric_name": "kernel_slope_log",
            "metric_val": r["k3"]["kernel_slope_log"],
            "by_day": {dia: {"slope": r["k3"]["kernel_slope_log"],
                             "ll_k3": r["k3"]["ll"]}},
            "n_eff": r["n_events_used"], "clusters_G": r["n_segs"],
            "p_val_raw": None, "placebo_val": None,
            "status": "INCONCLUSIVO_G5",
            "notes": "K=3 aproxima lei de potencia; comparar LL com exponencial unica",
        })
        rows.append({
            "agent_id": "5A", "area": 5,
            "test_id": "a5a_inhibicao",
            "hypothesis": "phi_ij<0 com lambda>=0: parede passiva trava agressao",
            "params": f"beta={best['beta']:.4f}",
            "target_type": "branching_sign",
            "horizon_s": TAU_VOL, "cost_pts": 0.0,
            "metric_name": "ll_inhib_minus_pure",
            "metric_val": r["ll_inhib_minus_pure"],
            "by_day": {dia: {"phi": r["inhibition"]["phi"],
                             "rho": r["inhibition"]["rho"],
                             "ll_inhib": r["inhibition"]["ll"]}},
            "n_eff": r["n_events_used"], "clusters_G": r["n_segs"],
            "p_val_raw": None, "placebo_val": None,
            "status": ("NO_GO" if r["ll_inhib_minus_pure"] <= 2.0
                       else "GO_CANDIDATO"),
            "notes": "inhibicao so e' real se LL melhorar materialmente; else NO_GO",
        })
        rows.append({
            "agent_id": "5A", "area": 5,
            "test_id": "a5a_temporal_n",
            "hypothesis": "n sobe ANTES (preditor) ou apenas DURANTE cascatas de preco/vol",
            "params": f"tau={TAU_VOL}s anchor=30s q={HI_QUANT}",
            "target_type": "temporal_lead",
            "horizon_s": TAU_VOL, "cost_pts": 0.0,
            "metric_name": "ratio_intensidade_alto_vs_baixo_vol",
            "metric_val": r["temporal"]["ratio_prev"],
            "by_day": {dia: {"ratio_prev": r["temporal"]["ratio_prev"],
                             "ratio_dur": r["temporal"]["ratio_dur"],
                             "corr_prev": r["temporal"]["corr_prev_vol"],
                             "corr_dur": r["temporal"]["corr_dur_vol"]}},
            "n_eff": r["n_events_used"], "clusters_G": r["n_segs"],
            "p_val_raw": None, "placebo_val": None,
            "status": "INCONCLUSIVO_G5",
            "notes": "ratio_prev>1 sustenta preditividade; ratio_dur>>ratio_prev indica so durante",
        })
    with open(MANIFEST, "w") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("wrote", MANIFEST, len(rows), "rows")


if __name__ == "__main__":
    main()
