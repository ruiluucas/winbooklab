"""Numba core for bivariate Hawkes estimation (Agent 5A)."""
from __future__ import annotations

import numpy as np
from numba import njit


@njit(cache=True)
def branch_and_nll(t, mark, mu_b, bin_of, bin_ends, beta, phi, nT, B):
    """Neg log-likelihood of bivariate exponential Hawkes, piecewise baseline.

    t: float64 event times (sorted, s from segment start)
    mark: int64 in {0,1}
    bin_of: int64 per-event bin index; bin_ends: (B+1,) boundaries
    phi: (2,2) excitation matrix. Returns scalar nll.
    """
    L = t.shape[0]
    ll = 0.0
    R = np.zeros(nT)
    cnt = np.zeros(nT)
    for i in range(L):
        ti = t[i]
        if i > 0:
            d = ti - t[i - 1]
            dec = np.exp(-beta * d)
            R[0] *= dec
            R[1] *= dec
        c = mark[i]
        lam = mu_b[bin_of[i], c] + phi[c, 0] * R[0] + phi[c, 1] * R[1]
        if lam <= 0.0:
            return 1e30
        ll += np.log(lam)
        R[c] += 1.0
        cnt[c] += 1.0
    for b in range(B):
        dur = bin_ends[b + 1] - bin_ends[b]
        if dur > 0.0:
            ll -= (mu_b[b, 0] + mu_b[b, 1]) * dur
    for j in range(nT):
        integ = (cnt[j] - R[j]) / beta if beta > 0 else 0.0
        ll -= (phi[0, j] + phi[1, j]) * integ
    return -ll


@njit(cache=True)
def branch_only(t, mark, bin_of, beta, phi, nT):
    """Scalar branching intensity at each event (R_j snapshot before event)."""
    L = t.shape[0]
    br = np.empty(L)
    R = np.zeros(nT)
    for i in range(L):
        ti = t[i]
        if i > 0:
            d = ti - t[i - 1]
            dec = np.exp(-beta * d)
            R[0] *= dec
            R[1] *= dec
        c = mark[i]
        br[i] = phi[c, 0] * R[0] + phi[c, 1] * R[1]
        R[c] += 1.0
    return br


@njit(cache=True)
def lambda_series(t, mark, mu_b, bin_of, beta, phi, nT):
    L = t.shape[0]
    out = np.empty(L)
    R = np.zeros(nT)
    for i in range(L):
        ti = t[i]
        if i > 0:
            d = ti - t[i - 1]
            dec = np.exp(-beta * d)
            R[0] *= dec
            R[1] *= dec
        c = mark[i]
        out[i] = mu_b[bin_of[i], c] + phi[c, 0] * R[0] + phi[c, 1] * R[1]
        R[c] += 1.0
    return out


@njit(cache=True)
def _bisect_mu(br, idx, s, e, dur):
    """Root of sum_{k in [s,e)} 1/(mu + br[idx[k]]) = dur via bisection."""
    f0 = -dur
    for k in range(s, e):
        f0 += 1.0 / max(br[idx[k]], 1e-300)
    if f0 <= 0.0:
        return 1e-9
    lo = 0.0
    hi = 1.0
    for _ in range(50):
        f = -dur
        for k in range(s, e):
            f += 1.0 / (hi + br[idx[k]])
        if f <= 0.0:
            break
        hi *= 4.0
        if hi > 1e12:
            break
    for _ in range(45):
        mid = 0.5 * (lo + hi)
        f = -dur
        for k in range(s, e):
            f += 1.0 / (mid + br[idx[k]])
        if f > 0.0:
            lo = mid
        else:
            hi = mid
    return max(0.5 * (lo + hi), 1e-9)


@njit(cache=True)
def baseline_mle_binned(br, idx, off, bin_ends, nT, B):
    """Per-bin per-type baseline MLE given branching intensity (scalar br).

    idx: indices of events sorted by (bin,type); off: (B, nT+1) offsets
    into idx; bin_ends: (B+1,) time boundaries. Solves sum 1/(mu+x)=dur.
    """
    out = np.zeros((B, nT))
    for b in range(B):
        dur = bin_ends[b + 1] - bin_ends[b]
        for c in range(nT):
            s = off[b, c]
            e = off[b, c + 1]
            if dur <= 0.0 or e == s:
                out[b, c] = 1e-9
            else:
                out[b, c] = _bisect_mu(br, idx, s, e, dur)
    return out


def make_csr(bin_of, mark, nT, B):
    """Return (idx, off): events sorted by (bin, type); off is (B, nT+1)."""
    key = bin_of.astype(np.int64) * nT + mark.astype(np.int64)
    idx = np.argsort(key, kind="stable")
    cnt = np.zeros((B, nT), dtype=np.int64)
    for b, c in zip(bin_of, mark):
        cnt[b, c] += 1
    off = np.zeros((B, nT + 1), dtype=np.int64)
    off[:, 1:] = np.cumsum(cnt, axis=1)
    return idx, off
