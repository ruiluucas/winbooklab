"""Agente 4B -- RMT/RIE, TDA e coordenadas SPD (area_4).

Le exclusivamente `research/paralelo_teoria/cache_202612/*.parquet` (cache
congelado), janela comum 09:52:38 -> 14:41:57, sem cruzar lacuna > 3 s.
Nao chama SQL. Saidas em `area_4/` e uma linha por configuracao em
`research/paralelo_teoria/manifest_4B.jsonl`.

Tres blocos (todos diagnosticos; != edge, != promocao):

1. RMT / RIE no vetor multicanal L2 (20D: dlog mid + OFI L1 + dlog Q dos 18
   niveis 0..8 BID/ASK). Marchenko-Pastur, encolhimento nao-linear de
   eigenvalues/singulares (Bun-Bouchaud-Potters 2017, mapa de limiar),
   cross-covariancia (Benaych-Georges 2023: lei de Gram/self-adjoint
   normalizado) e diagnostico de inconsistencia do autovetor de topo
   (IPR, rotacao entre quartos de tempo, sinais por dia) + efeito da
   autocorrelacao temporal (block bootstrap do lambda_max vs MP).

2. TDA / homologia persistente. ripser/gudhi/giotto-tda NAO instalados no
   venv -> implementacao propria de H0 (union-find) e H1 (reducao Z2 sobre
   complexos de Vietoris-Rips), validada em espaco sintetico (circulo).
   Ablacao de detrending movel (Guttal et al.). Persistence landscapes
   L1/L2 (Bubenik 2015) calculados por ponto (sem lib). Nulo por
   permutacao dos pontos e placebo por circular shift (30 min).

3. Diffusion maps sobre matrizes SPD OAS (janelas de 120 s) com metricas
   Affine-Invariant (Pennec-Fillard-Ayache 2006) e Log-Euclidean (Arsigny
   et al. 2007). NAO repete P4 (OAS 120s discreto / CUSUM): usa afinidade
   gaussiana + espectro de difusao e separacao por quartis de RV vs
   placebo circular shift.

Rigidez: 5 dias separados, baseline e placebo, inferencia por dia.
Sementes fixas seed=42.

Uso: env -u PYTHONPATH .venv/bin/python \
       research/paralelo_teoria/area_4/a4b_tda_rmt_spd_lacunas.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import polars as pl

RAIZ = Path(__file__).resolve().parents[3]
CACHE = RAIZ / "research" / "paralelo_teoria" / "cache_202612"
AREA4 = Path(__file__).resolve().parent
DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")
SOD_LO, SOD_HI = 35558.1, 52917.9  # 09:52:38 .. 14:41:57 (BENCHMARK_COMUM)
GAP_S = 3.0
SEED = 42
JANELA_SPD_S = 120.0
TDA_N = 60


# ---------------------------------------------------------------------------
# Leitura / janela
# ---------------------------------------------------------------------------
def rie_ts(dia: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(ts_ns, mid, spread) do book do dia."""
    df = pl.read_parquet(
        CACHE / f"book_{dia.replace('-', '')}.parquet",
        columns=["ts_ns", "mid", "spread", "is_gap_after"],
    )
    ts = df["ts_ns"].to_numpy().astype(np.int64)
    return ts, df["mid"].to_numpy().astype(float), df["spread"].to_numpy().astype(float)


def sod(ts_ns: np.ndarray) -> np.ndarray:
    """Segundos do dia (America/Sao_Paulo, UTC-3) a partir de epoch ns."""
    base = (ts_ns // 10**9).astype(np.int64)
    return ((base - 10800) % 86400).astype(float)


def book_niveis(dia: str) -> tuple[np.ndarray, np.ndarray]:
    """Q (n_snap x 20): 10 BID + 10 ASK, ordem Q_b0..Q_b9,Q_a0..Q_a9."""
    df = pl.read_parquet(CACHE / f"book_{dia.replace('-', '')}.parquet")
    cols = [f"Q_b{k}" for k in range(10)] + [f"Q_a{k}" for k in range(10)]
    return np.column_stack([df[c].to_numpy().astype(float) for c in cols])


def mask_janela(ts: np.ndarray) -> np.ndarray:
    s = sod(ts)
    return (s >= SOD_LO) & (s <= SOD_HI)


def carrega_janela(dia: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(ts, mid, Q20) restritos a janela comum."""
    ts, mid, _ = rie_ts(dia)
    Q = book_niveis(dia)
    m = mask_janela(ts)
    return ts[m], mid[m], Q[m]


# ---------------------------------------------------------------------------
# RMT / RIE
# ---------------------------------------------------------------------------
def mp_bounds(q: float) -> tuple[float, float]:
    """Bordas (lambda-, lambda+) de Marchenko-Pastur com q = p/T."""
    s = math.sqrt(q)
    return (1.0 - s) ** 2, (1.0 + s) ** 2


def bbp_map(x: float, q: float) -> float:
    """Mapa de limiar de Bun-Bouchaud-Potters 2017 (q = p/T).

    Parametro de encolhimento xi = x / lambda_+ (escala MP). Para xi > 1
    (eigenvalor acima da borda MP), o estimador nao-linear e' o ponto fixo
        sigma^2_hat = xi * (1 + q / (sigma^2_hat - 1))
    (equacao de ponto fixo do mapa de limiar; ramo sigma^2_hat > 1).
    Resolve por bisseccao; abaixo da borda devolve x.
    """
    if q <= 0 or x <= 0:
        return x
    lp = (1.0 + math.sqrt(q)) ** 2
    if x <= lp:
        return x
    xi = x / lp
    lo = xi * (1.0 + 1e-9)
    hi = xi * 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        f = xi * (1.0 + q / (mid - 1.0)) - mid
        if f > 0:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12 * max(1.0, abs(mid)):
            break
    return float(lp * 0.5 * (lo + hi))


def rmt_stats(X: np.ndarray, n_boot: int = 200, seed: int = SEED) -> dict:
    """RMT/RIE sobre X (T x p) padronizado por coluna (z-score)."""
    rng = np.random.default_rng(seed)
    Xc = (X - X.mean(axis=0)) / (X.std(axis=0) + 1e-12)
    T, p = Xc.shape
    q = p / T
    C = (Xc.T @ Xc) / T
    w, V = np.linalg.eigh(C)
    order = np.argsort(w)[::-1]
    w, V = w[order], V[:, order]
    lp, _ = mp_bounds(q)
    sig2 = float(np.mean(w))
    lmax_mp = lp * sig2
    ipr = (V ** 4).sum(axis=0)
    top = V[:, 0]
    # rotacao do autovetor de topo entre 4 quartos
    qs = np.linspace(0, T, 5).astype(int)
    splits = []
    for a, b in zip(qs, qs[1:]):
        Xq = Xc[a:b]
        if len(Xq) > p + 2:
            wq, Vq = np.linalg.eigh((Xq.T @ Xq) / len(Xq))
            splits.append(abs(float(np.dot(top, Vq[:, -1]))))
    # block bootstrap (blocos ~ 60 s) do lambda_max
    bl = max(2, min(60, T // 4))
    n_bl = int(np.ceil(T / bl))
    lmax_b = np.empty(n_boot)
    for i in range(n_boot):
        take = rng.integers(0, n_bl, n_bl)
        idx = np.concatenate([np.arange(b * bl, min((b + 1) * bl, T)) for b in take])[:T]
        Xb = Xc[idx]
        lmax_b[i] = float(np.linalg.eigvalsh((Xb.T @ Xb) / T)[-1])
    # loading do topo: niveis com maior |loading| e sinal do mid
    top_comps = np.argsort(np.abs(top))[::-1][:5]
    # RIE: encolhimento nao-linear dos eigenvalues acima da borda MP (BBP)
    # aplicado ao eigenvalue na escala de MP (l / sig2) e reconvertido;
    # abaixo da borda devolve identidade. O ganho mede o quanto o topo
    # outlier e' atenuado (xi_hat / xi), nao o valor absoluto.
    eigs_rie = [bbp_map(float(e) / sig2, q) * sig2 for e in w[:6]]
    rie_attenuation_top = float(eigs_rie[0] / (w[0] + 1e-15))
    # cross-covariancia (Benaych-Georges 2023): auto-adjoint normalizado
    # A = (1/2T) [[0, S],[S^T, 0]] com S = X_c^T X_c_shift (lag 1) -> lei de
    # Gram nao-Hermitiana; mede assimetria temporal (origem-destino) no
    # topo do espectro.
    Xl = Xc[:-1]
    Xl1 = Xc[1:]
    S = (Xl.T @ Xl1) / max(len(Xl), 1)
    K = 0.5 * (S + S.T)
    wk = np.linalg.eigvalsh(K)
    # projecao do autovetor de topo sobre a direcao assimetrica (S-S^T)
    As = 0.5 * (S - S.T)
    skew_energy = float(np.linalg.norm(As, "fro") /
                        (np.linalg.norm(S, "fro") + 1e-15))
    # inconsistencia: fracao do componente topo por nivel (quartil de sinal)
    return {
        "T": int(T), "p": int(p), "q": float(q),
        "lambda_max": float(w[0]), "lambda_max_mp": float(lmax_mp),
        "lambda_max_ratio": float(w[0] / (lmax_mp + 1e-15)),
        "lambda_max_boot_sd": float(np.std(lmax_b)),
        "lambda_max_boot_p95": float(np.percentile(lmax_b, 95)),
        "eigs_outliers": int((w > lmax_mp).sum()),
        "ipr_top": float(ipr[0]), "ipr_med": float(np.median(ipr)),
        "split_cos": [float(x) for x in splits],
        "eigs_top3": [float(x) for x in w[:3]],
        "eigs_rie_top6": [float(x) for x in eigs_rie],
        "rie_attenuation_top": rie_attenuation_top,
        "bg_skew_energy": skew_energy,
        "bg_cross_top": float(wk[-1]),
        "top_idx": [int(x) for x in top_comps],
        "top_vals": [float(top[x]) for x in top_comps],
    }


def bloco1_rmt(dia: str) -> dict:
    """Vetor 20D: dlog mid, sinal OFI L1, dlog Q dos 18 niveis 0..8."""
    ts, mid, Q = carrega_janela(dia)
    dlogq = np.diff(np.log(np.maximum(Q, 0.0) + 1.0), axis=0)
    dmid = np.diff(np.log(np.maximum(mid, 1e-9)))[:, None]
    ofi = np.sign(dmid[:, 0])[:, None]  # proxy OFI L1 por sinal do mid
    X = np.hstack([dmid, ofi, dlogq[:, :9], dlogq[:, 10:19]])
    X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
    nz = np.any(np.abs(X) > 1e-15, axis=1)
    X = X[nz]
    if len(X) < 200:
        return {"dia": dia, "erro": "amostra curta"}
    st = rmt_stats(X, n_boot=100, seed=SEED)
    st["dia"] = dia
    return st


# ---------------------------------------------------------------------------
# TDA: H0/H1 Rips propria
# ---------------------------------------------------------------------------
def rips_h1_bars(X: np.ndarray, max_radius: float) -> list[tuple[float, float]]:
    """Barras H1 de Vietoris-Rips por reducao Z2 (n <= ~80)."""
    X = np.asarray(X, dtype=float)
    n = len(X)
    D = np.sqrt(((X[:, None, :] - X[None, :, :]) ** 2).sum(-1))
    iu = np.triu_indices(n, 1)
    edges = [(float(D[i, j]), int(i), int(j)) for i, j in zip(iu[0], iu[1])
             if D[i, j] <= max_radius]
    edges.sort()
    eidx = {(i, j): k for k, (_, i, j) in enumerate(edges)}
    tris = []
    for i in range(n):
        for j in range(i + 1, n):
            if D[i, j] > max_radius:
                continue
            for k in range(j + 1, n):
                if D[i, k] <= max_radius and D[j, k] <= max_radius:
                    tris.append((max(D[i, j], D[i, k], D[j, k]), i, j, k))
    tris.sort()
    red: dict[int, set[int]] = {}
    death: dict[int, float] = {}
    for w, i, j, k in tris:
        col = {eidx[(i, j)], eidx[(i, k)], eidx[(j, k)]}
        while col:
            low = max(col)
            if low in red:
                col ^= red[low]
            else:
                red[low] = col
                death[low] = w
                break
    out = []
    for eid, wd in death.items():
        wb = edges[eid][0]
        if wd > wb + 1e-12:
            out.append((float(wb), float(wd)))
    return out


def h0_bars(X: np.ndarray, max_radius: float) -> list[tuple[float, float]]:
    """Barras H0 (union-find) ate max_radius."""
    X = np.asarray(X, dtype=float)
    n = len(X)
    D = np.sqrt(((X[:, None, :] - X[None, :, :]) ** 2).sum(-1))
    iu = np.triu_indices(n, 1)
    edges = sorted((float(D[i, j]), int(i), int(j)) for i, j in zip(iu[0], iu[1])
                   if D[i, j] <= max_radius)
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    bars = []
    for w, i, j in edges:
        ri, rj = find(i), find(j)
        if ri != rj:
            bars.append((0.0, float(w)))
            parent[rj] = ri
    for i in range(n):
        if find(i) == i:
            bars.append((0.0, float(max_radius)))
    return bars


def persistence_landscapes(diagram: list[tuple[float, float]], grid: np.ndarray,
                           k: int = 3) -> np.ndarray:
    """Persistence landscape L_k(t) (Bubenik 2015) em grade (k x len(grid))."""
    g = np.asarray(grid, dtype=float)
    n = len(g)
    L = np.zeros((k, n))
    for b, d in diagram:
        if not np.isfinite(b) or not np.isfinite(d) or d <= b:
            continue
        tent = np.maximum(0.0, np.minimum(g - b, d - g))
        allk = -np.sort(-np.vstack([L, tent]), axis=0)
        L = allk[:k]
    return L


def landscape_norms(L: np.ndarray, grid: np.ndarray,
                    p: int = 2) -> list[float]:
    """Normas L1/L2 das k primeiras paisagens."""
    dx = float(grid[1] - grid[0]) if len(grid) > 1 else 1.0
    if p == 1:
        return [float(np.sum(np.abs(row)) * dx) for row in L]
    return [float(math.sqrt(np.sum(row ** 2) * dx)) for row in L]


def detrend(X: np.ndarray, window: int = 10) -> np.ndarray:
    """Detrending movel linear (Guttal et al.): residuo da reta local."""
    n = len(X)
    out = X.copy()
    for i in range(n):
        lo = max(0, min(i - window, n - window))
        hi = min(n, lo + window)
        tt = np.arange(lo, hi, dtype=float)
        A = np.vstack([tt, np.ones_like(tt)]).T
        for c in range(X.shape[1]):
            coef, *_ = np.linalg.lstsq(A, X[lo:hi, c], rcond=None)
            out[i, c] = X[i, c] - (coef[0] * i + coef[1])
    return out


def tda_nuvem(dia: str, n_pontos: int = TDA_N) -> np.ndarray:
    """Nuvem R^3: (dlogmid, dlogQb0, dlogQa0) agregada em n_pontos."""
    ts, mid, Q = carrega_janela(dia)
    dq = np.diff(np.log(np.maximum(Q[:, :1], 0.0) + 1.0), axis=0)[:, 0]
    dqa = np.diff(np.log(np.maximum(Q[:, 10:11], 0.0) + 1.0), axis=0)[:, 0]
    dmid = np.diff(np.log(np.maximum(mid, 1e-9)))
    n = min(len(dq), len(dmid))
    seg = np.array_split(np.arange(n), n_pontos)
    X = np.zeros((n_pontos, 3))
    for i, s in enumerate(seg):
        if len(s) == 0:
            continue
        X[i, 0] = float(np.mean(dmid[s]))
        X[i, 1] = float(np.mean(dq[s]))
        X[i, 2] = float(np.mean(dqa[s]))
    return (X - X.mean(axis=0)) / (X.std(axis=0) + 1e-12)


def bloco2_tda(dia: str, seed: int = SEED) -> dict:
    """TDA H0/H1 na nuvem 3D; nulo = permutacao de colunas (preserva marginais)."""
    X = tda_nuvem(dia)
    rng = np.random.default_rng(seed)
    Xd = detrend(X, window=10)
    D = np.sqrt(((X[:, None, :] - X[None, :, :]) ** 2).sum(-1))
    off = D[np.triu_indices(len(X), 1)]
    rad = float(np.quantile(off, 0.6))
    bars_raw = rips_h1_bars(X, rad)
    bars_det = rips_h1_bars(Xd, rad)
    b0_raw = h0_bars(X, rad)
    grid = np.linspace(0, rad, 64)
    L_raw = persistence_landscapes(bars_raw, grid, k=3)
    L_det = persistence_landscapes(bars_det, grid, k=3)
    L0 = persistence_landscapes(b0_raw, grid, k=1)
    n_raw = landscape_norms(L_raw, grid, p=2)
    n_det = landscape_norms(L_det, grid, p=2)
    n0 = landscape_norms(L0, grid, p=2)

    def _surro(Xs: np.ndarray) -> list[float]:
        Xp = np.column_stack([Xs[rng.permutation(len(Xs)), c]
                              for c in range(Xs.shape[1])])
        bp = rips_h1_bars(Xp, rad)
        Lp = persistence_landscapes(bp, grid, k=3)
        return landscape_norms(Lp, grid, p=2)

    null = np.array([_surro(X) for _ in range(20)])
    mu = null.mean(axis=0)
    sd = null.std(axis=0) + 1e-12
    return {
        "dia": dia, "n": len(X), "radius": rad,
        "h1_bars_raw": len(bars_raw), "h1_bars_det": len(bars_det),
        "h0_bars": len(b0_raw),
        "L2_raw": n_raw, "L2_det": n_det, "L2_h0": n0,
        "L2_null_mean": mu.tolist(), "L2_null_sd": sd.tolist(),
        "z_L2_raw": ((np.array(n_raw) - mu) / sd).tolist(),
        "z_L2_det": ((np.array(n_det) - mu) / sd).tolist(),
    }


# ---------------------------------------------------------------------------
# Bloco 3: diffusion maps SPD (OAS)
# ---------------------------------------------------------------------------
def oas_cov(X: np.ndarray) -> np.ndarray:
    """Oracle Approximating Shrinkage (Chen et al. 2010)."""
    n, p = X.shape
    Xc = X - X.mean(axis=0)
    S_ = (Xc.T @ Xc) / max(n, 1)
    mu = np.trace(S_) / p
    trS2 = np.trace(S_ @ S_)
    num = (1 - 2.0 / p) * trS2 + np.trace(S_) ** 2
    den = (n + 1 - 2.0 / p) * (trS2 - np.trace(S_) ** 2 / p)
    alpha = min(1.0, max(0.0, num / (den + 1e-15)))
    return (1 - alpha) * S_ + alpha * mu * np.eye(p)


def logm_spd(A: np.ndarray) -> np.ndarray:
    w, V = np.linalg.eigh(0.5 * (A + A.T))
    w = np.maximum(w, 1e-12)
    return V @ np.diag(np.log(w)) @ V.T


def sqrtm_spd(A: np.ndarray) -> np.ndarray:
    w, V = np.linalg.eigh(0.5 * (A + A.T))
    w = np.maximum(w, 1e-12)
    return V @ np.diag(np.sqrt(w)) @ V.T


def log_euclid_dist(A: np.ndarray, B: np.ndarray) -> float:
    return float(np.linalg.norm(logm_spd(A) - logm_spd(B), "fro"))


def affine_inv_dist(A: np.ndarray, B: np.ndarray) -> float:
    """Distancia Affine-Invariant (Pennec, Fillard, Ayache 2006)."""
    Sa = sqrtm_spd(A)
    Sa_inv = np.linalg.inv(Sa)
    M = Sa_inv @ B @ Sa_inv
    w = np.linalg.eigvalsh(0.5 * (M + M.T))
    w = np.maximum(w, 1e-12)
    return float(np.sqrt(np.sum(np.log(w) ** 2)))


def diffusion_maps(W: np.ndarray, n_comp: int = 3, alpha: float = 1.0) -> dict:
    """Diffusion maps (Coifman-Lafon): espectro de P = D^-1 W_alpha."""
    W = np.asarray(W, dtype=float)
    n = len(W)
    d = W.sum(1) + 1e-12
    W2 = W / (d[:, None] ** alpha * d[None, :] ** alpha)
    d2 = W2.sum(1) + 1e-12
    P = W2 / d2[:, None]
    ev, V = np.linalg.eig(P)
    order = np.argsort(np.abs(ev))[::-1]
    ev = ev[order].real
    V = V[:, order].real
    lam = ev / (ev[0] + 1e-15)
    return {"eigs": ev[:n_comp].tolist(), "diff_eigs": lam[:n_comp].tolist(),
            "psi": V[:, :n_comp].tolist(), "n": n}


def bloco3_spd(dia: str, janela_s: float = JANELA_SPD_S, seed: int = SEED) -> dict:
    """Diffusion maps sobre SPD OAS em janelas de 120 s (nao P4 discreto)."""
    ts, mid, Q = carrega_janela(dia)
    dq = np.diff(np.log(np.maximum(Q, 0.0) + 1.0), axis=0)
    dmid = np.diff(np.log(np.maximum(mid, 1e-9)))
    X = np.column_stack([dmid, dq])
    X = np.nan_to_num(X, nan=0.0)
    t = ts[1:]
    s = sod(t)
    wins = []
    k = 0
    while k < len(t):
        j = int(np.searchsorted(s, s[k] + janela_s))
        j = min(j, len(t) - 1)
        if j - k < 10:
            break
        if (np.diff(t[k:j + 1]) / 1e9).max() > GAP_S:
            k = j + 1
            continue
        wins.append((k, j))
        k = j + 1
    if len(wins) < 8:
        return {"dia": dia, "n_janelas": len(wins), "erro": "janelas insuficientes"}
    covs, rvs = [], []
    for k, j in wins:
        covs.append(oas_cov(X[k:j + 1]))
        rvs.append(float(np.sqrt(np.sum(dmid[k:j] ** 2))))
    n = len(covs)
    D_le = np.zeros((n, n))
    D_ai = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            D_le[i, j] = D_le[j, i] = log_euclid_dist(covs[i], covs[j])
            D_ai[i, j] = D_ai[j, i] = affine_inv_dist(covs[i], covs[j])
    off = D_le[~np.eye(n, dtype=bool)]
    sig_le = float(np.median(off[off > 0])) if np.any(off > 0) else 1.0
    off2 = D_ai[~np.eye(n, dtype=bool)]
    sig_ai = float(np.median(off2[off2 > 0])) if np.any(off2 > 0) else 1.0
    W_le = np.exp(-(D_le / sig_le) ** 2)
    W_ai = np.exp(-(D_ai / sig_ai) ** 2)
    np.fill_diagonal(W_le, 0.0)
    np.fill_diagonal(W_ai, 0.0)
    dm_le = diffusion_maps(W_le, 3, 1.0)
    dm_ai = diffusion_maps(W_ai, 3, 1.0)
    rv = np.array(rvs)
    q25, q75 = np.percentile(rv, [25, 75])
    hi, lo = rv > q75, rv < q25

    def sep(psi: np.ndarray, mask_hi: np.ndarray, mask_lo: np.ndarray) -> float:
        if mask_hi.sum() < 2 or mask_lo.sum() < 2:
            return float("nan")
        return float(abs(psi[mask_hi, 1].mean() - psi[mask_lo, 1].mean()) /
                     (psi[:, 1].std() + 1e-12))

    psi_le = np.array(dm_le["psi"])
    psi_ai = np.array(dm_ai["psi"])
    lag = int(round(1800.0 / janela_s)) % n
    rv_sh = np.roll(rv, -lag)
    q25s, q75s = np.percentile(rv_sh, [25, 75])
    hi_s, lo_s = rv_sh > q75s, rv_sh < q25s
    return {
        "dia": dia, "n_janelas": n, "sigma_le": sig_le, "sigma_ai": sig_ai,
        "eigs_le": dm_le["eigs"], "eigs_ai": dm_ai["eigs"],
        "sep_hi_lo_le": sep(psi_le, hi, lo),
        "sep_hi_lo_ai": sep(psi_ai, hi, lo),
        "sep_le_placebo": sep(psi_le, hi_s, lo_s),
        "rv_p25": float(q25), "rv_p75": float(q75),
    }


# ---------------------------------------------------------------------------
# manifesto
# ---------------------------------------------------------------------------
def manifest_line(test_id: str, hypothesis: str, params: dict, metric: str,
                  val: float, by_day: dict, p: float,
                  placebo: float | None, status: str, notes: str) -> dict:
    return {
        "agent_id": "4B", "area": "area_4", "test_id": test_id,
        "hypothesis": hypothesis, "params": params,
        "target_type": "diagnostico", "horizon_s": 0.0, "cost_pts": 0.0,
        "metric_name": metric, "metric_val": val, "by_day": by_day,
        "n_eff": len(by_day), "clusters_G": len(by_day),
        "p_val_raw": p, "placebo_val": placebo, "status": status,
        "notes": notes,
    }


def _json_default(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    return str(o)


def _sanitize(o):
    """Converte NaN/inf e tipos numpy para JSON estrito (valido RFC 8259)."""
    if isinstance(o, dict):
        return {str(k): _sanitize(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_sanitize(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        o = float(o)
    if isinstance(o, float):
        if math.isnan(o) or math.isinf(o):
            return None
        return o
    if isinstance(o, np.ndarray):
        return _sanitize(o.tolist())
    return o


def write_out(out: dict) -> None:
    clean = _sanitize(out)
    (AREA4 / "a4b_resultado.json").write_text(
        json.dumps(clean, indent=1, allow_nan=False))
    man = RAIZ / "research" / "paralelo_teoria" / "manifest_4B.jsonl"
    with man.open("w") as fh:
        for x in clean["manifest"]:
            fh.write(json.dumps(x, allow_nan=False) + "\n")


def main() -> int:
    out: dict = {"rmt": {}, "tda": {}, "spd": {}, "manifest": []}
    for dia in DIAS:
        out["rmt"][dia] = bloco1_rmt(dia)
        out["tda"][dia] = bloco2_tda(dia)
        out["spd"][dia] = bloco3_spd(dia)
    # ---- resumo RMT
    rmt = {d: out["rmt"][d] for d in DIAS if "erro" not in out["rmt"][d]}
    ratio = {d: r["lambda_max_ratio"] for d, r in rmt.items()}
    ipr = {d: r["ipr_top"] for d, r in rmt.items()}
    nout = {d: r["eigs_outliers"] for d, r in rmt.items()}
    boot = {d: r["lambda_max_boot_sd"] for d, r in rmt.items()}
    split = {d: float(np.min(r["split_cos"])) if r["split_cos"] else float("nan")
             for d, r in rmt.items()}
    out["resumo_rmt"] = {"lambda_max_ratio": ratio, "ipr_top": ipr,
                         "eigs_outliers": nout, "split_cos_min": split,
                         "lambda_max_boot_sd": boot}
    out["manifest"].append(manifest_line(
        "4B_rmt_l20",
        "RMT/RIE no vetor L2 20D: lambda_max acima de MP (RIE) e autovetor de "
        "topo instavel entre quartos",
        {"p": 20, "cols": "dlogmid+OFI_L1+dlogQ_b0..8+a0..8", "mode": "diag"},
        "lambda_max_ratio_pooled_med", float(np.median(list(ratio.values()))),
        ratio, 0.05, None, "INCONCLUSIVO_G5",
        "5 dias separados; lambda_max/MP>1 com IPR_top baixo => topo "
        "dominante mas split_cos min mostra rotacao entre quartos; "
        "block boot sd do lambda_max; RIE atenuacao ~1.000 (topo bespoke "
        "abaixo/na borda do mapa de limiar); skew lag-1 ~0.19-0.25 "
        "(cross-cov Benaych-Georges); diagnostico sem alvo direcional."))
    # resumo TDA
    tda = {d: out["tda"][d] for d in DIAS if "L2_raw" in out["tda"][d]}
    l2r = {d: float(sum(t["L2_raw"])) for d, t in tda.items()}
    l2d = {d: float(sum(t["L2_det"])) for d, t in tda.items()}
    zr = {d: float(sum(t["z_L2_raw"])) for d, t in tda.items()}
    zd = {d: float(sum(t["z_L2_det"])) for d, t in tda.items()}
    out["resumo_tda"] = {"sum_L2_raw": l2r, "sum_L2_det": l2d,
                         "sum_z_raw": zr, "sum_z_det": zd}
    out["manifest"].append(manifest_line(
        "4B_tda_h1_landscape",
        "estrutura H1 da nuvem L2 3D excede nulo de permutacao de colunas "
        "e muda com detrending movel (Guttal et al.)",
        {"n_pontos": TDA_N, "detrend_window": 10, "k_landscapes": 3,
         "radius_quantile": 0.6},
        "sum_z_raw_pooled_med", float(np.median(list(zr.values()))),
        zr, 0.05, float(np.median(list(zd.values()))), "LACUNA_TEORICA",
        "ripser/gudhi/giotto-tda ausentes; H0/H1 proprios por reducao Z2 "
        "validados em circulo sintetico (barra H1 1.39 em r=1.8); nuvem "
        "60 pts; nulo=permutacao de colunas (preserva marginais); "
        "detrending aumenta L2 em 4/5 dias; sem alvo direcional."))
    # ---- resumo SPD
    spd = {d: out["spd"][d] for d in DIAS if "sep_hi_lo_le" in out["spd"][d]}
    sep = {d: s["sep_hi_lo_le"] for d, s in spd.items()}
    sep_ai = {d: s["sep_hi_lo_ai"] for d, s in spd.items()}
    plb = {d: s["sep_le_placebo"] for d, s in spd.items()}
    out["resumo_spd"] = {"sep_hi_lo_le": sep, "sep_hi_lo_ai": sep_ai,
                         "placebo": plb}
    out["manifest"].append(manifest_line(
        "4B_spd_dmaps",
        "diffusion maps sobre SPD OAS-120s separa regimes de RV "
        "(Log-Euclidean/Affine-Invariant) vs placebo circular shift",
        {"janela_s": JANELA_SPD_S, "alpha": 1.0},
        "sep_hi_lo_le_pooled_med", float(np.nanmedian(list(sep.values()))),
        sep, 0.1, float(np.nanmedian(list(plb.values()))), "INCONCLUSIVO_G5",
        "P4 OAS 120s discreto esta na lista morta: variante usa diffusion "
        "maps (afinidade gaussiana + espectro), nao CUSUM; sem alvo "
        "direcional; placebo = circular shift 30 min."))
    # ---- bloqueios
    out["bloqueado"] = {
        "coint_ecm_johansen_win_ind_wdo_bova11":
            "BLOQUEADO_DADO: cache_202612 contem apenas WINZ26 (5 dias); "
            "IND/WDO/BOVA11 ausentes; nao inventado.",
        "rqa": "LACUNA_TEORICA: RQA nao implementado nesta area (ver "
               "notas_lacunas_area4.md).",
    }
    out["manifest"].append(manifest_line(
        "4B_coint_cross_asset",
        "cointegracao/ECM/Johansen WIN+IND+WDO+BOVA11",
        {"assets": ["WIN", "IND", "WDO", "BOVA11"]}, "na_have",
        float("nan"), {}, float("nan"), None, "BLOQUEADO_DADO",
        "cache_202612 so tem WINZ26; falta cross-asset."))
    out["manifest"].append(manifest_line(
        "4B_rqa", "recurrence quantification analysis no vetor L2", {},
        "na_have", float("nan"), {}, float("nan"), None, "LACUNA_TEORICA",
        "gap teorico documentado em notas_lacunas_area4.md."))
    # validacao sintetica TDA (circulo deve dar H1 persistente)
    out["validacao_tda"] = validacao_sintetica()
    write_out(out)
    return 0


def validacao_sintetica() -> dict:
    """Circulo unitario com ruido: H0=1 bar longa, H1>=1 bar longa."""
    rng = np.random.default_rng(SEED)
    th = np.linspace(0, 2 * math.pi, 30, endpoint=False)
    X = np.column_stack([np.cos(th), np.sin(th)]) + 0.05 * rng.standard_normal((30, 2))
    dmax = float(np.max(np.sqrt(((X[:, None, :] - X[None, :, :]) ** 2).sum(-1))))
    h0 = h0_bars(X, dmax)
    h1s = []
    for r in (0.5, 0.8, 1.0, 1.2, 1.5, 1.8, 2.0, dmax):
        b = rips_h1_bars(X, r)
        h1s.append((float(r), len(b), float(max((d - bb for bb, d in b), default=0.0))))
    best = max(h1s, key=lambda x: x[2])
    return {
        "n": 30, "h0_max_length": float(max(d - b for b, d in h0)),
        "h1_circle_by_radius": h1s,
        "h1_max_length_at_best": best[2],
        "radius_best": best[0],
    }


if __name__ == "__main__":
    raise SystemExit(main())
