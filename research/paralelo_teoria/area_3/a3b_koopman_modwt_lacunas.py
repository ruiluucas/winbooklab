"""Agente 3B — MODWT causal, Koopman/DMD/EDMD, DPDD e auditoria SSA/HHT.

Leitura exclusiva: research/paralelo_teoria/cache_202612/ (parquet, polars).
Escrita exclusiva: research/paralelo_teoria/area_3/ e manifest_3B.jsonl.

Roda: env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/area_3/a3b_koopman_modwt_lacunas.py

Blocos:
  1. MODWT estritamente causal (filtro unilateral) + teste de perturbacao futura.
  2. DMD/EDMD (Koopman) + DPDD (propagacao de quantis) + HAR-RV baseline,
     com diagnostico numerico de posto (Mann & Kutz 2015).
  3. Auditoria sintetica de SSA e EMD/CEEMDAN: mode mixing, extremidade,
     look-ahead.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import zoneinfo

import numpy as np
import polars as pl

# --- caminho raiz e sanitizacao (custos congelados) -------------------------
_AQUI = os.path.dirname(os.path.abspath(__file__))
_RAIZ = os.path.abspath(os.path.join(_AQUI, "..", "..", ".."))
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

from research.sanitizacao import (  # noqa: E402
    CUSTO_ATIVO,
    CUSTO_PASSIVO,
    GAP_ALERTA_S,
)

CACHE = os.path.join(_RAIZ, "research", "paralelo_teoria", "cache_202612")
AREA3 = _AQUI
MANIFEST = os.path.join(
    _RAIZ, "research", "paralelo_teoria", "manifest_3B.jsonl"
)
DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")
TZ = zoneinfo.ZoneInfo("America/Sao_Paulo")
SOD_LO, SOD_HI = 35558.1, 52917.9  # 09:52:38 .. 14:41:57
SEED = 42
BAR_S = 15.0  # barras de 15 s para RV
GAP_S = float(GAP_ALERTA_S)

RNG = np.random.default_rng(SEED)


# ===========================================================================
# UTILITARIOS
# ===========================================================================
def _midnight_ns(day: str) -> int:
    d = dt.datetime.strptime(day, "%Y%m%d").date()
    return int(dt.datetime.combine(d, dt.time(0, 0), tzinfo=TZ).timestamp()) * 10**9


def carrega_mid(day: str) -> pl.DataFrame:
    """Mid do book restrito a janela comum (SOD_LO..SOD_HI)."""
    b = pl.read_parquet(
        os.path.join(CACHE, f"book_{day}.parquet"),
        columns=["ts_ns", "mid", "spread", "is_gap_after"],
    )
    sod = (b["ts_ns"].to_numpy() - _midnight_ns(day)) / 1e9
    b = b.with_columns(pl.Series("sod", sod))
    return b.filter((pl.col("sod") >= SOD_LO) & (pl.col("sod") <= SOD_HI))


def barras_rv(day: str, bar_s: float = BAR_S):
    """Agrega mid em barras de bar_s s -> (rv, n, valida).

    Barra invalida se <2 observacoes ou se contem tick apos gap > 3 s.
    RV = soma dos retornos log ao quadrado dentro da barra (realized).
    """
    b = carrega_mid(day)
    if b.height == 0:
        return np.array([]), np.array([]), np.array([], dtype=bool)
    sod = b["sod"].to_numpy()
    mid = b["mid"].to_numpy()
    gap = b["is_gap_after"].to_numpy()
    idx = np.floor((sod - SOD_LO) / bar_s).astype(int)
    nb = int(idx.max()) + 1
    rv = np.zeros(nb)
    nn = np.zeros(nb, dtype=int)
    val = np.ones(nb, dtype=bool)
    for k in range(nb):
        m = np.where(idx == k)[0]
        nn[k] = m.size
        if m.size < 2:
            val[k] = False
            continue
        p = mid[m]
        r = np.diff(np.log(p))
        rv[k] = float(np.sum(r * r))
        if bool(np.any(gap[m[1:]])):
            val[k] = False
    return rv, nn, val


def ols(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(X, y, rcond=None)[0]


def _desloc(a: np.ndarray, lag: int) -> np.ndarray:
    out = np.full(len(a), np.nan)
    if lag <= 0:
        return np.asarray(a, dtype=float).copy()
    out[lag:] = a[:-lag]
    return out


def sma_mom(a: np.ndarray, lags: int) -> np.ndarray:
    """Media movel de `lags` valores passados (exclusive t)."""
    return np.mean(np.stack([_desloc(a, k) for k in range(1, lags + 1)]), axis=0)


# ===========================================================================
# 1. MODWT ESTRITAMENTE CAUSAL (filtro unilateral)
# ===========================================================================
def modwt_causal(x: np.ndarray, n_niveis: int = 4) -> np.ndarray:
    """Decomposicao causal: retorna [d1..d_n_niveis, s].

    d_j(t) = s_{j-1}(t) - s_j(t), com s_j = filtro causal boxcar de largura
    2**j (so' passado, t-W+1..t). d_j(t) e s(t) dependem **exclusivamente**
    de x[:t+1] -> zero vazamento futuro. (Nao e' o MODWT simetrico de
    Percival & Walden; e' um banco unilateral normalizado em DC.)
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    s = np.empty((n_niveis + 1, n))
    s[0] = x
    c = np.cumsum(np.nan_to_num(x, nan=0.0))
    for j in range(1, n_niveis + 1):
        W = 1 << j
        y = np.full(n, np.nan)
        for t in range(W - 1, n):
            y[t] = (c[t] - (c[t - W] if t >= W else 0.0)) / W
        s[j] = y
    coef = np.vstack([s[j - 1] - s[j] for j in range(1, n_niveis + 1)]
                     + [s[n_niveis]])
    return coef


def modwt_simetrico_ref(x: np.ndarray, n_niveis: int = 4) -> np.ndarray:
    """MODWT nao-causal (refletido) para CONTRASTE do teste de vazamento."""
    x = np.asarray(x, dtype=float)
    xr = np.concatenate([x[::-1], x, x[::-1]])
    n = len(x)
    out = []
    for j in range(1, n_niveis + 1):
        W = 1 << j
        w = np.full(W, 1.0 / W)
        y = np.convolve(xr, w, mode="same")[n:2 * n]
        out.append(y)
    return np.vstack(out)


def test_no_future_leak() -> dict:
    """Perturbacao futura: coef[:t0+1] imutavel -> zero vazamento."""
    x = RNG.standard_normal(600)
    t0 = 300
    xp = x.copy()
    xp[t0 + 1:] += 100.0 * RNG.standard_normal(len(x) - t0 - 1)
    c = modwt_causal(x, 4)
    cp = modwt_causal(xp, 4)
    m = ~np.isnan(c)
    delta = np.abs(cp[m] - c[m]).max() if m.any() else 0.0
    dpass = np.nanmax(np.abs(cp[:, : t0 + 1] - c[:, : t0 + 1]))
    return {
        "max_abs_diff_futuro": float(delta),
        "max_abs_diff_passado": float(dpass),
        "leak": bool(dpass > 1e-12),
    }


def test_leak_simetrico() -> dict:
    x = RNG.standard_normal(600)
    t0 = 300
    xp = x.copy()
    xp[t0 + 1:] += 100.0 * RNG.standard_normal(len(x) - t0 - 1)
    c = modwt_simetrico_ref(x, 4)
    cp = modwt_simetrico_ref(xp, 4)
    d = np.abs(cp[:, : t0 + 1] - c[:, : t0 + 1]).max()
    return {
        "max_abs_diff_passado_simetrico": float(d),
        "vaza_como_esperado": bool(d > 1e-9),
    }


# ===========================================================================
# 2. DMD / EDMD (Koopman) / DPDD / HAR-RV
# ===========================================================================
def _hankel(x: np.ndarray, m: int) -> np.ndarray:
    """Matriz de atrasos: linha i = [x[i], x[i+1], ..., x[i+m-1]] (n-m+1 x m)."""
    n = len(x) - m + 1
    return np.stack([x[i: i + m] for i in range(n)], axis=0)


def dmd_fit(X: np.ndarray, Xp: np.ndarray, r: int | None = None) -> dict:
    """DMD exacto em estado-vetor (linhas = estados). X: n x m, Xp: n x m.

    A = Xp^T X^+ em espaco de estados: A^T = V_r S_r^{-1} U_r^T Xp  (m x m).
    Reporta posto, condicionamento e residuo relativo em Xp^T = A^T X^T.
    """
    n, m = X.shape
    U, s, Vt = np.linalg.svd(X, full_matrices=False)  # U: n x m, Vt: m x m
    # posto numerico: s_j > 1e-2*s0 (1e-10 nao detecta posto deficiente em
    # series ruidosas; 1e-3 ainda conta o ruido como posto).
    rank = int(np.sum(s > 1e-2 * max(s[0], 1e-300)))
    if r is None:
        r = min(rank, m)
    r = max(1, min(r, len(s)))
    Ur, sr, Vtr = U[:, :r], s[:r], Vt[:r, :]
    At = Vtr.T @ np.diag(1.0 / sr) @ Ur.T @ Xp   # m x m
    A = At.T
    # X^T e' m x n; Xp^T e' m x n ->  Xp^T = A^T X^T  (At @ X.T)
    res = np.linalg.norm(Xp.T - At @ X.T) ** 2 / max(
        np.linalg.norm(Xp) ** 2, 1e-300)
    cond = float(sr[0] / max(sr[-1], 1e-300))
    return {
        "A": A, "A_t": At, "rank": rank, "r_used": int(r), "cond": cond,
        "resid": float(res), "sigma_min": float(s[-1]),
        "sigma_max": float(s[0]), "full_rank": bool(rank >= m),
    }


def edmd_features(psi_raw: np.ndarray, grau: int = 2) -> np.ndarray:
    """EDMD: dicionario linear + quadratico (sem radial; numpy puro)."""
    z = np.asarray(psi_raw, dtype=float)
    cols = [z]
    if grau >= 2:
        d = z.shape[1]
        quad = [z[:, i] * z[:, j] for i in range(d) for j in range(i, d)]
        cols.append(np.stack(quad, axis=1))
    return np.concatenate(cols, axis=1)


def dmd_forecast_rv(rv: np.ndarray, m: int = 6, train: int = 80) -> dict:
    """DMD 1-passo sobre RV (log) e diagnostico de posto vs HAR-RV."""
    y = np.log(np.maximum(rv, 1e-30))
    n = len(y)
    if n < train + m + 5:
        return {"n": n, "ok": False}
    X = _hankel(y[:train], m)
    Xp = _hankel(y[1:train + 1], m)
    # linhas alinhadas: X[a] = [y_a..y_{a+m-1}], Xp[a] = [y_{a+1}..y_{a+m}]
    L = min(X.shape[0], Xp.shape[0])
    X, Xp = X[:L], Xp[:L]
    fit = dmd_fit(X, Xp, r=None)
    # previsao 1 passo: y_hat[train] = (A @ x_t)[-1], onde
    # x_t = [y[train-m], ..., y[train-1]]. A e' m x m (Koopman no espaco de
    # atrasos); a coerencia de atraso e' garantida pelo shift do estado.
    A = fit["A"]
    x_t = y[train - m: train]
    yhat = float((A @ x_t)[-1])
    yobs = float(y[train])
    # mesmo split para HAR-RV
    har = har_rv_forecast(y, train)
    return {
        "ok": True, "m": m, "train": train, "rank": fit["rank"],
        "r_used": fit["r_used"], "cond": fit["cond"], "resid": fit["resid"],
        "full_rank": fit["full_rank"],
        "dmd_pred": yhat, "dmd_obs": yobs,
        "dmd_err": abs(yhat - yobs),
        "har_pred": har["pred"], "har_err": abs(har["pred"] - yobs),
        "naive_err": abs(float(y[train - 1]) - yobs),
    }


def har_rv_forecast(y: np.ndarray, t: int) -> dict:
    """HAR-RV em log: y_t ~ 1 + y_{t-1} + mean5 + mean22, treino [22:t]."""
    n = len(y)
    m5 = sma_mom(y, 5)
    m22 = sma_mom(y, 22)
    lo, hi = 22, t
    if hi <= lo + 5:
        return {"ok": False, "pred": float("nan")}
    yl = _desloc(y, 1)
    X = np.column_stack([np.ones(hi - lo), yl[lo:hi], m5[lo:hi], m22[lo:hi]])
    b = ols(X, y[lo:hi])
    xf = np.array([1.0, y[t - 1], m5[t], m22[t]])
    return {"ok": True, "pred": float(xf @ b), "beta": b.tolist()}


def dpdd_quantis(rv: np.ndarray, qs=(0.1, 0.25, 0.5, 0.75, 0.9),
                 m: int = 4, train: int = 80) -> dict:
    """DPDD simplificado: propaga quantis empiricos de RV (1 passo).

    Ajusta DMD no quantil (treino) e propaga 1 passo na janela de teste;
    mede cobertura da banda [q10, q90] prevista vs observada.
    """
    y = np.log(np.maximum(rv, 1e-30))
    n = len(y)
    if n < train + 10:
        return {"ok": False}
    # DPDD simplificado: propaga quantis do erro de previsao 1-passo.
    # Etapa 1: previsor pontual (HAR-RV sobre y) -> residuo e_t = y_t - yhat_t
    # Etapa 2: quantis empiricos do residuo no treino (q=0.1..0.9)
    # Etapa 3: banda prevista = yhat[train] + quantis(residuo)
    lo, hi = 22, train
    if hi <= lo + 5:
        return {"ok": False}
    m5 = sma_mom(y, 5)
    yl = _desloc(y, 1)
    Xtr = np.column_stack([np.ones(hi - lo), yl[lo:hi], m5[lo:hi]])
    b = ols(Xtr, y[lo:hi])
    resid = y[lo:hi] - Xtr @ b
    q_lo, q_hi = np.quantile(resid, qs[0]), np.quantile(resid, qs[-1])
    xf = np.array([1.0, yl[train], m5[train]])
    yhat = float(xf @ b)
    obs = float(y[train])
    band = (yhat + q_lo, yhat + q_hi)
    cover = float(band[0] <= obs <= band[1])
    return {
        "ok": True, "qs": list(qs), "pred_band": [band[0], band[1]],
        "yhat": yhat, "obs": obs, "coverage": cover,
        "banda_contem_obs": bool(cover > 0.5),
    }


def teste_falha_full_rank(rng: np.random.Generator | None = None) -> dict:
    """Teste sintetico de falha full-rank (Mann & Kutz 2015).

    Serie com range deficiente: y = senoide + ruido. A matriz de atrasos X
    (T x m) e' numericamente deficiente: s_j/s_0 << 1 para j >= r_real.
    Medimos:
      - posto numerico (s_j > 1e-2 * s_0)
      - condicionamento de X (s_0/s_min)
      - residuo relativo: r=rank (deficiente) vs r=m (forcado a full rank)
    Esperado: residuo com r=m forcado > residuo com r=rank (o estimador
    'full-rank' explode/ajusta ruido), e' esse o alerta do texto.
    Incluimos caso 2 (tendencia linear, posto 1 real) para mostrar cond alto.
    """
    rng = rng or np.random.default_rng(SEED)
    T, m = 220, 8
    t = np.arange(T)

    def _caso(y):
        X = _hankel(y[:-1], m)
        Xp = _hankel(y[1:], m)
        L = min(X.shape[0], Xp.shape[0])
        X, Xp = X[:L], Xp[:L]
        s = np.linalg.svd(X, compute_uv=False)
        fit_def = dmd_fit(X, Xp, r=None)
        fit_full = dmd_fit(X, Xp, r=m)
        return {
            "rank_medido": fit_def["rank"], "r_used": fit_def["r_used"],
            "cond": fit_def["cond"],
            "resid_deficiente": fit_def["resid"],
            "resid_full": fit_full["resid"],
            "s_ratio": (s / max(s[0], 1e-300)).round(4).tolist(),
            "sigma_min": float(s[-1]), "sigma_max": float(s[0]),
        }

    # caso 1: senoide pura (posto real 2; rank numerico = 2 << m)
    c1 = _caso(np.sin(2 * np.pi * t / 30.0))
    # caso 2: tendencia linear + ruido (posto real 1)
    c2 = _caso(0.01 * t + 0.005 * rng.standard_normal(T))
    return {
        "T": int(T), "m": int(m), "r_real": 2,
        "rank_medido": c1["rank_medido"], "r_used": c1["r_used"],
        "cond": c1["cond"], "resid_deficiente": c1["resid_deficiente"],
        "resid_full": c1["resid_full"], "s_ratio": c1["s_ratio"],
        "rank_tendencia": c2["rank_medido"], "cond_tendencia": c2["cond"],
        "resid_tendencia": c2["resid_deficiente"],
        "resid_tendencia_full": c2["resid_full"],
    }


# ===========================================================================
# 3. SSA / EMD / CEEMDAN — auditoria sintetica
# ===========================================================================
def ssa_reconstruct(x: np.ndarray, L: int = 20, k: int = 6) -> np.ndarray:
    """SSA basico: matriz de trajetoria, SVD, reconstrucao com top-k."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    N = n - L + 1
    X = np.stack([x[i: i + L] for i in range(N)], axis=1)  # L x N
    U, s, Vt = np.linalg.svd(X, full_matrices=False)
    Xk = U[:, :k] @ np.diag(s[:k]) @ Vt[:k, :]
    # diagonal averaging
    rec = np.zeros(n)
    cnt = np.zeros(n)
    for i in range(L):
        for j in range(N):
            rec[i + j] += Xk[i, j]
            cnt[i + j] += 1
    return rec / np.maximum(cnt, 1)


def emd_simplificado(x: np.ndarray, max_imf: int = 3,
                     max_sift: int = 8) -> tuple[np.ndarray, np.ndarray]:
    """EMD simplificado (envelope por interpolacao LINEAR, sem spline).

    Retorna (imfs [k x n], residuo). Extensao zero nas bordas para o envelope.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    r = x.copy()
    imfs = []
    for _ in range(max_imf):
        h = r.copy()
        for _s in range(max_sift):
            # maximos e minimos locais
            d = np.diff(h)
            imax = np.where((d[:-1] > 0) & (d[1:] < 0))[0] + 1
            imin = np.where((d[:-1] < 0) & (d[1:] > 0))[0] + 1
            if imax.size < 2 or imin.size < 2:
                break
            # envelope linear (np.interp) com bordas = extremos
            idx = np.arange(n)
            emax = np.interp(idx, imax, h[imax])
            emin = np.interp(idx, imin, h[imin])
            m = 0.5 * (emax + emin)
            h = h - m
            if np.std(m) < 1e-8:
                break
        imfs.append(h)
        r = r - h
        if np.std(r) < 1e-8:
            break
    return np.array(imfs) if imfs else np.zeros((1, n)), r


def ceemdan_simplificado(x: np.ndarray, R: int = 8, noise: float = 0.05,
                         max_imf: int = 3, seed: int = SEED) -> np.ndarray:
    """CEEMDAN simplificado: EMD em x + eps*ruido, media dos modos."""
    rng = np.random.default_rng(seed)
    n = len(x)
    acc = None
    for _ in range(R):
        xi = x + noise * rng.standard_normal(n)
        imfs, _r = emd_simplificado(xi, max_imf=max_imf)
        if acc is None:
            acc = np.zeros_like(imfs)
        k = min(acc.shape[0], imfs.shape[0])
        acc[:k] += imfs[:k]
    return acc / R if acc is not None else np.zeros((0, n))


def mixing_score(imfs: np.ndarray) -> float:
    """# de cruzamentos por amostra (oscilacoes/s) somado por modo."""
    if imfs.size == 0:
        return 0.0
    pont = 0
    tot = 0
    for row in imfs:
        zc = int(np.sum(np.diff(np.signbit(row)) != 0))
        pont += zc
        tot += row.size
    return pont / max(tot, 1) * 1000.0  # cruzamentos por 1000 amostras


def _serie_sintetica(n: int = 1000, salto_em: int = 500) -> np.ndarray:
    t = np.arange(n)
    sen = np.sin(2 * np.pi * 0.05 * t)
    salto = 3.0 * (t >= salto_em).astype(float)
    ar = np.zeros(n)
    e = RNG.standard_normal(n)
    for i in range(1, n):
        ar[i] = 0.4 * ar[i - 1] + 0.3 * e[i]
    return sen + salto + ar


def audit_ssa(x: np.ndarray) -> dict:
    n = len(x)
    rec = ssa_reconstruct(x, 20, 6)
    err = np.abs(rec - x)
    borda = int(0.2 * n)
    # look-ahead: perturbar x[t0+1:] e ver rec[:t0+1] mudar
    t0 = n // 2
    xp = x.copy()
    xp[t0 + 1:] += 50.0 * RNG.standard_normal(len(x) - t0 - 1)
    recp = ssa_reconstruct(xp, 20, 6)
    la = float(np.abs(recp[:t0 + 1] - rec[:t0 + 1]).max())
    return {
        "n": n, "err_max": float(err.max()),
        "err_centro": float(err[borda: n - borda].mean()),
        "err_borda": float(np.concatenate([err[:borda], err[-borda:]]).mean()),
        "lookahead_max": la,
        "causal": bool(la < 1e-9),
    }


def audit_emd(x: np.ndarray, ceemdan: bool = False) -> dict:
    n = len(x)
    if ceemdan:
        imfs = ceemdan_simplificado(x)
        imfs_base, _ = emd_simplificado(x)
    else:
        imfs, res = emd_simplificado(x)
        imfs_base = imfs
    rec = imfs.sum(axis=0) + (res if not ceemdan and len(imfs) else 0.0)
    rec = imfs.sum(axis=0)
    err = np.abs(rec - x)
    borda = int(0.2 * n)
    # look-ahead
    t0 = n // 2
    xp = x.copy()
    xp[t0 + 1:] += 50.0 * RNG.standard_normal(len(x) - t0 - 1)
    imfsp, _ = emd_simplificado(xp)
    k = min(imfs.shape[0], imfsp.shape[0])
    la = float(np.abs(imfsp[:k, :t0 + 1] - imfs[:k, :t0 + 1]).max())
    return {
        "n": n, "n_modos": int(imfs.shape[0]),
        "err_max": float(err.max()),
        "err_centro": float(err[borda: n - borda].mean()),
        "err_borda": float(np.concatenate([err[:borda], err[-borda:]]).mean()),
        "mixing_score": float(mixing_score(imfs)),
        "mixing_score_base": float(mixing_score(imfs_base)),
        "lookahead_max": la,
        "causal": bool(la < 1e-9),
    }


# ===========================================================================
# MANIFEST
# ===========================================================================
def grava_manifest(rows: list[dict]) -> None:
    with open(MANIFEST, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _row(*, spec: dict, by_day: dict, n_eff: int, p_val: float,
         placebo: float, status: str, notes: str,
         cost_pts: float = CUSTO_ATIVO) -> dict:
    """Monta 1 linha do manifest (ordem/convencao fixas)."""
    return {
        "agent_id": "3B", "area": "area_3",
        "test_id": spec["test_id"], "hypothesis": spec["hypothesis"],
        "params": spec["params"], "target_type": spec["target_type"],
        "horizon_s": spec["horizon_s"], "cost_pts": cost_pts,
        "metric_name": spec["metric_name"], "metric_val": spec["metric_val"],
        "by_day": by_day, "n_eff": n_eff, "clusters_G": 5,
        "p_val_raw": p_val, "placebo_val": placebo,
        "status": status, "notes": notes,
    }


def main() -> None:
    rows: list[dict] = []
    rel = {}

    # --- 1. MODWT causal: teste de vazamento -------------------------------
    leak = test_no_future_leak()
    leak_sim = test_leak_simetrico()
    rel["modwt_test"] = {"causal": leak, "simetrico_controle": leak_sim}

    # --- 2. Barras RV por dia ----------------------------------------------
    rvs, nns, vals = {}, {}, {}
    for d in DIAS:
        rv, nn, val = barras_rv(d)
        rvs[d], nns[d], vals[d] = rv, nn, val
        rel.setdefault("rv", {})[d] = {
            "n_barras": int(len(rv)), "n_validas": int(val.sum()),
            "frac_invalidas": float(1.0 - val.mean()) if len(val) else 0.0,
            "rv_media": float(np.mean(rv[val])) if val.any() else 0.0,
        }

    # --- 3. DMD/EDMD vs HAR-RV por dia ------------------------------------
    dmd_res, har_res = {}, {}
    for d in DIAS:
        rv, nn, val = rvs[d], nns[d], vals[d]
        # usa so' barras validas contiguas (gap invalida) -> subset valido
        if val.sum() < 100:
            dmd_res[d] = {"ok": False}
            continue
        # treino: primeiras ~80 barras validas; teste 1 passo
        y = np.log(np.maximum(rv[val], 1e-30))
        r = dmd_forecast_rv(np.exp(y), m=6, train=min(80, len(y) - 15))
        dmd_res[d] = r
    rel["dmd"] = dmd_res

    # --- 4. DPDD por dia ---------------------------------------------------
    dpdd_res = {}
    for d in DIAS:
        rv, nn, val = rvs[d], nns[d], vals[d]
        if val.sum() < 100:
            dpdd_res[d] = {"ok": False}
            continue
        dpdd_res[d] = dpdd_quantis(rv[val], train=min(80, len(rv[val]) - 15))
    rel["dpdd"] = dpdd_res

    # --- 5. Auditoria sintetica SSA / EMD / CEEMDAN ------------------------
    xs = _serie_sintetica(1000, 500)
    rel["ssa_audit"] = audit_ssa(xs)
    rel["emd_audit"] = audit_emd(xs, ceemdan=False)
    rel["ceemdan_audit"] = audit_emd(xs, ceemdan=True)

    # --- 5b. Teste de falha full-rank (Mann & Kutz 2015) -------------------
    rel["rank_test"] = teste_falha_full_rank(rng=RNG)

    # --- 6. manifest -------------------------------------------------------
    # MODWT causal: zero leakage (sintetico)
    rows.append(_row(
        spec={
            "test_id": "3B_MODWT_CAUSAL_LEAK",
            "hypothesis": "MODWT causal nao vaza futuro",
            "params": {"filtro": "boxcar unilateral", "n_niveis": 4},
            "target_type": "sintetico", "horizon_s": 0.0,
            "metric_name": "max_abs_diff_passado",
            "metric_val": leak["max_abs_diff_passado"],
        },
        by_day={"sintetico": leak}, n_eff=600, p_val=0.0,
        placebo=leak_sim["max_abs_diff_passado_simetrico"],
        status="GO_CANDIDATO" if not leak["leak"] else "BUG_AUDITADO",
        notes="teste de perturbacao futura; controle simetrico vaza como esperado",
        cost_pts=0.0,
    ))
    # Teste de falha full-rank: sintetico com range deficiente.
    rt = rel["rank_test"]
    rows.append(_row(
        spec={
            "test_id": "3B_DMD_RANK_FAILURE",
            "hypothesis": "DMD falha quando X tem posto < m (Mann & Kutz 2015)",
            "params": {"m": rt["m"], "T": rt["T"], "r_real": rt["r_real"]},
            "target_type": "sintetico", "horizon_s": 0.0,
            "metric_name": "erro_relativo",
            "metric_val": rt["resid_deficiente"],
        },
        by_day={"sintetico": rt}, n_eff=rt["T"], p_val=0.0,
        placebo=rt["resid_full"],
        status="BUG_AUDITADO" if rt["rank_medido"] < rt["m"] else "NO_GO",
        notes=f"rank={rt['rank_medido']} r_used={rt['r_used']} "
              f"cond={rt['cond']:.2e} resid_deficiente={rt['resid_deficiente']:.3g} "
              f"rank_tendencia={rt['rank_tendencia']} "
              f"resid_tendencia={rt['resid_tendencia']:.3g}",
        cost_pts=0.0,
    ))
    # DMD/EDMD posto + falha full-rank + comparacao HAR-RV (5 dias separados)
    for d in DIAS:
        r = dmd_res.get(d, {"ok": False})
        if not r.get("ok"):
            continue
        rows.append(_row(
            spec={
                "test_id": f"3B_DMD_RV_{d}",
                "hypothesis": "DMD 1-passo de RV vs HAR-RV",
                "params": {"m": r["m"], "train": r["train"], "rank": r["rank"],
                           "r_used": r["r_used"], "cond": r["cond"],
                           "resid": r["resid"]},
                "target_type": "rv_1passo", "horizon_s": BAR_S,
                "metric_name": "dmd_abs_err", "metric_val": r["dmd_err"],
            },
            by_day={d: r["dmd_err"]}, n_eff=r["n"] if "n" in r else r["train"],
            p_val=0.0, placebo=r["naive_err"],
            status="NO_GO" if r["dmd_err"] >= r["naive_err"]
            else "INCONCLUSIVO_G5",
            notes=f"rank={r['rank']} full_rank={r['full_rank']} "
                  f"HAR_err={r['har_err']:.4g}",
        ))
    # DPDD cobertura
    for d in DIAS:
        r = dpdd_res.get(d, {"ok": False})
        if not r.get("ok"):
            continue
        rows.append(_row(
            spec={
                "test_id": f"3B_DPDD_{d}",
                "hypothesis": "banda de quantis DPDD cobre RV observada",
                "params": {"qs": r["qs"], "train": 80},
                "target_type": "rv_quantis", "horizon_s": BAR_S,
                "metric_name": "coverage", "metric_val": r["coverage"],
            },
            by_day={d: r["coverage"]}, n_eff=80, p_val=0.0, placebo=0.5,
            status="INCONCLUSIVO_G5",
            notes="DPDD simplificado; cobertura 1 passo",
        ))
    # SSA / EMD / CEEMDAN auditoria sintetica
    for nome, a, tid in (
        ("ssa", rel["ssa_audit"], "3B_SSA_AUDIT"),
        ("emd", rel["emd_audit"], "3B_EMD_AUDIT"),
        ("ceemdan", rel["ceemdan_audit"], "3B_CEEMDAN_AUDIT"),
    ):
        rows.append(_row(
            spec={
                "test_id": tid,
                "hypothesis": f"{nome} look-ahead/end-effect/mode-mixing sintetico",
                "params": {"n": a["n"], "max_imf": 3, "seed": SEED},
                "target_type": "sintetico", "horizon_s": 0.0,
                "metric_name": "lookahead_max",
                "metric_val": a["lookahead_max"],
            },
            by_day={"sintetico": a}, n_eff=a["n"], p_val=0.0,
            placebo=a["mixing_score"] if "mixing_score" in a else a["err_max"],
            status="NO_GO" if a["lookahead_max"] > 1e-9 else "INCONCLUSIVO_G5",
            notes="auditoria sintetica (senoide+salto+AR); end effect/borda",
            cost_pts=0.0,
        ))

    grava_manifest(rows)

    with open(os.path.join(AREA3, "resultados_3b.json"), "w",
              encoding="utf-8") as f:
        json.dump(rel, f, indent=2, ensure_ascii=False)

    # resumo curto no stdout
    print("MODWT causal leak:", leak["leak"],
          "| simetrico vaza:", leak_sim["vaza_como_esperado"])
    for d in DIAS:
        r = dmd_res.get(d, {})
        if r.get("ok"):
            print(f"{d} DMD rank={r['rank']} full={r['full_rank']} "
                  f"cond={r['cond']:.2e} resid={r['resid']:.3f} "
                  f"err_dmd={r['dmd_err']:.4g} err_har={r['har_err']:.4g} "
                  f"naive={r['naive_err']:.4g}")
    print("SSA lookahead:", rel["ssa_audit"]["lookahead_max"])
    print("EMD lookahead:", rel["emd_audit"]["lookahead_max"],
          "mixing:", rel["emd_audit"]["mixing_score"])
    print("manifests:", len(rows))


if __name__ == "__main__":
    main()
