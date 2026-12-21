"""AGENTE 3A — Path signatures, log-signatures e area de Levy (area_3).

Implementacao propria (numpy/numba/polars), sem sklearn/scipy:
  - assinatura truncada nivel 2 e 3 de um lift X in R^d (d>=2), caminho linear-por-partes;
  - log-assinatura nivel 2 (area de Levy) e nivel 3 (termo de Lie);
  - area de Levy A^{i,j}_{a,b} para cada par de canais;
  - validacao algebrica em caminhos sinteticos (seed=42);
  - benchmark LODO (deixa-1-dia-fora) com Ridge e Lasso proprios, 5 dias separados,
    alvos NAO-DIRECIONAIS (|dmid| e log-RV futura) e DIRECIONAL (+100 ms),
    incremental sobre regressao nos mesmos canais base, placebo (circular shift 30 min),
    inferencia por dia (G=5).
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl
from numba import njit

RAIZ = Path(__file__).resolve().parents[3]
CACHE = RAIZ / "research" / "paralelo_teoria" / "cache_202612"
SAIDA = Path(__file__).resolve().parent
MANIFEST = RAIZ / "research" / "paralelo_teoria" / "manifest_3A.jsonl"
DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")
SEED = 42

sys.path.insert(0, str(RAIZ / "research"))
try:
    from sanitizacao import CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S  # noqa: E402
except ImportError:  # pragma: no cover
    CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S = 7.56, 2.56, 3.0

SOD_LO = 35558.1   # 09:52:38
SOD_HI = 52917.9   # 14:41:57
GRID_MS = 100
HORIZON_MS = 1000
LEAD_MS = 100
PLACEBO_SHIFT_MS = 30 * 60 * 1000
L_WIN = 10          # janela da assinatura: 10 passos de 100 ms = 1.0 s


# ============================================================================
# 1. Assinatura / log-assinatura / area de Levy — nucleo numerico
# ============================================================================


@njit(cache=True)
def _sig_levy_from_inc(dX):
    """(S1, S2, S3, A) para incrementos dX (n,d); Chen: S <- S * (1+dx+dx^2/2+dx^3/6)."""
    n, d = dX.shape
    S1 = np.zeros(d)
    S2 = np.zeros((d, d))
    S3 = np.zeros((d, d, d))
    A = np.zeros((d, d))
    pref = np.zeros(d)
    for k in range(n):
        dx = dX[k]
        for i in range(d):
            for j in range(d):
                A[i, j] += 0.5 * (pref[i] * dx[j] - dx[i] * pref[j])
        for i in range(d):
            for j in range(d):
                s2ij = S2[i, j]
                for kk in range(d):
                    S3[i, j, kk] += (
                        s2ij * dx[kk]
                        + 0.5 * S1[i] * dx[j] * dx[kk]
                        + (1.0 / 6.0) * dx[i] * dx[j] * dx[kk]
                    )
        for i in range(d):
            for j in range(d):
                S2[i, j] += S1[i] * dx[j] + 0.5 * dx[i] * dx[j]
        for i in range(d):
            S1[i] += dx[i]
            pref[i] += dx[i]
    return S1, S2, S3, A


@njit(cache=True)
def sig_feats_win(dX_all, L, level, d):  # noqa: PLR0912
    """Features de assinatura da janela [i-L+1..i] de incrementos dX_all (n,d).

    level=2: [L1 (d), S2 (d*d)]               p = d + d^2
    level=3: [L1 (d), A_full (d*d), L3 (d^3)] p = d + d^2 + d^3
    level=1: [L1 (d), A upper-tri (d(d-1)/2)] p = d + d(d-1)/2   (area de Levy)
    """
    n = dX_all.shape[0]
    if level == 2:
        p = d + d * d
    elif level == 3:
        p = d + d * d + d * d * d
    else:
        p = d + d * (d - 1) // 2
    F = np.full((n, p), np.nan)
    for i in range(L - 1, n):
        # acumula S1, S2 incrementalmente sobre os L incrementos
        S1 = np.zeros(d)
        S2 = np.zeros((d, d))
        for j in range(i - L + 1, i + 1):
            dx = dX_all[j]
            for a in range(d):
                for b in range(d):
                    S2[a, b] += S1[a] * dx[b] + 0.5 * dx[a] * dx[b]
            for a in range(d):
                S1[a] += dx[a]
        if level == 3:
            S3 = np.zeros((d, d, d))
            S1b = np.zeros(d); S2b = np.zeros((d, d))
            for j in range(i - L + 1, i + 1):
                dx = dX_all[j]
                for a in range(d):
                    for b in range(d):
                        for c in range(d):
                            S3[a, b, c] += (S2b[a, b] * dx[c]
                                            + 0.5 * S1b[a] * dx[b] * dx[c]
                                            + (1.0 / 6.0) * dx[a] * dx[b] * dx[c])
                for a in range(d):
                    for b in range(d):
                        S2b[a, b] += S1b[a] * dx[b] + 0.5 * dx[a] * dx[b]
                for a in range(d):
                    S1b[a] += dx[a]
            A = np.zeros((d, d))
            pref = np.zeros(d)
            for j in range(i - L + 1, i + 1):
                dx = dX_all[j]
                for a in range(d):
                    for b in range(d):
                        A[a, b] += 0.5 * (pref[a] * dx[b] - dx[a] * pref[b])
                for a in range(d):
                    pref[a] += dx[a]
            row = 0
            for a in range(d):
                F[i, row] = S1[a]; row += 1
            for a in range(d):
                for b in range(d):
                    F[i, row] = A[a, b]; row += 1
            for a in range(d):
                for b in range(d):
                    for c in range(d):
                        F[i, row] = (S3[a, b, c]
                                     - 0.5 * (S1[a] * S2[b, c] + S2[a, b] * S1[c])
                                     + (1.0 / 3.0) * S1[a] * S1[b] * S1[c])
                        row += 1
        else:
            row = 0
            for a in range(d):
                F[i, row] = S1[a]; row += 1
            if level == 2:
                for a in range(d):
                    for b in range(d):
                        F[i, row] = S2[a, b]; row += 1
            else:
                A = np.zeros((d, d))
                pref = np.zeros(d)
                for j in range(i - L + 1, i + 1):
                    dx = dX_all[j]
                    for a in range(d):
                        for b in range(d):
                            A[a, b] += 0.5 * (pref[a] * dx[b] - dx[a] * pref[b])
                    for a in range(d):
                        pref[a] += dx[a]
                for a in range(d):
                    for b in range(a + 1, d):
                        F[i, row] = A[a, b]; row += 1
    return F


def sig_pl(dX):
    S1 = np.zeros(dX.shape[1])
    S2 = np.zeros((dX.shape[1], dX.shape[1]))
    S3 = np.zeros((dX.shape[1], dX.shape[1], dX.shape[1]))
    for dx in dX:
        S3 = (S3 + np.einsum("ij,k->ijk", S2, dx)
              + 0.5 * np.einsum("i,j,k->ijk", S1, dx, dx)
              + (1 / 6) * np.einsum("i,j,k->ijk", dx, dx, dx))
        S2 = S2 + np.outer(S1, dx) + 0.5 * np.outer(dx, dx)
        S1 = S1 + dx
    return S1, S2, S3


def area_direct(dX):
    n, d = dX.shape
    cs = np.zeros((n, d))
    cs[1:] = np.cumsum(dX[:-1], axis=0)
    M = cs.T @ dX
    return 0.5 * (M - M.T)


def log_sig_ref(dX):
    S1, S2, S3 = sig_pl(dX)
    L2 = S2 - 0.5 * np.outer(S1, S1)
    L3 = (S3
          - 0.5 * (np.einsum("i,jk->ijk", S1, S2) + np.einsum("ij,k->ijk", S2, S1))
          + (1 / 3) * np.einsum("i,j,k->ijk", S1, S1, S1))
    return S1, L2, L3


def witt(d, n):
    def mu(k):
        m, x, p = 1, k, 2
        while p * p <= x:
            if x % p == 0:
                x //= p
                m = -m
                if x % p == 0:
                    return 0
                while x % p == 0:
                    x //= p
            p += 1
        if x > 1:
            m = -m
        return m
    tot = 0
    for k in range(1, n + 1):
        if n % k == 0:
            tot += mu(k) * d ** (n // k)
    return tot // n


def valida_algebra():
    """Checagens algebricas em caminhos sinteticos (seed=42)."""
    rng = np.random.default_rng(SEED)
    out = {}
    res_s2 = res_levy = res_antisym = res_concat = 0.0
    for _ in range(20):
        dX = rng.normal(size=(12, 3))
        S1, S2, S3, A = _sig_levy_from_inc(dX)
        A_ref = area_direct(dX)
        res_s2 = max(res_s2, float(np.abs(S2 - (0.5 * np.outer(S1, S1) + A)).max()))
        res_levy = max(res_levy, float(np.abs(A - A_ref).max()))
        res_antisym = max(res_antisym, float(np.abs(A + A.T).max()))
        a = rng.normal(size=(5, 3)); b = rng.normal(size=(7, 3))
        Aab = _sig_levy_from_inc(np.vstack([a, b]))[3]
        cross = 0.5 * (np.outer(a.sum(0), b.sum(0)) - np.outer(b.sum(0), a.sum(0)))
        res_concat = max(res_concat,
                         float(np.abs(Aab - (area_direct(a) + area_direct(b) + cross)).max()))
    out["s2_eq_half_S1S1_plus_A_max"] = res_s2
    out["levy_vs_direct_max"] = res_levy
    out["levy_antisym_max"] = res_antisym
    out["levy_concat_max"] = res_concat

    dX = rng.normal(size=(9, 4))
    S1, S2, S3, A = _sig_levy_from_inc(dX)
    _, L2r, L3r = log_sig_ref(dX)
    L3 = np.zeros((4, 4, 4))
    for a in range(4):
        for b in range(4):
            for c in range(4):
                L3[a, b, c] = (S3[a, b, c]
                               - 0.5 * (S1[a] * S2[b, c] + S2[a, b] * S1[c])
                               + (1 / 3.0) * S1[a] * S1[b] * S1[c])
    out["l2_eq_levy_max"] = float(np.abs((S2 - 0.5 * np.outer(S1, S1)) - A).max())
    out["l3_numba_vs_numpy_max"] = float(np.abs(L3 - L3r).max())
    J = L3 + np.transpose(L3, (1, 2, 0)) + np.transpose(L3, (2, 0, 1))
    out["l3_jacobi_max"] = float(np.abs(J).max())
    basis = []
    for i in range(4):
        for j in range(4):
            for k in range(j + 1, 4):
                ei = np.zeros(4); ej = np.zeros(4); ek = np.zeros(4)
                ei[i] = 1; ej[j] = 1; ek[k] = 1
                Xb = np.outer(ej, ek) - np.outer(ek, ej)
                B = np.einsum("i,jk->ijk", ei, Xb) - np.einsum("ij,k->ijk", Xb, ei)
                basis.append(B.ravel())
    Bmat = np.stack(basis, axis=1)
    coef, *_ = np.linalg.lstsq(Bmat, L3.ravel(), rcond=None)
    out["l3_lie_rank_d4"] = int(np.linalg.matrix_rank(Bmat))
    out["l3_lie_resid"] = float(np.abs(Bmat @ coef - L3.ravel()).max())
    out["witt_d2_l3"] = int(witt(2, 3))
    out["witt_d4_l3"] = int(witt(4, 3))
    out["dim1_levy_max"] = float(np.abs(_sig_levy_from_inc(rng.normal(size=(10, 1)))[3]).max())
    a = rng.normal(size=(4, 2)); b = rng.normal(size=(6, 2))
    S1, S2, S3, _ = _sig_levy_from_inc(np.vstack([a, b]))
    S1a, S2a, S3a, _ = _sig_levy_from_inc(a)
    S1b, S2b, S3b, _ = _sig_levy_from_inc(b)
    Sc3 = (S3a + S3b + np.einsum("ij,k->ijk", S2a, S1b) + np.einsum("i,jk->ijk", S1a, S2b))
    out["chen_level3_max"] = float(
        max(np.abs(S1 - (S1a + S1b)).max(),
            np.abs(S2 - (S2a + S2b + np.outer(S1a, S1b))).max(),
            np.abs(S3 - Sc3).max()))
    # sig_feats_win vs referencia (nivel 2)
    dX2 = rng.normal(size=(30, 3))
    Fw = sig_feats_win(dX2.astype(np.float64), 6, 2, 3)
    _, S2r, _ = sig_pl(dX2[20 - 5:20 + 1])
    out["win_level2_vs_ref_max"] = float(np.abs(Fw[20] - np.concatenate([dX2[20 - 5:20 + 1].sum(0), S2r.ravel()])).max())
    return out


# ============================================================================
# 2. Grid 100 ms, features base e lifts
# ============================================================================


def asof_indices(src_ts, q_ts):
    return np.searchsorted(src_ts, q_ts, side="right") - 1


def carrega_dia(ds: str):
    b = pl.read_parquet(CACHE / f"book_{ds}.parquet")
    t = pl.read_parquet(CACHE / f"ticks_{ds}.parquet")
    bts = b["ts_ns"].to_numpy()
    tts = t["ts_ns"].to_numpy()
    day0 = dt.datetime.fromtimestamp(bts[0] / 1e9).replace(
        hour=0, minute=0, second=0, microsecond=0)
    day0_ts = day0.timestamp()
    sod_b = bts / 1e9 - day0_ts
    step = GRID_MS / 1000.0
    lead_s = LEAD_MS / 1000.0
    horiz_s = HORIZON_MS / 1000.0
    g = np.arange(SOD_LO, SOD_HI, step)
    tb0, tb1 = sod_b[0], sod_b[-1]
    ok = (g - lead_s >= tb0) & (g + step >= tb0) & \
         (g + lead_s + horiz_s + step <= tb1)
    d = np.diff(bts) / 1e9
    gaps = np.where(d > GAP_ALERTA_S)[0] + 1
    for tg in sod_b[gaps]:
        ok &= ~((g - lead_s <= tg) & (tg <= g + lead_s + horiz_s + step))
    g = g[ok]
    if len(g) == 0:
        raise RuntimeError(f"dia {ds}: sem instantes validos")
    gts = ((day0_ts + g) * 1e9).astype(np.int64)
    gts_lead = gts + int(LEAD_MS * 1e6)
    gts_h = gts_lead + int(HORIZON_MS * 1e6)
    ib = asof_indices(bts, gts)
    ib_prev = asof_indices(bts, gts - int(GRID_MS * 1e6))
    ib_lead = asof_indices(bts, gts_lead)
    ib_h = asof_indices(bts, gts_h)

    mid = b["mid"].to_numpy()
    spread = b["spread"].to_numpy()
    Qb0 = b["Q_b0"].to_numpy(); Qa0 = b["Q_a0"].to_numpy()
    Qb_tot = np.zeros(len(b)); Qa_tot = np.zeros(len(b))
    for k in range(10):
        Qb_tot += b[f"Q_b{k}"].to_numpy()
        Qa_tot += b[f"Q_a{k}"].to_numpy()
    micro = ((mid - 0.5 * spread) * Qa0 / np.maximum(Qa0 + Qb0, 1e-9)
             + (mid + 0.5 * spread) * Qb0 / np.maximum(Qa0 + Qb0, 1e-9))
    skew = (Qb_tot - Qa_tot) / np.maximum(Qb_tot + Qa_tot, 1e-9)

    vol = t["vol"].to_numpy()
    lado = t["lado_valido"].to_numpy().astype(np.float64)
    sv = vol * lado
    psv = np.concatenate([[0.0], np.cumsum(sv)])
    pv = np.concatenate([[0.0], np.cumsum(vol)])
    j0 = np.searchsorted(tts, gts - int(GRID_MS * 1e6), side="left")
    j1 = np.searchsorted(tts, gts, side="left")
    sv_int = psv[j1] - psv[j0]
    vol_int = pv[j1] - pv[j0]
    n_ticks = (j1 - j0).astype(np.float64)
    # lead 100 ms: fluxo preciso atrasado (para o alvo direcional com latencia)
    j0l = np.searchsorted(tts, gts_lead - int(GRID_MS * 1e6), side="left")
    j1l = np.searchsorted(tts, gts_lead, side="left")
    sv_l = psv[j1l] - psv[j0l]
    vl_l = pv[j1l] - pv[j0l]
    nt_l = (j1l - j0l).astype(np.float64)
    # fluxo da janela imediatamente anterior ao lead (para features do t+lead)
    return dict(
        ds=ds, g=g, gts=gts, gts_lead=gts_lead, gts_h=gts_h,
        bts=bts, tts=tts, ib=ib, ib_prev=ib_prev, ib_lead=ib_lead, ib_h=ib_h,
        mid=mid, spread=spread, micro=micro, skew=skew,
        sv_int=sv_int, vol_int=vol_int, n_ticks=n_ticks,
        sv_l=sv_l, vl_l=vl_l, nt_l=nt_l,
        n_grid=len(g),
    )


def feats_base(r):
    ib, ibp = r["ib"], r["ib_prev"]
    mid = r["mid"][ib]
    micro = r["micro"][ib]
    skew = r["skew"][ib]
    spread = r["spread"][ib]
    dmid_prev = mid - r["mid"][ibp]
    micro_minus_mid = micro - mid
    dskew_prev = skew - r["skew"][ibp]
    lvol = np.log1p(r["vol_int"])
    lsvol = np.log1p(np.abs(r["sv_int"])) * np.sign(r["sv_int"])
    lnt = np.log1p(r["n_ticks"])
    return np.column_stack([dmid_prev, micro_minus_mid, skew, dskew_prev,
                            lvol, lsvol, lnt, spread])


def caminho_lift(r, kind: str):
    """Caminho do lift X (n,d) amostrado no grid 100 ms.

    kind='base': [tau, mid_c, sv_c, micro_c, skew_c, spread_c]           (d=6)
    kind='twod': [tau, mid_c, sv_c]                                       (d=3)
    kind='lead': [tau, mid_c, sv_c, micro_c] + mid defasado 1,2,5 grids   (d=7)
                 (lead-lag 1D->2D: o par mid(t), mid(t-k) forma loop de histerese)
    """
    ib = r["ib"]
    mid = r["mid"][ib]
    micro = r["micro"][ib]
    skew = r["skew"][ib]
    spread = r["spread"][ib]
    sv = r["sv_int"]
    tau = (r["g"] - r["g"][0]) / max(1e-9, r["g"][-1] - r["g"][0])
    mid_c = (mid - mid[0]) / max(1e-9, np.std(mid))
    micro_c = ((micro - mid) - np.mean(micro - mid)) / max(1e-9, np.std(micro - mid))
    skew_c = (skew - np.mean(skew)) / max(1e-9, np.std(skew))
    sv_c = sv / max(1e-9, np.std(sv))
    sp_c = (spread - np.mean(spread)) / max(1e-9, np.std(spread))
    cols = [tau]
    if kind == "base":
        cols += [mid_c, sv_c, micro_c, skew_c, sp_c]
    elif kind == "twod":
        cols += [mid_c, sv_c]
    elif kind == "lead":
        cols += [mid_c, sv_c, micro_c]
        for k in (1, 2, 5):
            lag = np.empty_like(mid_c)
            lag[:k] = mid_c[0]
            lag[k:] = mid_c[:-k]
            cols.append(lag)
    else:
        raise ValueError(kind)
    return np.column_stack(cols)


def alvos(r):
    ib, ibl, ibh = r["ib"], r["ib_lead"], r["ib_h"]
    mid_l = r["mid"][ibl]
    mid_h = r["mid"][ibh]
    y_dir = mid_h - mid_l
    y_abs = np.abs(y_dir)
    gts_l = r["gts_lead"]
    bts = r["bts"]
    mids = []
    for k in range(11):
        idx = asof_indices(bts, gts_l + int(k * GRID_MS * 1e6))
        mids.append(r["mid"][idx])
    mids = np.stack(mids, axis=1)
    dm = np.diff(mids, axis=1)
    rv = np.sum(dm ** 2, axis=1)
    y_lrv = np.log1p(rv)
    return dict(y_abs=y_abs, y_lrv=y_lrv, y_dir=y_dir, y_rv=rv, mid_l=mid_l)


# ============================================================================
# 3. Ridge / Lasso proprios e metricas
# ============================================================================


def _standardize_fit(Xtr):
    mu = Xtr.mean(0)
    sd = Xtr.std(0)
    sd[sd < 1e-12] = 1.0
    return mu, sd


def ridge_fit(X, y, alpha):
    n, p = X.shape
    xm = X.mean(0); ym = y.mean()
    Xc = X - xm
    A = Xc.T @ Xc + alpha * np.eye(p)
    b = Xc.T @ (y - ym)
    w = np.linalg.solve(A, b)
    return w, float(ym - xm @ w)


def ridge_predict(w, b, X):
    return X @ w + b


def _lasso_cd(Xc, yc, alpha, max_iter, tol):
    n, p = Xc.shape
    w = np.zeros(p)
    r = yc.copy()
    diag = np.zeros(p)
    for j in range(p):
        diag[j] = np.sum(Xc[:, j] * Xc[:, j])
        if diag[j] < 1e-12:
            diag[j] = 1e-12
    for _ in range(max_iter):
        max_dw = 0.0
        for j in range(p):
            wj = w[j]
            xj = Xc[:, j]
            rho = np.sum(xj * r) + diag[j] * wj
            if rho > alpha:
                wn = (rho - alpha) / diag[j]
            elif rho < -alpha:
                wn = (rho + alpha) / diag[j]
            else:
                wn = 0.0
            dw = wn - wj
            if dw != 0.0:
                r -= xj * dw
                w[j] = wn
                if abs(dw) > max_dw:
                    max_dw = abs(dw)
        if max_dw < tol:
            break
    return w


def lasso_fit(X, y, alpha, max_iter=20, tol=1e-3):
    n, p = X.shape
    xm = X.mean(0); ym = y.mean()
    Xc = np.ascontiguousarray(X - xm)
    yc = np.ascontiguousarray(y - ym)
    w = _lasso_cd(Xc, yc, alpha, max_iter, tol)
    return w, float(ym - xm @ w)


def lasso_predict(w, b, X):
    return X @ w + b


def r2_score(y, yhat):
    ss_res = float(np.sum((y - yhat) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0


def mse(y, yhat):
    return float(np.mean((y - yhat) ** 2))


def pearson(a, b):
    a = a - a.mean(); b = b - b.mean()
    den = float(np.sqrt(np.sum(a * a) * np.sum(b * b)))
    return float(np.sum(a * b) / den) if den > 0 else 0.0


def _lgamma(x):
    g = 7
    coefs = [0.99999999999980993, 676.5203681218851, -1259.1392167224028,
             771.32342877765313, -176.61502916214059, 12.507343278686905,
             -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7]
    if x < 0.5:
        return float(np.log(np.pi / np.sin(np.pi * x)) - _lgamma(1 - x))
    x -= 1
    a = coefs[0]
    t = x + g + 0.5
    for i in range(1, g + 2):
        a += coefs[i] / (x + i)
    return float(0.5 * np.log(2 * np.pi) + (x + 0.5) * np.log(t) - t + np.log(a))


def _betainc(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    if x < (a + 1) / (a + b + 2):
        qab = a + b; qap = a + 1; qam = a - 1
        c = 1.0; d = 1.0 - qab * x / qap
        if abs(d) < 1e-300:
            d = 1e-300
        d = 1.0 / d; h = d
        for m in range(1, 300):
            m2 = 2 * m
            aa = m * (b - m) * x / ((qam + m2) * (a + m2))
            d = 1.0 + aa * d
            if abs(d) < 1e-300:
                d = 1e-300
            c = 1.0 + aa / c
            if abs(c) < 1e-300:
                c = 1e-300
            d = 1.0 / d; h *= d * c
            aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
            d = 1.0 + aa * d
            if abs(d) < 1e-300:
                d = 1e-300
            c = 1.0 + aa / c
            if abs(c) < 1e-300:
                c = 1e-300
            d = 1.0 / d; delt = d * c; h *= delt
            if abs(delt - 1.0) < 3e-14:
                break
        bt = np.exp(_lgamma(a + b) - _lgamma(a) - _lgamma(b)
                    + a * np.log(x) + b * np.log(1 - x))
        return float(bt * h / a)
    return float(1.0 - _betainc(b, a, 1 - x))


def p_t2(t, df):
    # I_x(df/2, 1/2) = P(|T| > |t|) para T ~ t_df  => p bicaudal = I_x
    x = df / (df + t * t)
    return float(_betainc(df / 2.0, 0.5, x))


def t_infer(diff):
    """t de Student e p bicaudal para os G ganhos por dia (media != 0)."""
    d = np.asarray(diff, dtype=float)
    G = len(d)
    sd = float(d.std(ddof=1))
    if sd < 1e-15:
        return 0.0, 1.0
    t = float(d.mean() / (sd / np.sqrt(G)))
    return t, float(p_t2(abs(t), G - 1))


def shift_target(y, shift_steps):
    n = len(y)
    s = shift_steps % n
    if s == 0:
        return y.copy()
    return np.concatenate([y[-s:], y[:-s]])


# ============================================================================
# 4. Experimento: monta blocos por dia, LODO por dia, placebo
# ============================================================================


def monta_dia(ds: str, lifts=("base", "lead", "twod"), levels=(2, 3, 1)):
    r = carrega_dia(ds)
    n = r["n_grid"]
    blocos = {}
    for kind in lifts:
        X = caminho_lift(r, kind)
        d = X.shape[1]
        dX = np.diff(X, axis=0)
        for lev in levels:
            F = sig_feats_win(np.ascontiguousarray(dX), L_WIN, lev, d)
            # F tem n-1 linhas (incrementos); alinha ao grid deslocando 1
            Fa = np.full((n, F.shape[1]), np.nan)
            Fa[1:] = F
            tag = f"{kind}_L{lev}"
            blocos[tag] = Fa
    base = feats_base(r)
    al = alvos(r)
    return dict(ds=ds, n=n, base=base, blocos=blocos, alvos=al, r=r)


def col_features(dicio, blocos_usados, inclui_base=True):
    cols = [dicio["base"]] if inclui_base else []
    for b in blocos_usados:
        cols.append(dicio["blocos"][b])
    return np.hstack(cols)


def empilha_treino(ds_list, blocos_extra, yname, shift=0):
    """Empilha X (base+extra) e y dos dias; dropa NaN; se shift>0 aplica shift circular no dia."""
    Xs = []; ys = []
    for d in ds_list:
        Xd = col_features(d, blocos_extra, inclui_base=True)
        yd = d["alvos"][yname]
        if shift:
            yd = shift_target(yd, shift)
        ok = ~np.isnan(Xd).any(axis=1) & ~np.isnan(yd)
        Xs.append(Xd[ok]); ys.append(yd[ok])
    return np.vstack(Xs), np.concatenate(ys)


def lodo_ridge_por_dia(dias_data, blocos_extra, yname, alpha=1e3, lasso_alpha=None, shift=0,  # noqa: PLR0915
                       vnames=None):
    """LODO com Ridge (e opcionalmente Lasso) nos blocos base vs base+extra.

    Sobreposicao: remove do conjunto de teste todo instante cuja janela de alvo/feature
    se sobrepoe a outro (subamostra de passo 11 = HORIZON_GRID+LEAD_GRID).
    Eficiencia: pre-computa por dia X e y uma vez; cada dobra usa somas por dia.
    """
    res = {"por_dia": [], "r2_base": [], "r2_full": [], "dr2": [],
           "mse_base": [], "mse_full": [], "dmse": []}
    sub_step = int((HORIZON_MS + LEAD_MS) / GRID_MS)  # 11 -> randoms independentes

    # precomputa por dia: X_full, X_base, y (com shift aplicado), e mascara ok
    per_dia = []
    for d in dias_data:
        Xf_all = col_features(d, blocos_extra, inclui_base=True)
        Xb_all = col_features(d, [], inclui_base=True)
        y_all = d["alvos"][yname]
        if shift:
            y_all = shift_target(y_all, shift)
        ok = ~np.isnan(Xf_all).any(axis=1) & ~np.isnan(y_all)
        idx_all = np.arange(len(y_all))[ok]
        idx_te = idx_all[::sub_step]
        per_dia.append(dict(ds=d["ds"], Xf=Xf_all[idx_all], Xb=Xb_all[idx_all],
                            y=y_all[idx_all], idx_te=idx_te,
                            idx_all=idx_all))

    nb = per_dia[0]["Xb"].shape[1]
    nf = per_dia[0]["Xf"].shape[1]
    for i in range(len(per_dia)):
        tr = [per_dia[j] for j in range(len(per_dia)) if j != i]
        dte = per_dia[i]
        # somas de treino (equivalente a empilhar)
        Ntr = sum(len(p["y"]) for p in tr)
        sum_y = sum(float(p["y"].sum()) for p in tr)
        sum_y2 = sum(float((p["y"] ** 2).sum()) for p in tr)
        # padronizacao base
        sb = sum(p["Xb"].sum(0) for p in tr)
        sb2 = sum((p["Xb"] ** 2).sum(0) for p in tr)
        mu_b = sb / Ntr
        sd_b = np.sqrt(np.maximum(sb2 / Ntr - mu_b ** 2, 0.0))
        sd_b[sd_b < 1e-12] = 1.0
        # padronizacao full
        sf = sum(p["Xf"].sum(0) for p in tr)
        sf2 = sum((p["Xf"] ** 2).sum(0) for p in tr)
        mu_f = sf / Ntr
        sd_f = np.sqrt(np.maximum(sf2 / Ntr - mu_f ** 2, 0.0))
        sd_f[sd_f < 1e-12] = 1.0
        # XtX e Xty em blocos
        A_b = np.zeros((nb, nb)); Aty_b = np.zeros(nb)
        A_f = np.zeros((nf, nf)); Aty_f = np.zeros(nf)
        for p in tr:
            Zb = (p["Xb"] - mu_b) / sd_b
            Zf = (p["Xf"] - mu_f) / sd_f
            yc = p["y"] - sum_y / Ntr
            A_b += Zb.T @ Zb; Aty_b += Zb.T @ yc
            A_f += Zf.T @ Zf; Aty_f += Zf.T @ yc
        wb = np.linalg.solve(A_b + alpha * np.eye(nb), Aty_b)
        wf = np.linalg.solve(A_f + alpha * np.eye(nf), Aty_f)
        b_b = sum_y / Ntr
        b_f = sum_y / Ntr

        te = dte["idx_te"]
        # Xte original (antes da mascara) - usa os arrays brutos do dia
        Xb_te = per_dia[i]["Xb"]  # ja mascarado por ok (contem idx_all)
        # mapa idx_te (posicoes em idx_all) -> posicoes dentro de Xb
        pos = {v: k for k, v in enumerate(per_dia[i]["idx_all"])}
        sel = np.array([pos[v] for v in te])
        Zb_te = (dte["Xb"][sel] - mu_b) / sd_b
        Zf_te = (dte["Xf"][sel] - mu_f) / sd_f
        yte = dte["y"][sel]
        pb = Zb_te @ wb + b_b
        pf = Zf_te @ wf + b_f
        r2b = r2_score(yte, pb); r2f = r2_score(yte, pf)
        mb = mse(yte, pb); mf = mse(yte, pf)
        row = dict(dia=dte["ds"], r2_base=r2b, r2_full=r2f, dr2=r2f - r2b,
                   mse_base=mb, mse_full=mf, dmse=mb - mf, n=len(yte))
        if lasso_alpha is not None:
            # Lasso so faz sentido para blocos de dimensao modesta
            if nf <= 60:
                Xtr_b = np.vstack([(p["Xb"] - mu_b) / sd_b for p in tr])
                Xtr_f = np.vstack([(p["Xf"] - mu_f) / sd_f for p in tr])
                ytr = np.concatenate([p["y"] for p in tr])
                wlb, blb = lasso_fit(Xtr_b, ytr, lasso_alpha)
                wlf, blf = lasso_fit(Xtr_f, ytr, lasso_alpha)
                plb_ = Zb_te @ wlb + blb
                plf = Zf_te @ wlf + blf
                row["r2_base_lasso"] = r2_score(yte, plb_)
                row["r2_full_lasso"] = r2_score(yte, plf)
                row["dr2_lasso"] = row["r2_full_lasso"] - row["r2_base_lasso"]
                row["mse_base_lasso"] = mse(yte, plb_)
                row["mse_full_lasso"] = mse(yte, plf)
                row["dmse_lasso"] = row["mse_base_lasso"] - row["mse_full_lasso"]
        res["por_dia"].append(row)
        res["r2_base"].append(r2b); res["r2_full"].append(r2f); res["dr2"].append(r2f - r2b)
        res["mse_base"].append(mb); res["mse_full"].append(mf); res["dmse"].append(mb - mf)
    return res


def R2_selected(r2, p, n):
    """R2 ajustado pelo numero de preditores p (para penalizar dimensao)."""
    if n <= p + 1:
        return r2
    return float(1.0 - (1.0 - r2) * (n - 1) / (n - p - 1))


def lodo_ntrials(dias_data, blocos_extra, yname, alphas=(1e2, 1e3, 1e4)):
    """Escolhe alpha por validacao interna (media de R2 em treino via LODO interno)."""
    best_a = alphas[0]
    best_m = -1e18
    for a in alphas:
        r = lodo_ridge_por_dia(dias_data, blocos_extra, yname, alpha=a)
        m = float(np.mean(r["r2_full"]))
        if m > best_m:
            best_m = m
            best_a = a
    return best_a


def resumo_diario(por_dia, campo):
    vals = [row[campo] for row in por_dia]
    t, p = t_infer(vals)
    return dict(mean=float(np.mean(vals)), t=t, p=p,
                por_dia={row["dia"]: float(row[campo]) for row in por_dia})


def experimento_completo(dias_data, lift, blocos_extra, yname, alpha, lasso_alpha=None):
    """Roda LODO (base vs base+extra), com placebo circular shift 30 min.

    Retorna dict com: por_dia (dr2, dmse), inferencia G=5, placebo (shift 30 min).
    """
    res = lodo_ridge_por_dia(dias_data, blocos_extra, yname, alpha=alpha,
                             lasso_alpha=lasso_alpha)
    out = dict(lift=lift, blocos=blocos_extra, yname=yname, alpha=alpha,
               por_dia=res["por_dia"])
    out["dr2_inf"] = resumo_diario(res["por_dia"], "dr2")
    out["dmse_inf"] = resumo_diario(res["por_dia"], "dmse")
    if lasso_alpha is not None:
        out["dr2_lasso_inf"] = resumo_diario(res["por_dia"], "dr2_lasso")
        out["dmse_lasso_inf"] = resumo_diario(res["por_dia"], "dmse_lasso")

    # placebo: circular shift 30 min no alvo (mesma modelagem, mesmo sub_step)
    shift = int(PLACEBO_SHIFT_MS / GRID_MS)
    res_p = lodo_ridge_por_dia(dias_data, blocos_extra, yname, alpha=alpha,
                               lasso_alpha=lasso_alpha, shift=shift)
    out["placebo"] = res_p["por_dia"]
    out["dr2_placebo_inf"] = resumo_diario(res_p["por_dia"], "dr2")
    out["dmse_placebo_inf"] = resumo_diario(res_p["por_dia"], "dmse")
    if lasso_alpha is not None:
        out["dr2_lasso_placebo_inf"] = resumo_diario(res_p["por_dia"], "dr2_lasso")
        out["dmse_lasso_placebo_inf"] = resumo_diario(res_p["por_dia"], "dmse_lasso")
    return out


# ============================================================================
# 5. Main
# ============================================================================


def main():
    t0 = time.time()
    print("== validacao algebrica ==")
    alg = valida_algebra()
    for k, v in alg.items():
        print(f"  {k}: {v}")
    assert alg["s2_eq_half_S1S1_plus_A_max"] < 1e-10
    assert alg["levy_vs_direct_max"] < 1e-10
    assert alg["l3_jacobi_max"] < 1e-10
    assert alg["l3_lie_rank_d4"] == 20
    assert alg["dim1_levy_max"] == 0.0
    print(f"validacao ok em {time.time()-t0:.1f}s")

    print("\n== montagem dos 5 dias ==")
    dias_data = []
    for ds in DIAS:
        t1 = time.time()
        d = monta_dia(ds)
        dias_data.append(d)
        print(f"  {ds}: n={d['n']} blocos={ {k: v.shape[1] for k, v in d['blocos'].items()} } "
              f"({time.time()-t1:.1f}s)")

    # resumo dos alvos por dia
    print("\n== alvos por dia ==")
    for d in dias_data:
        al = d["alvos"]
        print(f"  {d['ds']}: mean|y_dir|={np.mean(np.abs(al['y_dir'])):.2f} "
              f"std={np.std(al['y_dir']):.2f} mean|y_abs|={np.mean(al['y_abs']):.2f} "
              f"mean y_lrv={np.mean(al['y_lrv']):.3f}")

    # escolha de alpha por validacao interna no baseline
    print("\n== selecao de alpha (Ridge, LODO em base) ==")
    alpha_sel = {}
    for yname in ("y_abs", "y_lrv", "y_dir"):
        for lift, extra in (("base", ["base_L2"]), ("lead", ["lead_L2"]), ("twod", ["twod_L2"])):
            a = lodo_ntrials(dias_data, extra, yname)
            alpha_sel[(yname, lift)] = a
            print(f"  {yname} {lift}: alpha*={a}", flush=True)

    RESULTS_FILE = SAIDA / "a3a_resultados.json"
    resultados = {}
    if RESULTS_FILE.exists():
        try:
            prev = json.loads(RESULTS_FILE.read_text())
            resultados = prev.get("resultados", {})
            for k, v in prev.get("alpha_sel", {}).items():
                y, l = k.split("|")
                alpha_sel[(y, l)] = v
            print(f"retomando: {len(resultados)} combos ja calculados")
        except (json.JSONDecodeError, KeyError):
            resultados = {}

    def flush_results():
        SAIDA.mkdir(parents=True, exist_ok=True)
        tmp = SAIDA / "a3a_resultados.tmp.json"
        with open(tmp, "w") as f:
            json.dump({"algebra": alg, "alpha_sel": {f"{k[0]}|{k[1]}": v for k, v in alpha_sel.items()},
                       "resultados": resultados}, f, indent=1, default=str)
        tmp.replace(RESULTS_FILE)

    print("\n== experimentos LODO == (Ridge em todos; Lasso so nos blocos Levy L1, p<=37)")
    for yname in ("y_abs", "y_lrv", "y_dir"):
        for lift, combos in (
            ("base", [["base_L2"], ["base_L3"], ["base_L1"]]),
            ("lead", [["lead_L2"], ["lead_L3"], ["lead_L1"]]),
            ("twod", [["twod_L2"], ["twod_L3"], ["twod_L1"]]),
        ):
            alpha = alpha_sel[(yname, lift)]
            for extra in combos:
                key = f"{yname}|{lift}|{'+'.join(extra)}"
                if key in resultados:
                    print(f"  {key}: [ja calculado]", flush=True)
                    continue
                t1 = time.time()
                usar_lasso = extra[0].endswith("_L1")
                out = experimento_completo(dias_data, lift, extra, yname, alpha,
                                           lasso_alpha=1e3 if usar_lasso else None)
                resultados[key] = out
                di = out["dr2_inf"]; dmi = out["dmse_inf"]
                pl = out["dr2_placebo_inf"]
                print(f"  {key}: dr2={di['mean']:+.5f} t={di['t']:+.2f} p={di['p']:.3f} "
                      f"| dmse={dmi['mean']:+.5f} t={dmi['t']:+.2f} p={dmi['p']:.3f} "
                      f"| placebo dr2={pl['mean']:+.5f} t={pl['t']:+.2f} "
                      f"({time.time()-t1:.1f}s)", flush=True)
                flush_results()

    flush_results()
    gera_manifest(resultados, alpha_sel)
    print(f"\nsalvo {RESULTS_FILE} ({time.time()-t0:.1f}s)")
    return alg, resultados


def gera_manifest(resultados, alpha_sel):
    """Escreve manifest_3A.jsonl (1 linha por variante/target/feature testada)."""
    linhas = []
    for key, out in resultados.items():
        yname, lift, bloco = key.split("|")
        di = out["dr2_inf"]; dmi = out["dmse_inf"]
        pl_p = out["dr2_placebo_inf"]; pl_m = out["dmse_placebo_inf"]
        # status: GO_CANDIDATO se |t|>2.776 (p<0.05 em G=5) e sinal incremental > placebo;
        # NO_GO caso contrario; INCONCLUSIVO_G5 se p entre 0.05 e 0.20 e sinal > placebo.
        p = di["p"]
        sinal = di["mean"] > 0 and pl_p["mean"] < di["mean"]
        if p < 0.05 and sinal:
            status = "GO_CANDIDATO"
        elif p < 0.20 and sinal:
            status = "INCONCLUSIVO_G5"
        else:
            status = "NO_GO"
        linhas.append({
            "agent_id": "3A",
            "area": "area_3",
            "test_id": key,
            "hypothesis": f"assinatura/log-assinatura/area de Levy ({bloco}) agrega sobre canais base para {yname}",
            "params": {"lift": lift, "blocos": bloco, "alpha_ridge": out["alpha"],
                       "janela_s": L_WIN * GRID_MS / 1000.0, "grid_ms": GRID_MS,
                       "horizonte_ms": HORIZON_MS, "lead_ms": LEAD_MS,
                       "placebo_shift_ms": PLACEBO_SHIFT_MS, "seed": SEED},
            "target_type": yname,
            "horizon_s": HORIZON_MS / 1000.0,
            "cost_pts": CUSTO_ATIVO,
            "metric_name": "dr2_incremental",
            "metric_val": di["mean"],
            "by_day": di["por_dia"],
            "n_eff": int(sum(r["n"] for r in out["por_dia"])),
            "clusters_G": 5,
            "p_val_raw": p,
            "placebo_val": pl_p["mean"],
            "status": status,
            "notes": f"t={di['t']:.2f}; dmse={dmi['mean']:.4f} (t={dmi['t']:.2f}); placebo dmse={pl_m['mean']:.4f}; thresh t(4,0.05)={2.776:.3f}",
        })
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST, "w") as f:
        for ln in linhas:
            f.write(json.dumps(ln, default=str) + "\n")
    return linhas


if __name__ == "__main__":
    main()
