"""Area 4A -- Permutation/Sample Entropy, HVG-TE e vies de DFA/Hurst.

Agente 4A (paralelo_teoria).  Le exclusivamente cache_202612/ e escreve
exclusivamente em research/paralelo_teoria/area_4/ e manifest_4A.jsonl.

Duas perguntas:

(1) Entropia de permutacao (PE) e ordenada por peso (GWPE, Fadlallah et al.
    2013) de canais internos do livro em barras de volume 500, com m
    escolhido de modo que N_efetivo >> 10*m!; entropia de amostra (SampEn);
    entropia de transferencia (TE) e TE por grafo de visibilidade horizontal
    (HVG-TE) direcional entre canais (OFI_L1, OFI_L2..5, agressao compra,
    agressao venda, dmid).  Toda estatistica e validada contra surrogates
    (IAFT + circular shift) e a inferencia e por dia (5 dias separados).

(2) Vies de DFA/Hurst em janelas curtas (120/300/600 barras) calibrado em
    quantis empiricos p05/p50/p95 de fBm/ruido branco sintetico antes de
    classificar qualquer regime real do WIN.

Sementes fixas (seed=42).  Sem scipy: quantis e p-valores via numpy.
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np
import polars as pl

# --------------------------------------------------------------------------
# caminhos / constantes congeladas
# --------------------------------------------------------------------------
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
PARQ = os.path.join(RAIZ, "research", "paralelo_teoria", "cache_202612")
SAIDA = os.path.join(RAIZ, "research", "paralelo_teoria", "area_4")
MANIFEST = os.path.join(RAIZ, "research", "paralelo_teoria", "manifest_4A.jsonl")

DIAS = ["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14"]
DIAS_CURTO = ["20261208", "20261209", "20261210", "20261211", "20261214"]
UFS = 1e9  # ns

# janela comum (SOD_LO/SOD_HI do BENCHMARK_COMUM.md): 09:52:38 -> 14:41:57
SOD_LO = 35558.1
SOD_HI = 52917.9

VOL_BARRA = 500.0
SEED = 42
SCALES_DFA = (8, 16, 32, 64)

# --------------------------------------------------------------------------
# custo congelado (importado de research/sanitizacao.py)
# --------------------------------------------------------------------------
sys.path.insert(0, RAIZ)
from research.sanitizacao import CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S  # noqa: E402


# --------------------------------------------------------------------------
# util estatistico
# --------------------------------------------------------------------------


def p_from_null(null, obs, alternative="two"):
    """p-valor empirico de `obs` contra distribuicao nula `null`."""
    null = np.asarray(null, dtype=float)
    null = null[np.isfinite(null)]
    n = len(null)
    if n == 0:
        return float("nan")
    if alternative == "two":
        ge = (np.abs(null) >= abs(obs) - 1e-12).sum()
        return float((ge + 1.0) / (n + 1.0))
    if alternative == "greater":
        return float(((null >= obs - 1e-12).sum() + 1.0) / (n + 1.0))
    if alternative == "less":
        return float(((null <= obs + 1e-12).sum() + 1.0) / (n + 1.0))
    raise ValueError(alternative)


def med_boot(x, n_boot=1000, seed=SEED):
    """Mediana com IC90 bootstrap percentual."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n == 0:
        return {"med": float("nan"), "lo": float("nan"), "hi": float("nan"), "n": 0}
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for b in range(n_boot):
        boots[b] = np.median(rng.integers(0, n, n))
    lo, hi = np.quantile(boots, [0.05, 0.95])
    return {"med": float(np.median(x)), "lo": float(lo), "hi": float(hi), "n": int(n)}


# --------------------------------------------------------------------------
# permutacao / entropias
# --------------------------------------------------------------------------


def perm_entropy(x, order=3, delay=1, normalize=True, weighted=False):
    """Permutation entropy (Bandt-Pompe) e versao ordenada por peso (GWPE).

    Rank de cada janela (argsort 'stable') -> codigo base `order` ->
    bincount.  weighted=True usa os pesos de Fadlallah et al. (2013):
    peso = variancia da janela normalizada pela var. total.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < (order - 1) * delay + 1:
        return float("nan")
    idx = np.arange(order)[None, :] * delay
    starts = np.arange(n - (order - 1) * delay)
    W = x[starts[:, None] + idx]           # (n_win, order)
    ranks = np.argsort(W, axis=1, kind="stable")
    code = np.zeros(len(ranks), dtype=np.int64)
    for j in range(order):
        code = code * order + ranks[:, j]
    ncode = order ** order
    if weighted:
        var = np.var(W, axis=1, ddof=0)
        vsum = var.sum()
        if vsum <= 0:
            return 0.0
        wpat = np.bincount(code, weights=var / vsum, minlength=ncode)
        p = wpat[wpat > 0]
    else:
        cnt = np.bincount(code, minlength=ncode).astype(float)
        p = cnt[cnt > 0] / cnt.sum()
    if normalize:
        return float(-(p * np.log(p)).sum() / math.log(math.factorial(order)))
    return float(-(p * np.log(p)).sum())


def _sampen_count_numba(x, m, r):
    """Contagem de pares i<j com distancia Chebyshev <= r (numba)."""
    from numba import njit

    @njit
    def _count(xa, mm, rr):
        n = xa.shape[0]
        L = n - mm
        cnt = 0
        for i in range(L):
            for j in range(i + 1, L):
                ok = True
                for k in range(mm):
                    if abs(xa[i + k] - xa[j + k]) > rr:
                        ok = False
                        break
                if ok:
                    cnt += 1
        return cnt

    return int(_count(np.ascontiguousarray(x, dtype=np.float64), int(m), float(r)))


def sampen(x, m=2, r_frac=0.2):
    """Sample entropy (Richman-Moorman) com r = r_frac * std(x).

    Distancia Chebyshev sobre templates de tamanho m e m+1, contando pares
    i<j (exclui a diagonal).  Usa kernel numba (O(n^2) em C, ~1 s para
    n ~ 1.5e4) com fallback numpy.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 20:
        return float("nan"), 0, 0, 0
    sd = float(np.std(x))
    if sd <= 0:
        return 0.0, 0, 0, n
    r = r_frac * sd
    try:
        import numba  # noqa: F401
        A = _sampen_count_numba(x, m, r)
        B = _sampen_count_numba(x, m + 1, r)
    except Exception:
        A, B = _sampen_count_numpy(x, m, r)
    if A == 0 or B == 0:
        return float("nan"), A, B, n
    return float(-math.log(B / A)), A, B, n


def _sampen_count_numpy(x, m, r):
    """Fallback numpy da contagem de pares (chunked)."""
    n = len(x)

    def count_match(mm):
        L = n - mm
        if L < 2:
            return 0
        T = np.stack([x[k:k + L] for k in range(mm)], axis=1)
        step = 256
        cnt = 0
        for i0 in range(0, L, step):
            sub = T[i0:i0 + step]
            for p in range(i0, min(i0 + step, L)):
                rest = T[p + 1:]
                if rest.shape[0] == 0:
                    continue
                d = np.abs(sub[p - i0][None, :] - rest).max(axis=1)
                cnt += int((d <= r).sum())
        return cnt

    return count_match(m), count_match(m + 1)


# --------------------------------------------------------------------------
# grafo de visibilidade horizontal (HVG) -- HVG-TE
# --------------------------------------------------------------------------


def hvg_edges(x):
    """Arestas (i, j), i<j, do HVG de x (pilha monotona O(n)).

    i e j sao visiveis sse x[k] < min(x[i], x[j]) para todo i<k<j.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    stack = []
    src = []
    dst = []
    for i in range(n):
        xi = x[i]
        while stack:
            j = stack[-1]
            if x[j] <= xi:
                src.append(j)
                dst.append(i)
                stack.pop()
            else:
                src.append(j)
                dst.append(i)
                break
        stack.append(i)
    return np.asarray(src, dtype=np.int32), np.asarray(dst, dtype=np.int32)


def hvg_degree_series(x):
    """Serie de graus do HVG de x (comprimento n)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    deg = np.zeros(n, dtype=float)
    src, dst = hvg_edges(x)
    if len(src):
        np.add.at(deg, src, 1.0)
        np.add.at(deg, dst, 1.0)
    return deg


def _quant_symbols(a, b, bins, rng=None):
    """Discretiza a e b em `bins` classes por RANK uniforme.

    Canais de livro sao inflados em zero (OFI/dmid: 68-74% zeros).  Um rank
    deterministico ('stable') quebra os empates por posicao, o que cria
    dependencia espuria (a ordem do indice vira o simbolo dentro de cada
    bloco de zeros).  Para evitar isso, empates sao quebrados por jitter
    aleatorio (rng), fazendo a atribuicao de classe dentro dos zeros
    equiprobavel e independente entre series.  Assim o TE mede a
    dependencia temporal real e o null circular-shift fica valido.
    """
    if rng is None:
        rng = np.random.default_rng(SEED)
    na = np.asarray(a, dtype=float)
    nb = np.asarray(b, dtype=float)
    ja = na + 1e-9 * rng.standard_normal(len(na))
    jb = nb + 1e-9 * rng.standard_normal(len(nb))
    oa = np.argsort(np.argsort(ja, kind="stable"), kind="stable")
    ob = np.argsort(np.argsort(jb, kind="stable"), kind="stable")
    sa = np.minimum((oa * bins) // max(len(na), 1), bins - 1)
    sb = np.minimum((ob * bins) // max(len(nb), 1), bins - 1)
    return sa.astype(np.int64), sb.astype(np.int64)


def _te_from_symbols(sx, sy, lag=1):
    """TE direcional sy -> sx a lag dado (nats).

    sx_t = alvo; x_{t-1} seu passado; sy_{t-lag} passado da fonte.
    TE = sum p(a,b,c) log[ p(a|b,c) / p(a|b) ], estimador "direct" (Hlavackova):
    normaliza por contagem de (b,c) e nao por (a,b,c), o que evita o vies
    negativo do estimador plug-in quando os simbolos sao esparsos.
    """
    sx = np.asarray(sx, dtype=np.int64)
    sy = np.asarray(sy, dtype=np.int64)
    n = len(sx) - lag + 1
    if n < 20:
        return float("nan")
    x0 = sx[lag:]
    xp = sx[:n - 1]
    y0 = sy[:n - 1]
    n = min(len(x0), len(xp), len(y0))
    x0, xp, y0 = x0[:n], xp[:n], y0[:n]
    nxb = int(sx.max()) + 1
    nyb = int(sy.max()) + 1
    joint = np.zeros((nxb, nxb, nyb), dtype=float)
    np.add.at(joint, (x0, xp, y0), 1.0)
    joint2 = np.zeros((nxb, nxb), dtype=float)
    np.add.at(joint2, (x0, xp), 1.0)
    py = np.zeros(nyb, dtype=float)
    np.add.at(py, y0, 1.0)
    # contagens marginais p(b,c) e p(b)
    j_bc = joint.sum(axis=0)                # (nxb, nyb)
    nn = float(n)
    te = 0.0
    for a in range(nxb):
        for b in range(nxb):
            for c in range(nyb):
                c_ = joint[a, b, c]
                if c_ <= 0:
                    continue
                c_ab = joint2[a, b]
                c_bc = j_bc[b, c]
                c_b = py[c]
                if c_ab <= 0 or c_bc <= 0 or c_b <= 0:
                    continue
                # p(a|b,c)=c_/c_bc ; p(a|b)=c_ab/c_b
                te += (c_ / nn) * math.log((c_ / c_bc) / (c_ab / c_b))
    return float(te)


def te_symbolic(x, y, bins=3, lag=1, rng=None):
    """TE direcional x -> y (passado de x preve y futuro) por simbolos
    de rank com jitter (ver _quant_symbols)."""
    sx, sy = _quant_symbols(x, y, bins, rng=rng)
    return _te_from_symbols(sy, sx, lag)


def hvgte(x, y, lag=1, rng=None):
    """HVG-TE direcional x -> y: TE sobre a serie de graus do HVG."""
    gx = hvg_degree_series(x)
    gy = hvg_degree_series(y)
    return te_symbolic(gx, gy, bins=3, lag=lag, rng=rng)


# --------------------------------------------------------------------------
# DFA / Hurst
# --------------------------------------------------------------------------


def dfa(x, scales=SCALES_DFA):
    """DFA exponente alpha (scales = tamanhos de janela em pontos)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < min(scales) * 2:
        return float("nan")
    y = np.cumsum(x - x.mean())
    xx = np.arange(n)
    F = []
    ok = []
    for s in scales:
        if s > n // 2:
            continue
        nseg = n // s
        rms = 0.0
        cnt = 0
        for k in range(nseg):
            seg = y[k * s:(k + 1) * s]
            tt = xx[k * s:(k + 1) * s]
            tbar = tt.mean()
            sbar = seg.mean()
            den = ((tt - tbar) ** 2).sum()
            if den <= 0:
                continue
            sl = ((tt - tbar) * (seg - sbar)).sum() / den
            fit = sbar + sl * (tt - tbar)
            rms += ((seg - fit) ** 2).sum()
            cnt += s
        if cnt:
            F.append(math.sqrt(rms / cnt))
            ok.append(s)
    if len(ok) < 3:
        return float("nan")
    ls = np.log(np.asarray(ok, dtype=float))
    lf = np.log(np.asarray(F, dtype=float))
    A = np.vstack([ls, np.ones_like(ls)]).T
    coef, *_ = np.linalg.lstsq(A, lf, rcond=None)
    return float(coef[0])


def hurst_rs(x):
    """Hurst classico por R/S em escalas log-espacadas (referencia)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 20:
        return float("nan")
    lags = np.unique(np.floor(np.logspace(0.7, math.log10(max(n // 4, 4)),
                                          8)).astype(int))
    lags = lags[lags >= 4]
    rs = []
    used = []
    for L in lags:
        if L >= n:
            continue
        nseg = n // L
        acc = 0.0
        for k in range(nseg):
            seg = x[k * L:(k + 1) * L]
            y = np.cumsum(seg - seg.mean())
            R = y.max() - y.min()
            S = seg.std(ddof=1)
            if S > 0:
                acc += R / S
        rs.append(acc / max(nseg, 1))
        used.append(L)
    if len(rs) < 3:
        return float("nan")
    ls = np.log(np.asarray(used, dtype=float))
    lr = np.log(np.asarray(rs, dtype=float))
    A = np.vstack([ls, np.ones_like(ls)]).T
    coef, *_ = np.linalg.lstsq(A, lr, rcond=None)
    return float(coef[0])


# --------------------------------------------------------------------------
# geradores sinteticos (fBm / ruido branco) -- calibracao do vies
# --------------------------------------------------------------------------


def fbm_cholesky(n, H, rng):
    """fBm de Hurst H por Cholesky da covariancia (exato, n pequeno)."""
    k = np.arange(n, dtype=float)
    i = k[:, None]
    j = k[None, :]
    cov = 0.5 * (np.abs(i + 1) ** (2 * H) + np.abs(j + 1) ** (2 * H)
                 - np.abs(i - j) ** (2 * H))
    try:
        L = np.linalg.cholesky(cov)
    except np.linalg.LinAlgError:
        cov = cov + 1e-10 * np.eye(n)
        L = np.linalg.cholesky(cov)
    z = rng.standard_normal(n)
    return L @ z


def synth_series(kind, n, rng, H=0.5):
    """Serie sintetica de comprimento n: 'wn' | 'rw' | 'fbm' (Hurst H)."""
    if kind == "wn":
        return rng.standard_normal(n)
    if kind == "rw":
        return np.cumsum(rng.standard_normal(n))
    if kind == "fbm":
        return fbm_cholesky(n, H, rng)
    raise ValueError(kind)


def fbm_increments(n, H, rng):
    """Incrementos de fBm (fGn) de Hurst H, comprimento n.

    DFA sobre fGn mede alpha ~ H (convencao padrao).  DFA sobre fBm cru
    mede 0.5 + H; o script usa `dfa(x)` sobre series de incrementos
    (ruido branco -> alpha ~ 0.5), logo a calibracao usa fGn.
    """
    f = fbm_cholesky(n + 1, H, rng)
    return np.diff(f)


def dfa_bias_janela(scales=SCALES_DFA, janelas=(120, 300, 600),
                    n_cal=150, seed=SEED):
    """Bias do DFA em janelas curtas: para cada janela W e cada feed
    sintetico, quantis p05/p50/p95 do DFA estimado em W pontos.

    Feed 'wn' = ruido branco (DFA ~ 0.5); 'fbm_H*' = incrementos de fBm
    (fGn) com Hurst H -> DFA ~ H (convencao: DFA de fGn).
    """
    rng = np.random.default_rng(seed)
    out = {}
    for W in janelas:
        sub = {}
        for kind, H in [("wn", 0.5), ("fgn", 0.2), ("fgn", 0.5),
                        ("fgn", 0.8)]:
            key = kind if kind == "wn" else f"fgn_H{H:.2f}"
            vals = []
            for _ in range(n_cal):
                x = (rng.standard_normal(W) if kind == "wn"
                     else fbm_increments(W, H, rng))
                vals.append(dfa(x, scales))
            vals = np.asarray([v for v in vals if np.isfinite(v)])
            sub[key] = {
                "n": int(len(vals)),
                "p05": float(np.quantile(vals, 0.05)),
                "p50": float(np.quantile(vals, 0.50)),
                "p95": float(np.quantile(vals, 0.95)),
            }
        out[str(W)] = sub
    return out


# --------------------------------------------------------------------------
# surrogates
# --------------------------------------------------------------------------


def _norm_ppf(p):
    """Aproximacao de Acklam (erro ~1e-9) para Phi^{-1}."""
    p = np.asarray(p, dtype=float)
    a = [-3.969683028665376e+01, 2.209460984245205e+02,
         -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02,
         -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01,
         -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01,
         2.445134137142996e+00, 3.754408661907416e+00]
    plow = 0.02425
    phigh = 1 - plow
    out = np.empty_like(p)
    lo = p < plow
    hi = p > phigh
    mid = ~(lo | hi)
    if lo.any():
        q = np.sqrt(-2 * np.log(p[lo]))
        out[lo] = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q
                    + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q
                                            + d[3]) * q + 1)
    if hi.any():
        q = np.sqrt(-2 * np.log(1 - p[hi]))
        out[hi] = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q
                     + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q
                                             + d[3]) * q + 1)
    if mid.any():
        q = p[mid] - 0.5
        r = q * q
        out[mid] = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r
                     + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r
                                                  + b[2]) * r + b[3]) * r
                                                 + b[4]) * r + 1)
    return out


def iaft(x, rng, n_iter=20):
    """Iterative Amplitude Adjusted Fourier Transform surrogate.

    Preserva a amplitude do FFT de x e a distribuicao marginal (rank
    mapping para normal).  Retorna serie com mesmo comprimento de x.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 8:
        return x.copy()
    u = (np.arange(n) + 0.5) / n
    zsorted = np.sort(_norm_ppf(u))
    X = np.fft.rfft(x - x.mean())
    amp = np.abs(X)
    out = None
    for _ in range(n_iter):
        phase = rng.uniform(0, 2 * math.pi, len(amp))
        phase[0] = 0.0
        if n % 2 == 0:
            phase[-1] = rng.uniform(0, 2 * math.pi)
        g = np.fft.irfft(amp * np.exp(1j * phase), n=n)
        order = np.argsort(np.argsort(g))
        out = zsorted[order]
        X = np.fft.rfft(out - out.mean())
        amp = np.abs(X)
    return np.asarray(out, dtype=float)


def circ_shift(x, rng):
    """Circular shift aleatorio (preserva espectro exato, desloca tempo)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 4:
        return x.copy()
    k = int(rng.integers(1, n))
    return np.roll(x, k)


# --------------------------------------------------------------------------
# dados: carregamento e construcao de barras de volume 500
# --------------------------------------------------------------------------


def carrega_dia(dia_curto):
    """Le ticks + book do dia (janela comum), retorna arrays alinhados."""
    t = pl.read_parquet(os.path.join(PARQ, f"ticks_{dia_curto}.parquet")).sort("ts_ns")
    b = pl.read_parquet(os.path.join(PARQ, f"book_{dia_curto}.parquet")).sort("ts_ns")

    t_sec = t["ts_ns"].to_numpy() / UFS
    b_sec = b["ts_ns"].to_numpy() / UFS
    sod_t = t_sec % 86400.0
    sod_b = b_sec % 86400.0

    m_t = (sod_t >= SOD_LO) & (sod_t <= SOD_HI)
    m_b = (sod_b >= SOD_LO) & (sod_b <= SOD_HI)

    gap_t = np.zeros(len(t_sec), dtype=bool)
    if len(t_sec) > 1:
        gap_t[1:] = np.diff(t_sec) > GAP_ALERTA_S
    gap_b = np.zeros(len(b_sec), dtype=bool)
    if len(b_sec) > 1:
        gap_b[1:] = np.diff(b_sec) > GAP_ALERTA_S

    return {
        "dia": dia_curto,
        "t_sec": t_sec, "b_sec": b_sec,
        "m_t": m_t, "m_b": m_b,
        "gap_t": gap_t, "gap_b": gap_b,
        "last": t["last"].to_numpy(),
        "vol": t["vol"].to_numpy(),
        "lado": t["lado_valido"].to_numpy(),
        "mid": b["mid"].to_numpy(),
        "spread": b["spread"].to_numpy(),
        "Qb": np.column_stack([b[f"Q_b{k}"].to_numpy() for k in range(10)]),
        "Qa": np.column_stack([b[f"Q_a{k}"].to_numpy() for k in range(10)]),
    }


def barras_volume(d, size=VOL_BARRA):
    """Barras de volume sobre os ticks (janela comum) com features do livro.

    Cada barra fecha quando o volume acumulado atinge `size`; o estado do
    livro e' o ultimo snapshot <= ts de fechamento (sem lookahead).  A
    barra e' invalidada se cruza gap > GAP_ALERTA_S (tick ou book).

    Retorna (feat_dict, ok_mask).
    """
    m_t = d["m_t"]
    ts = d["t_sec"][m_t]
    vol = d["vol"][m_t]
    lado = d["lado"][m_t]
    gap_t = d["gap_t"][m_t]
    if len(ts) == 0:
        return None

    cum = np.cumsum(vol)
    total = int(cum[-1] // size)
    if total < 2:
        return None
    fech = np.searchsorted(cum, np.arange(1, total + 1) * size, side="left")
    fech = fech[fech < len(ts)]
    ini = np.concatenate([[0], fech[:-1] + 1])

    m_b = d["m_b"]
    bt = d["b_sec"][m_b]
    bmid = d["mid"][m_b]
    bspread = d["spread"][m_b]
    Qb = d["Qb"][m_b]
    Qa = d["Qa"][m_b]
    b_gap = d["gap_b"][m_b]
    if len(bt) == 0:
        return None

    rows = []
    for k in range(len(fech)):
        i0, i1 = int(ini[k]), int(fech[k])
        if i1 <= i0 or i1 >= len(ts):
            continue
        t_close = ts[i1]
        j = int(np.searchsorted(bt, t_close, side="right")) - 1
        if j < 0:
            continue
        g = bool(gap_t[i0:i1 + 1].any())
        if j >= 0:
            g = g or bool(b_gap[max(j - 1, 0):j + 1].any())
        rows.append((k, t_close, i0, i1, j, g))
    if not rows:
        return None

    idx = np.array([r[0] for r in rows], dtype=np.int64)
    t_close = np.array([r[1] for r in rows], dtype=float)
    i0_arr = np.array([r[2] for r in rows], dtype=np.int64)
    i1_arr = np.array([r[3] for r in rows], dtype=np.int64)
    j_idx = np.array([r[4] for r in rows], dtype=np.int64)
    gap = np.array([r[5] for r in rows], dtype=bool)

    mid = bmid[j_idx]
    spread = bspread[j_idx]
    qb = Qb[j_idx]
    qa = Qa[j_idx]
    j_prev = np.maximum(j_idx - 1, 0)
    mid_prev = bmid[j_prev]
    qb_prev = Qb[j_prev]
    qa_prev = Qa[j_prev]

    dmid = mid - mid_prev
    ofi_l1 = (qb[:, 0] - qb_prev[:, 0]) - (qa[:, 0] - qa_prev[:, 0])
    ofi_25 = ((qb[:, 1:5] - qb_prev[:, 1:5]).sum(axis=1)
              - (qa[:, 1:5] - qa_prev[:, 1:5]).sum(axis=1))

    abuy = np.empty(len(rows))
    asell = np.empty(len(rows))
    for r_i in range(len(rows)):
        sl = slice(i0_arr[r_i], i1_arr[r_i] + 1)
        lb = lado[sl]
        vb = vol[sl]
        abuy[r_i] = vb[lb == 1].sum()
        asell[r_i] = vb[lb == -1].sum()

    feat = {
        "idx": idx, "ts": t_close, "mid": mid, "spread": spread,
        "dmid": dmid, "ofi_l1": ofi_l1, "ofi_25": ofi_25,
        "ag_buy": abuy, "ag_sell": asell, "gap": gap,
    }
    ok = ~gap
    return feat, ok


# --------------------------------------------------------------------------
# nucleo: PE / SampEn / TE-HVG / DFA por dia
# --------------------------------------------------------------------------

N_IAFT_PE = 64        # surrogates IAFT para PE/GWPE (barato, ~2 ms cada)
N_CIRC_PE = 64
N_IAFT_SE = 4         # SampEn: caro (~2 s por chamada a n~1.5e4) -> budget menor
N_CIRC_SE = 6
N_CIRC_TE = 200       # TE/HVG-TE sao baratos -> mais surrogates p/ p nao saturar
N_CIRC_HVG = 100
N_IAFT_DFA = 32
N_CIRC_DFA = 64
SEMIAGEM_SE = True    # SampEn em subamostra intercalada p/ reduzir custo se preciso

PARES_TE = [("ofi_l1", "ofi_25"), ("ofi_l1", "ag_buy"),
            ("ofi_l1", "ag_sell"), ("ofi_l1", "dmid"),
            ("ag_buy", "ag_sell"), ("ofi_25", "dmid"),
            ("ag_buy", "dmid"), ("ag_sell", "dmid")]

# quantis da calibracao DFA (para classificar regime real)
CALIB_DFA = {}


def canais_features(feat, ok):
    """Canais internos do livro (apenas barras validas)."""
    idx = np.where(ok)[0]
    return {
        "ofi_l1": feat["ofi_l1"][idx],
        "ofi_25": feat["ofi_25"][idx],
        "ag_buy": feat["ag_buy"][idx],
        "ag_sell": feat["ag_sell"][idx],
        "dmid": feat["dmid"][idx],
    }


def escreve_manifest(rows, path=MANIFEST):
    """Grava 1 linha JSON por configuracao testada (zero file-drawer)."""
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    return len(rows)


def classifica_dfa(val, escala):
    """Classifica DFA medido vs quantis sinteticos do feed equivalente.

    Usa a tabela global CALIB_DFA (populada em main) -- devolve
    'ABAIXO_P05' | 'DENTRO' | 'ACIMA_P95' | 'SEM_CALIB'.
    """
    if not CALIB_DFA or escala not in CALIB_DFA:
        return "SEM_CALIB"
    c = CALIB_DFA[escala]
    if not np.isfinite(val) or not np.isfinite(c.get("p05", np.nan)):
        return "SEM_CALIB"
    if val < c["p05"]:
        return "ABAIXO_P05"
    if val > c["p95"]:
        return "ACIMA_P95"
    return "DENTRO"


def analisa_dia(dia, feat, ok, budget=None, verbose=True):  # noqa: PLR0912, PLR0915
    """Roda todas as estatisticas de um dia.

    `budget` e' dict opcional com os budgets de surrogate; default usa as
    constantes do modulo.
    """
    b = {"n_iaft_pe": N_IAFT_PE, "n_circ_pe": N_CIRC_PE,
         "n_iaft_se": N_IAFT_SE, "n_circ_se": N_CIRC_SE,
         "n_circ_te": N_CIRC_TE, "n_circ_hvg": N_CIRC_HVG,
         "n_iaft_dfa": N_IAFT_DFA, "n_circ_dfa": N_CIRC_DFA}
    if budget:
        b.update(budget)
    n_iaft_pe = b["n_iaft_pe"]
    n_circ_pe = b["n_circ_pe"]
    n_iaft_se = b["n_iaft_se"]
    n_circ_se = b["n_circ_se"]
    n_circ_te = b["n_circ_te"]
    n_circ_hvg = b["n_circ_hvg"]
    n_iaft_dfa = b["n_iaft_dfa"]
    n_circ_dfa = b["n_circ_dfa"]
    ch = canais_features(feat, ok)
    n = len(ch["ofi_l1"])
    res = {
        "dia": dia, "n_barras": int(n),
        "ts_ini": float(feat["ts"][0]), "ts_fim": float(feat["ts"][-1]),
    }
    # m de PE: N_efetivo >> 10*m! com margem 2x (N_efetivo ~ n de barras)
    cand = [m for m in (3, 4, 5) if n >= 10 * math.factorial(m) * 2]
    m_pe = max(cand) if cand else 3
    res["m_pe"] = m_pe
    res["n_efetivo_pe"] = int(n)

    rng = np.random.default_rng(SEED + int(dia))

    # ---- PE / GWPE por canal + nula (IAFT + circular shift)
    pe_res = {}
    for cname, x in ch.items():
        pe_obs = perm_entropy(x, order=m_pe, normalize=True)
        gw_obs = perm_entropy(x, order=m_pe, normalize=True, weighted=True)
        pe_iaft = np.full(n_iaft_pe, np.nan)
        gw_iaft = np.full(n_iaft_pe, np.nan)
        for s in range(n_iaft_pe):
            xs = iaft(x, rng)
            pe_iaft[s] = perm_entropy(xs, order=m_pe, normalize=True)
            gw_iaft[s] = perm_entropy(xs, order=m_pe, normalize=True,
                                      weighted=True)
        pe_circ = np.full(n_circ_pe, np.nan)
        for s in range(n_circ_pe):
            pe_circ[s] = perm_entropy(circ_shift(x, rng), order=m_pe,
                                      normalize=True)
        pe_res[cname] = {
            "pe": pe_obs, "gwpe": gw_obs,
            "pe_iaft_med": float(np.nanmedian(pe_iaft)),
            "pe_circ_med": float(np.nanmedian(pe_circ)),
            "p_iaft": p_from_null(pe_iaft, pe_obs, "less"),
            "p_circ": p_from_null(pe_circ, pe_obs, "less"),
            "gwpe_iaft_med": float(np.nanmedian(gw_iaft)),
            "p_gwpe_iaft": p_from_null(gw_iaft, gw_obs, "less"),
            "z_iaft": float((pe_obs - np.nanmean(pe_iaft))
                            / (np.nanstd(pe_iaft) + 1e-12)),
        }
    res["pe"] = pe_res

    # ---- SampEn por canal + nula
    # SampEn e' O(n^2): a n~1.5e4 custa ~2.3 s por chamada.  Para caber o orcamento
    # de surrogates (IAFT+circ), usa subamostra intercalada de passo 4
    # (n~3800) no observado E em todo surrogate -- comparacao pareada
    # (mesmo N nos dois lados), o que preserva o teste de permutacao.
    se_res = {}
    passo = 4
    for cname, x in ch.items():
        xs_obs = x[::passo]
        se_obs, a_m, b_m, ne = sampen(xs_obs, m=2, r_frac=0.2)
        se_iaft = np.full(n_iaft_se, np.nan)
        for s in range(n_iaft_se):
            se_iaft[s] = sampen(iaft(x, rng)[::passo], m=2, r_frac=0.2)[0]
        se_circ = np.full(n_circ_se, np.nan)
        for s in range(n_circ_se):
            se_circ[s] = sampen(circ_shift(x, rng)[::passo], m=2,
                                r_frac=0.2)[0]
        se_res[cname] = {
            "sampen": se_obs, "n_efetivo": int(ne),
            "sampen_iaft_med": float(np.nanmedian(se_iaft)),
            "sampen_circ_med": float(np.nanmedian(se_circ)),
            "p_iaft": p_from_null(se_iaft, se_obs, "greater"),
            "p_circ": p_from_null(se_circ, se_obs, "greater"),
            "z_iaft": float((se_obs - np.nanmean(se_iaft))
                            / (np.nanstd(se_iaft) + 1e-12)),
            "passo_subsample": passo,
        }
    res["sampen"] = se_res

    # ---- TE direcional (simbolica por rank+jitter) + HVG-TE
    te_res = {}
    for a, b in PARES_TE:
        xa, xb = ch[a], ch[b]
        te_ab = te_symbolic(xa, xb, bins=3, lag=1, rng=rng)
        te_ba = te_symbolic(xb, xa, bins=3, lag=1, rng=rng)
        hvg_ab = hvgte(xa, xb, lag=1, rng=rng)
        hvg_ba = hvgte(xb, xa, lag=1, rng=rng)
        nul_te = np.full(n_circ_te, np.nan)
        for s in range(n_circ_te):
            nul_te[s] = te_symbolic(xa, circ_shift(xb, rng), bins=3, lag=1,
                                    rng=rng)
        nul_h = np.full(n_circ_hvg, np.nan)
        for s in range(n_circ_hvg):
            nul_h[s] = hvgte(xa, circ_shift(xb, rng), lag=1, rng=rng)
        te_res[f"{a}->{b}"] = {
            "te": te_ab, "te_rev": te_ba,
            "asym": te_ab - te_ba,
            "p_circ": p_from_null(nul_te, te_ab, "greater"),
            "z_circ": float((te_ab - np.nanmean(nul_te))
                            / (np.nanstd(nul_te) + 1e-12)),
            "hvgte": hvg_ab, "hvgte_rev": hvg_ba,
            "p_hvg": p_from_null(nul_h, hvg_ab, "greater"),
            "z_hvg": float((hvg_ab - np.nanmean(nul_h))
                           / (np.nanstd(nul_h) + 1e-12)),
        }
    res["te"] = te_res

    # ---- DFA/Hurst por canal
    dfa_res = {}
    for cname, x in ch.items():
        d_lo = dfa(x, SCALES_DFA)
        h_rs = hurst_rs(x)
        d_iaft = np.full(n_iaft_dfa, np.nan)
        for s in range(n_iaft_dfa):
            d_iaft[s] = dfa(iaft(x, rng), SCALES_DFA)
        d_circ = np.full(n_circ_dfa, np.nan)
        for s in range(n_circ_dfa):
            d_circ[s] = dfa(circ_shift(x, rng), SCALES_DFA)
        dfa_res[cname] = {
            "dfa": d_lo, "hurst_rs": h_rs,
            "dfa_iaft_med": float(np.nanmedian(d_iaft)),
            "dfa_circ_med": float(np.nanmedian(d_circ)),
            "p_iaft": p_from_null(d_iaft, d_lo, "two"),
            "p_circ": p_from_null(d_circ, d_lo, "two"),
            "z_iaft": float((d_lo - np.nanmean(d_iaft))
                            / (np.nanstd(d_iaft) + 1e-12)),
        }
    res["dfa"] = dfa_res
    if verbose:
        print(f"  analisado {dia}: n={n} m_pe={m_pe}")
    return res


def main():  # noqa: PLR0912, PLR0915, PLR0914
    os.makedirs(SAIDA, exist_ok=True)
    global CALIB_DFA

    # ------------------------------------------------------------------
    # (1) Calibracao do vies DFA em janelas curtas (fBm / ruido branco)
    # ------------------------------------------------------------------
    print("Calibrando vies DFA (fBm/ruido branco) em janelas curtas...")
    calib_janelas = dfa_bias_janela(scales=SCALES_DFA,
                                    janelas=(120, 300, 600),
                                    n_cal=120, seed=SEED)
    for W, sub in calib_janelas.items():
        for k, v in sub.items():
            print(f"  W={W} {k}: p05={v['p05']:.3f} p50={v['p50']:.3f} "
                  f"p95={v['p95']:.3f}")
    # tabela global para classificar regime real no WIN: usa wn (W=600)
    CALIB_DFA = {"wn": calib_janelas["600"]["wn"],
                 "fgn_H0.50": calib_janelas["600"]["fgn_H0.50"]}

    # ------------------------------------------------------------------
    # (2) Analise dos 5 dias (janela comum, barras de volume 500)
    # ------------------------------------------------------------------
    print("Carregando e analisando 5 dias...")
    todos = {}
    for dia in DIAS_CURTO:
        d = carrega_dia(dia)
        r = barras_volume(d)
        if r is None:
            print(f"  {dia}: sem barras")
            continue
        feat, ok = r
        print(f"  {dia}: {len(feat['ts'])} barras, {int(ok.sum())} validas "
              f"(gaps {int(feat['gap'].sum())})")
        res = analisa_dia(dia, feat, ok, verbose=False)
        todos[dia] = (feat, ok, res)
        print(f"    n={res['n_barras']} m_pe={res['m_pe']}")

    # ------------------------------------------------------------------
    # (3) DFA/Hurst em janelas curtas (120/300/600 barras) no WIN, por canal
    #     com calibracao por janela (classifica vs p05/p50/p95 sinteticos)
    # ------------------------------------------------------------------
    print("DFA em janelas curtas (120/300/600) ...")
    dfa_janelas_real = {}
    for dia, (feat, ok, res) in todos.items():
        ch = canais_features(feat, ok)
        dfa_janelas_real[dia] = {}
        for cname, x in ch.items():
            row = {}
            for W in (120, 300, 600):
                vals = []
                for s0 in range(0, len(x) - W + 1, W):
                    v = dfa(x[s0:s0 + W], SCALES_DFA)
                    if np.isfinite(v):
                        vals.append(v)
                if not vals:
                    row[str(W)] = {"med": None, "n": 0, "classe": "SEM_DADO"}
                    continue
                med = float(np.median(vals))
                # classifica contra quantis sinteticos do feed 'wn' (W=600)
                c = calib_janelas[str(W)]["wn"]
                if med < c["p05"]:
                    classe = "ABAIXO_P05"
                elif med > c["p95"]:
                    classe = "ACIMA_P95"
                else:
                    classe = "DENTRO"
                row[str(W)] = {"med": med, "n": len(vals), "classe": classe,
                               "q05": c["p05"], "q50": c["p50"],
                               "q95": c["p95"]}
            dfa_janelas_real[dia][cname] = row

    # ------------------------------------------------------------------
    # (4) Agregacao por dia e veredito (inferencia por dia/cluster)
    # ------------------------------------------------------------------
    def _val(dia, bloco, ch, campo):
        return todos[dia][2][bloco][ch].get(campo)

    # PE z_iaft por canal (por dia); p_iaft por dia
    veredito = {}
    for ch_name in ("ofi_l1", "ofi_25", "ag_buy", "ag_sell", "dmid"):
        p_iaft = [todos[d][2]["pe"][ch_name]["p_iaft"] for d in todos]
        gw_p = [todos[d][2]["pe"][ch_name]["p_gwpe_iaft"] for d in todos]
        zs = [todos[d][2]["pe"][ch_name]["z_iaft"] for d in todos]
        n_sig = sum(1 for p in p_iaft if np.isfinite(p) and p < 0.05)
        veredito[f"pe_{ch_name}"] = {
            "p_iaft_by_day": p_iaft, "p_gwpe_iaft_by_day": gw_p,
            "z_iaft_by_day": zs,
            "n_dias_p_lt_05": n_sig,
            "mediana_p": float(np.nanmedian(p_iaft)),
        }
    # SampEn p_circ por dia
    for ch_name in ("ofi_l1", "ofi_25", "ag_buy", "ag_sell", "dmid"):
        p = [todos[d][2]["sampen"][ch_name]["p_circ"] for d in todos]
        veredito[f"sampen_{ch_name}"] = {
            "p_circ_by_day": p,
            "n_dias_p_lt_05": sum(1 for v in p if np.isfinite(v) and v < 0.05),
            "mediana_p": float(np.nanmedian(p)),
        }
    # TE: p_circ por par e dia + z
    for par in [f"{a}->{b}" for a, b in PARES_TE]:
        p = [todos[d][2]["te"][par]["p_circ"] for d in todos]
        z = [todos[d][2]["te"][par]["z_circ"] for d in todos]
        zr = [todos[d][2]["te"][par]["z_hvg"] for d in todos]
        veredito[f"te_{par}"] = {
            "p_circ_by_day": p, "z_circ_by_day": z, "z_hvg_by_day": zr,
            "n_dias_p_lt_05": sum(1 for v in p if np.isfinite(v) and v < 0.05),
            "mediana_p": float(np.nanmedian(p)),
        }
    # DFA: dfa por dia e p_iaft
    for ch_name in ("ofi_l1", "ofi_25", "ag_buy", "ag_sell", "dmid"):
        d_vals = [todos[d][2]["dfa"][ch_name]["dfa"] for d in todos]
        p = [todos[d][2]["dfa"][ch_name]["p_iaft"] for d in todos]
        veredito[f"dfa_{ch_name}"] = {
            "dfa_by_day": d_vals, "p_iaft_by_day": p,
            "mediana_dfa": float(np.nanmedian(d_vals)),
            "n_dias_p_lt_05": sum(1 for v in p if np.isfinite(v) and v < 0.05),
        }

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # (5) Manifest (zero file-drawer) -- 1 linha por teste x 5 dias
    # ------------------------------------------------------------------
    # Cada linha agrega os 5 dias separados no campo by_day e reporta a
    # inferencia por dia (clusters_G = n dias, nao t-stat i.i.d.).
    manifest = []
    cost = CUSTO_ATIVO
    for ch_name in ("ofi_l1", "ofi_25", "ag_buy", "ag_sell", "dmid"):
        # --- PE / GWPE
        pe_by_day = {d: todos[d][2]["pe"][ch_name]["pe"] for d in todos}
        gw_by_day = {d: todos[d][2]["pe"][ch_name]["gwpe"] for d in todos}
        z_by_day = {d: todos[d][2]["pe"][ch_name]["z_iaft"] for d in todos}
        p_by_day = {d: todos[d][2]["pe"][ch_name]["p_iaft"] for d in todos}
        n_sig = sum(1 for v in p_by_day.values() if np.isfinite(v) and v < 0.05)
        manifest.append({
            "agent_id": "4A", "area": "area_4",
            "test_id": f"pe_{ch_name}",
            "hypothesis": ("PE de canal interno < PE de surrogate IAFT "
                           "(estrutura temporal, nao i.i.d.)"),
            "params": {"m": todos[next(iter(todos))][2]["m_pe"],
                       "banda": "janela_comum", "barra_volume": VOL_BARRA,
                       "n_iaft": N_IAFT_PE, "n_circ": N_CIRC_PE},
            "target_type": "estatistica_descritiva",
            "horizon_s": 0.0, "cost_pts": cost,
            "metric_name": "pe_z_iaft", "metric_val": float(np.nanmedian(list(z_by_day.values()))),
            "by_day": {d: {"pe": pe_by_day[d], "gwpe": gw_by_day[d],
                           "z_iaft": z_by_day[d], "p_iaft": p_by_day[d]}
                       for d in todos},
            "n_eff": int(sum(todos[d][2]["n_efetivo_pe"] for d in todos)),
            "clusters_G": len(todos), "p_val_raw": float(np.nanmedian(list(p_by_day.values()))),
            "placebo_val": float(np.nanmedian([todos[d][2]["pe"][ch_name]["pe_circ_med"] for d in todos])),
            "status": ("GO_CANDIDATO" if n_sig >= 4 else "INCONCLUSIVO_G5"),
            "notes": f"n_dias_p<0.05={n_sig}/5; z negativo = PE observado abaixo do IAFT",
        })
        # --- SampEn
        se_by_day = {d: todos[d][2]["sampen"][ch_name]["sampen"] for d in todos}
        p_by_day = {d: todos[d][2]["sampen"][ch_name]["p_circ"] for d in todos}
        n_sig = sum(1 for v in p_by_day.values() if np.isfinite(v) and v < 0.05)
        manifest.append({
            "agent_id": "4A", "area": "area_4",
            "test_id": f"sampen_{ch_name}",
            "hypothesis": "SampEn do canal > SampEn de surrogate circular shift",
            "params": {"m": 2, "r_frac": 0.2, "passo_subsample": 4,
                       "n_iaft": N_IAFT_SE, "n_circ": N_CIRC_SE},
            "target_type": "estatistica_descritiva",
            "horizon_s": 0.0, "cost_pts": cost,
            "metric_name": "sampen", "metric_val": float(np.nanmedian(list(se_by_day.values()))),
            "by_day": {d: {"sampen": se_by_day[d], "p_circ": p_by_day[d]}
                       for d in todos},
            "n_eff": int(todos[next(iter(todos))][2]["sampen"][ch_name]["n_efetivo"]),
            "clusters_G": len(todos), "p_val_raw": float(np.nanmedian(list(p_by_day.values()))),
            "placebo_val": float(np.nanmedian([todos[d][2]["sampen"][ch_name]["sampen_circ_med"] for d in todos])),
            "status": ("GO_CANDIDATO" if n_sig >= 4 else "INCONCLUSIVO_G5"),
            "notes": f"n_dias_p<0.05={n_sig}/5; n_circ pequeno (SampEn e' caro)",
        })
        # --- DFA
        dfa_by_day = {d: todos[d][2]["dfa"][ch_name]["dfa"] for d in todos}
        p_by_day = {d: todos[d][2]["dfa"][ch_name]["p_iaft"] for d in todos}
        n_sig = sum(1 for v in p_by_day.values() if np.isfinite(v) and v < 0.05)
        manifest.append({
            "agent_id": "4A", "area": "area_4",
            "test_id": f"dfa_{ch_name}",
            "hypothesis": ("DFA do canal difere de fBm/ruido branco sintetico "
                           "(vies calibrado em quantis p05/p50/p95)"),
            "params": {"scales": list(SCALES_DFA), "n_iaft": N_IAFT_DFA,
                       "calib_janelas": [120, 300, 600]},
            "target_type": "estatistica_descritiva",
            "horizon_s": 0.0, "cost_pts": cost,
            "metric_name": "dfa", "metric_val": float(np.nanmedian(list(dfa_by_day.values()))),
            "by_day": {d: {"dfa": dfa_by_day[d], "p_iaft": p_by_day[d]}
                       for d in todos},
            "n_eff": int(sum(todos[d][2]["n_efetivo_pe"] for d in todos)),
            "clusters_G": len(todos), "p_val_raw": float(np.nanmedian(list(p_by_day.values()))),
            "placebo_val": float(np.nanmedian([todos[d][2]["dfa"][ch_name]["dfa_circ_med"] for d in todos])),
            "status": ("GO_CANDIDATO" if n_sig >= 4 else "INCONCLUSIVO_G5"),
            "notes": f"n_dias_p<0.05={n_sig}/5; ver dfa_janelas_real em json",
        })
    for par in [f"{a}->{b}" for a, b in PARES_TE]:
        te_by_day = {d: todos[d][2]["te"][par]["te"] for d in todos}
        p_by_day = {d: todos[d][2]["te"][par]["p_circ"] for d in todos}
        z_by_day = {d: todos[d][2]["te"][par]["z_circ"] for d in todos}
        n_sig = sum(1 for v in p_by_day.values() if np.isfinite(v) and v < 0.05)
        manifest.append({
            "agent_id": "4A", "area": "area_4",
            "test_id": f"te_{par}",
            "hypothesis": ("TE direcional do par > null circular shift "
                           "(dependencia temporal alem da marginal)"),
            "params": {"bins": 3, "lag": 1, "n_circ": N_CIRC_TE,
                       "jitter_rank": True},
            "target_type": "estatistica_descritiva",
            "horizon_s": 0.0, "cost_pts": cost,
            "metric_name": "te_z_circ", "metric_val": float(np.nanmedian(list(z_by_day.values()))),
            "by_day": {d: {"te": te_by_day[d], "z_circ": z_by_day[d],
                           "p_circ": p_by_day[d], "te_rev": todos[d][2]["te"][par]["te_rev"]}
                       for d in todos},
            "n_eff": int(sum(todos[d][2]["n_efetivo_pe"] for d in todos)),
            "clusters_G": len(todos), "p_val_raw": float(np.nanmedian(list(p_by_day.values()))),
            "placebo_val": float(np.nanmedian([todos[d][2]["te"][par]["te_rev"] for d in todos])),
            "status": ("GO_CANDIDATO" if n_sig >= 4 else "INCONCLUSIVO_G5"),
            "notes": f"n_dias_p<0.05={n_sig}/5; assim = te - te_rev",
        })
        hv_by_day = {d: todos[d][2]["te"][par]["hvgte"] for d in todos}
        ph_by_day = {d: todos[d][2]["te"][par]["p_hvg"] for d in todos}
        zh_by_day = {d: todos[d][2]["te"][par]["z_hvg"] for d in todos}
        n_sig_h = sum(1 for v in ph_by_day.values() if np.isfinite(v) and v < 0.05)
        manifest.append({
            "agent_id": "4A", "area": "area_4",
            "test_id": f"hvgte_{par}",
            "hypothesis": ("HVG-TE direcional > null circular shift "
                           "(visibilidade horizontal)"),
            "params": {"bins": 3, "lag": 1, "n_circ": N_CIRC_HVG},
            "target_type": "estatistica_descritiva",
            "horizon_s": 0.0, "cost_pts": cost,
            "metric_name": "hvgte_z_circ", "metric_val": float(np.nanmedian(list(zh_by_day.values()))),
            "by_day": {d: {"hvgte": hv_by_day[d], "z_hvg": zh_by_day[d],
                           "p_hvg": ph_by_day[d]} for d in todos},
            "n_eff": int(sum(todos[d][2]["n_efetivo_pe"] for d in todos)),
            "clusters_G": len(todos), "p_val_raw": float(np.nanmedian(list(ph_by_day.values()))),
            "placebo_val": float(np.nanmedian([todos[d][2]["te"][par]["hvgte_rev"] for d in todos])),
            "status": ("GO_CANDIDATO" if n_sig_h >= 4 else "INCONCLUSIVO_G5"),
            "notes": f"n_dias_p<0.05={n_sig_h}/5; grau HVG",
        })
    manifest.append({
        "agent_id": "4A", "area": "area_4",
        "test_id": "resumo_5dias",
        "hypothesis": "consistencia entre 5 dias separados (inferencia por dia)",
        "params": {"dias": DIAS, "janela_comum": [SOD_LO, SOD_HI],
                   "barra_volume": VOL_BARRA, "seed": SEED},
        "target_type": "agregado",
        "horizon_s": 0.0, "cost_pts": CUSTO_ATIVO,
        "metric_name": "veredito_global", "metric_val": None,
        "by_day": {d: {"n_barras": todos[d][2]["n_barras"]} for d in todos},
        "n_eff": int(sum(todos[d][2]["n_efetivo_pe"] for d in todos)),
        "clusters_G": len(todos), "p_val_raw": None, "placebo_val": None,
        "status": "INCONCLUSIVO_G5",
        "notes": "sem validacao multipla; ver resultados_4A.json",
    })

    with open(os.path.join(SAIDA, "resultados_4A.json"), "w",
              encoding="utf-8") as fh:
        json.dump({
            "dias": {k: v[2] for k, v in todos.items()},
            "calib_dfa": calib_janelas,
            "dfa_janelas_real": dfa_janelas_real,
            "veredito": veredito,
        }, fh, indent=2, ensure_ascii=False, default=str)
    escreve_manifest(manifest)
    print(f"OK: {len(manifest)} linhas de manifest, "
          f"{len(todos)} dias, veredito em resultados_4A.json")


if __name__ == "__main__":
    main()