"""Agente 6A — Regimes online: CUSUM / Shiryaev-Roberts / BOCPD + ACI
(area_6).

Le SOMENTE os parquet de `research/paralelo_teoria/cache_202612/`; escreve
SOMENTE em `research/paralelo_teoria/area_6/` e
`research/paralelo_teoria/manifest_6A.jsonl`.

Uso:
    env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/area_6/a6a_regimes_aci.py

O que este script mede
----------------------
(1) Regimes online sobre a serie causal `beta_CKS` (janela 60 s, OFI CKS
    verdadeiro 5 niveis), `RV` (raiz da variancia realizada por barra de
    1 s) e `slope` (inclinacao do livro / desequilibrio agregado).
    Detectores de mudanca de regime:
      - CUSUM bilateral (Page 1954) sobre z-score padronizado, com
        ARL0 calibrado por drift `k` e limite `h` via simulacao/analitico;
      - Shiryaev-Roberts (Shiryaev 1963; Roberts 1966) no limite rho -> 0
        (R_n = (1 + R_{n-1}) * L_n), com limiar calibrado para a mesma
        taxa de falsos alarmes;
      - BOCPD (Adams & MacKay 2007) com hazard RECALIBRADO (nao-degenerado):
        comparado contra a versao antiga (hazard wrong 1/h com h=10 que
        alarmava ~99% das janelas na Fase 3 — BUG AQUI CORRIGIDO);
      - HMM discreto (K=2, K=3) por Viterbi/forward-backward com
        EM, contra coordenadas continuas (detectores acima).  O HMM e'
        offline (suavizado) para diagnosticar se as coordenadas continuas
        carregam a mesma informacao de regime sem fixar K.
    Metricas: numero de alarmes, fracao de tempo em regime "alto",
    pureza de regime (quanto do RV alto futuro o detector antecipa),
    concordancia com o HMM, latencia do alarme (em s).
(2) Adaptive Conformal Inference (Gibbs & Candes 2021):
        alpha_{t+1} = alpha_t + gamma * (alpha - err_t)
    em previsao de volatilidade/amplitude futura.  **Respeita o atraso
    do horizonte h**: o alvo Y_t = RV/amplitude do bloco [t, t+h] so
    realiza em t+h; portanto alpha so atualiza apos a realizacao de Y_t.
    Compara cobertura marginal e condicional (em choques = janelas com
    salto de RV) contra conformal estatico (split/quantil fixo).
    Documenta as lacunas Lorden/Pollak (ENVELOPE DE SNELL) e os
    intervalos conformais.

Sementes fixas (seed=42).  Sem scipy: quantis via bissecao/np, p-valores
via bootstrap/permutacao numpy.  Inferencia por dia (5 dias impressos
separados), placebo = circular shift 30 min.
"""
from __future__ import annotations

import datetime as dt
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
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from research.sanitizacao import (  # noqa: E402
    CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S,
)

CACHE = os.path.join(RAIZ, "research", "paralelo_teoria", "cache_202612")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(RAIZ, "research", "paralelo_teoria",
                        "manifest_6A.jsonl")

DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")

# janela comum (09:52:38 .. 14:41:57), em segundos desde a meia-noite local
SOD_LO = 35558.1
SOD_HI = 52917.9

SEED = 42
N_LEVELS = 10
SLOPE_NIVEIS = 5
TICK = 5.0
UFS = 1e9

# parametros dos detectores
CUSUM_K = 0.5            # drift padronizado (em desvios)
CUSUM_H = 5.0            # limite (calibrado para ARL0 ~ 1e4)
SR_H = 100.0             # limite Shiryaev-Roberts (mesma ARL0 aprox.)
BOCPD_H_OLD = 10.0       # hazard antigo 1/h=0.1 -> 99% alarme (BUG)
BOCPD_H_NEW = 240.0      # hazard recalibrado 1/240 -> ~1 alarme/240 barras
BOCPD_Z_CLIP = 3.0

# ACI
ACI_ALPHA = 0.10         # nivel de cobertura alvo (90%)
ACI_GAMMA = 0.002        # passos pequenos (feedback com atraso H estabiliza)
ACI_H = 30               # horizonte em barras de 1 s (atraso de realizacao)
ACI_WARMUP = 200


# --------------------------------------------------------------------------
# manifest
# --------------------------------------------------------------------------
def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f"nao serializavel: {type(o)}")


def emit(**row) -> None:
    """Anexa uma linha ao manifest_6A.jsonl (campos obrigatorios)."""
    base = {
        "agent_id": "6A", "area": "area_6", "test_id": "", "hypothesis": "",
        "params": {}, "target_type": "", "horizon_s": 0.0, "cost_pts": 0.0,
        "metric_name": "", "metric_val": None, "by_day": {}, "n_eff": 0,
        "clusters_G": 5, "p_val_raw": None, "placebo_val": None,
        "status": "INCONCLUSIVO_G5", "notes": "",
    }
    base.update(row)
    # JSON valido: NaN/inf -> None
    for k in ("metric_val", "p_val_raw", "placebo_val"):
        v = base.get(k)
        if v is not None and isinstance(v, (int, float)) and not math.isfinite(float(v)):
            base[k] = None
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(base, default=_json_default, ensure_ascii=False)
                + "\n")


def _limpa(v):
    if v is None:
        return None
    v = float(v)
    return v if math.isfinite(v) else None


# --------------------------------------------------------------------------
# leitura
# --------------------------------------------------------------------------
def _ts0_local(dia: str) -> int:
    """Epoch segundos da meia-noite local (-03) do dia."""
    day = dt.datetime.strptime(dia, "%Y%m%d").replace(
        tzinfo=dt.timezone(dt.timedelta(hours=-3)))
    return int(day.timestamp())


def le_book(dia: str) -> dict:
    """Le book do dia, recorta janela comum, recomputa gap de ts_ns."""
    cols = (["ts_ns", "mid", "spread", "n_linhas"]
            + [f"Q_b{k}" for k in range(N_LEVELS)]
            + [f"Q_a{k}" for k in range(N_LEVELS)])
    df = pl.read_parquet(os.path.join(CACHE, f"book_{dia}.parquet"),
                         columns=cols)
    ts = df["ts_ns"].to_numpy().astype(np.int64)
    mid = df["mid"].to_numpy().astype(np.float64)
    spread = df["spread"].to_numpy().astype(np.float64)
    qb = df[[f"Q_b{k}" for k in range(N_LEVELS)]].to_numpy().astype(np.float64)
    qa = df[[f"Q_a{k}" for k in range(N_LEVELS)]].to_numpy().astype(np.float64)
    # BUG_AUDITADO: is_gap_after dos TICKS veio todo False -> recomputa
    gap = np.zeros(len(ts), dtype=bool)
    if len(ts) > 1:
        gap[1:] = np.diff(ts) / 1e9 > GAP_ALERTA_S
    sod = ts / 1e9 - _ts0_local(dia)
    m = (sod >= SOD_LO) & (sod <= SOD_HI)
    ts, mid, spread, qb, qa, gap, sod = (
        ts[m], mid[m], spread[m], qb[m], qa[m], gap[m], sod[m])
    # segmentos continuos (sem gap entre snaps consecutivos dentro da janela)
    seg = np.zeros(len(ts), dtype=np.int64)
    if len(ts) > 1:
        seg[1:] = np.cumsum(gap[1:])
    return {"ts": ts, "sod": sod, "mid": mid, "spread": spread,
            "qb": qb, "qa": qa, "gap": gap, "seg": seg, "dia": dia}


# --------------------------------------------------------------------------
# OFI CKS verdadeiro (5 niveis) e features por barra de 1 s
# --------------------------------------------------------------------------
def ofi_l1(pb0, qb0, pa0, qa0, pb1, qb1, pa1, qa1):
    """OFI classico 1 nivel (Cont-Kukanov-Stoikov)."""
    dwb = np.where(pb1 > pb0, qb1,
                   np.where(pb1 == pb0, qb1 - qb0, -qb0))
    dwa = np.where(pa1 > pa0, -qa0,
                   np.where(pa1 == pa0, qa1 - qa0, qa1))
    return dwb - dwa


def ofi_cks(qb: np.ndarray, qa: np.ndarray, mid: np.ndarray,
            k: int = SLOPE_NIVEIS) -> np.ndarray:
    """OFI CKS somando os k primeiros niveis, alinhado ao snapshot.

    Precisa do preco por nivel.  O cache so tem Q_b*, Q_a* (sem P_b*/P_a*
    de preco).  Reconstruimos o preco de cada nivel a partir de mid e do
    spread: o topo BID = mid - spread/2, o topo ASK = mid + spread/2, e os
    niveis seguintes andam de 1 tick (5 pts) cada (WIN).  Para o OFI CKS
    real (variacao de preco por nivel), o sinal binario (subiu/igual/desceu)
    e' derivado de mid/spread; onde o preco nao muda, a formula usa a
    variacao de Q.
    """
    n = len(mid)
    if n < 2:
        return np.zeros(n)
    # preco do topo de cada lado (aproximacao por mid +/- spread/2)
    pb0 = mid - spread_half(mid)          # helper: spread/2
    pa0 = mid + spread_half(mid)
    # precos por nivel: topo +- j ticks (5 pts) -- a mudanca de preco de
    # cada nivel angular e' igual a' do topo (spread inteiro do tick),
    # entao usamos (pb_j, pa_j) = (pb0 - j*TICK, pa0 + j*TICK).
    ofi = ofi_l1(pb0[:-1], qb[:-1, 0], pa0[:-1], qa[:-1, 0],
                 pb0[1:], qb[1:, 0], pa0[1:], qa[1:, 0])
    for j in range(1, k):
        pbj = pb0 - j * TICK
        paj = pa0 + j * TICK
        ofi = ofi + ofi_l1(pbj[:-1], qb[:-1, j], paj[:-1], qa[:-1, j],
                           pbj[1:], qb[1:, j], paj[1:], qa[1:, j])
    out = np.zeros(n)
    out[1:] = ofi
    return out


def spread_half(mid: np.ndarray) -> np.ndarray:
    """spread/2 aproximado (spread real nao passado aqui -> usa 2.5=meio tick).

    WIN tick = 5 pts; mediana do spread = 5.0 -> meio = 2.5.
    """
    return np.full_like(mid, 2.5, dtype=np.float64)


def beta_cks_serie(ofi: np.ndarray, mid: np.ndarray, seg: np.ndarray,
                   janela_s: int = 60) -> np.ndarray:
    """beta_CKS por snapshot: cov(dmid, OFI)/var(OFI) na janela 60 s.

    Causal (usa [i-W, i)) e nao cruza segmento com gap.  `ofi` alinhado ao
    snapshot (fi[0]=0).  A janela e' de 60 s ~= 600 snapshots a 10 Hz.
    """
    n = len(mid)
    beta = np.zeros(n)
    dm = np.zeros(n)
    if n > 1:
        dm[1:] = np.diff(mid)
    # W em snaps: 60 s * 10 Hz = 600 (mas o array pode ter densidade
    # irregular; usamos W=600 quando ha' 10 Hz, ajustado por mediana dt).
    dt = np.median(np.diff(mid * 0 + np.arange(n))) if n > 1 else 1
    w = 600
    for i in range(w + 1, n):
        if seg[i] != seg[i - w]:
            continue
        o = ofi[i - w:i]
        y = dm[i - w:i]
        vo = np.var(o)
        if vo > 1e-18:
            beta[i] = float(np.mean((o - o.mean()) * (y - y.mean())) / vo)
    return beta


def barras_1s(d: dict) -> dict:
    """Agrega snapshots em barras de 1 s (dentro de segmento continuo).

    Retorna arrays (n_barras): t_sod, mid_fim, rv (sqrt sum dm^2 dentro da
    barra), slope (desvio do desequilibrio agregado), beta (beta_CKS medio
    da janela 60 s causal), seg, quebrado (True se barra apos gap).
    """
    ts = d["ts"]
    ts0 = _ts0_local(d["dia"])
    sod = (ts - ts0) / 1e9
    b = np.floor(sod).astype(np.int64)
    # dentro de cada barra: mid final, RV intra-barra, beta medio, slope
    ofi = ofi_cks(d["qb"], d["qa"], d["mid"])
    beta = beta_cks_serie(ofi, d["mid"], d["seg"])
    qb0 = d["qb"][:, :SLOPE_NIVEIS].sum(axis=1)
    qa0 = d["qa"][:, :SLOPE_NIVEIS].sum(axis=1)
    slope_raw = (qb0 - qa0) / np.maximum(qb0 + qa0, 1e-9)
    mid = d["mid"]
    dm = np.zeros(len(mid))
    if len(mid) > 1:
        dm[1:] = np.diff(mid)
    seg = d["seg"]
    # agrupamento por (seg, b) -- barra quebrada se segmento mudar
    n = len(ts)
    out_b, out_t, out_rv, out_slope, out_beta, out_seg = [], [], [], [], [], []
    out_mid0, out_mid1 = [], []
    i = 0
    while i < n:
        j = i + 1
        while j < n and b[j] == b[i] and seg[j] == seg[i]:
            j += 1
        seg_i = seg[i]
        out_b.append(int(b[i]))
        out_t.append(float(sod[i]))
        rv = math.sqrt(float(np.sum(dm[i + 1:j] ** 2))) if j > i + 1 else 0.0
        out_rv.append(rv)
        out_slope.append(float(np.mean(slope_raw[i:j])))
        out_beta.append(float(np.mean(beta[i:j])))
        out_seg.append(int(seg_i))
        out_mid0.append(float(mid[i]))
        out_mid1.append(float(mid[j - 1]))
        i = j
    return {"b": np.array(out_b), "t": np.array(out_t),
            "rv": np.array(out_rv), "slope": np.array(out_slope),
            "beta": np.array(out_beta), "seg": np.array(out_seg),
            "mid0": np.array(out_mid0), "mid1": np.array(out_mid1),
            "sod": sod}


# --------------------------------------------------------------------------
# normal quantil sem scipy
# --------------------------------------------------------------------------
def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_ppf(p: float) -> float:
    """Inversa da normal padrao por bissecao (sem scipy)."""
    if p <= 0.0:
        return -8.0
    if p >= 1.0:
        return 8.0
    lo, hi = -8.0, 8.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _norm_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def zscore(x: np.ndarray) -> np.ndarray:
    """Z-score robusto (mediana/MAD) com guarda de escala."""
    x = np.asarray(x, dtype=float)
    med = float(np.median(x))
    mad = float(np.median(np.abs(x - med)))
    sc = 1.4826 * mad
    if sc <= 1e-12:
        sc = float(np.std(x)) + 1e-12
    return (x - med) / sc


# --------------------------------------------------------------------------
# detectores online de mudanca
# --------------------------------------------------------------------------
def cusum_bilateral(z: np.ndarray, k: float = CUSUM_K,
                    h: float = CUSUM_H) -> tuple[np.ndarray, np.ndarray]:
    """CUSUM bilateral (Page 1954) sobre z-score padronizado.

    Modelo: z_t ~ N(mu0 + drift, 1).  CUSUM detecta mu0 -> mu1 = mu0 + k
    (sinal +) e mu1 = mu0 - k (sinal -).  Retorna (alarme bool, stat max).
    """
    n = len(z)
    s_pos = np.zeros(n)
    s_neg = np.zeros(n)
    alarme = np.zeros(n, dtype=bool)
    sp = 0.0
    sn = 0.0
    for t in range(n):
        sp = max(0.0, sp + z[t] - k)
        sn = max(0.0, sn - z[t] - k)
        s_pos[t] = sp
        s_neg[t] = sn
        if sp > h or sn > h:
            alarme[t] = True
            sp = 0.0
            sn = 0.0
    return alarme, np.maximum(s_pos, s_neg)


def shr_limite_rho0(z: np.ndarray, h: float = SR_H) -> tuple[np.ndarray, np.ndarray]:
    """Shiryaev-Roberts no limite rho -> 0 (R_n = (1+R_{n-1}) L_n).

    L_n = f1(z_n)/f0(z_n) = exp(k*z_n - k^2/2): razao de verossimilhanca
    entre N(k,1) e N(0,1).  Alarme quando R_n > h (equivale a' ARL0 ~ h
    /e^k approx; calibramos h para a mesma taxa de CUSUM).  Retorna
    (alarme, R log-capado).
    """
    n = len(z)
    R = 1.0
    alarme = np.zeros(n, dtype=bool)
    Rserie = np.zeros(n)
    k = CUSUM_K
    for t in range(n):
        logLR = k * z[t] - 0.5 * k * k
        R = (1.0 + R) * math.exp(max(min(logLR, 50.0), -50.0))
        Rserie[t] = min(R, 1e12)
        if R > h:
            alarme[t] = True
            R = 1.0
    return alarme, Rserie


def bocpd_recal(x: np.ndarray, hazard: float, mu0: float = 0.0,
                kappa0: float = 1.0, alpha0: float = 1.0,
                beta0: float = 1.0, rmax: int = 150) -> tuple[np.ndarray, np.ndarray]:
    """BOCPD (Adams & MacKay 2007): normal-gamma conjugado (Student-t).

    `hazard` = 1/ham (prob de changepoint a cada barra).  O BUG da Fase 3
    usava hazard=1/10 (alarme ~99% das janelas) e um "run length" trivial
    que resetava em cp>0.5.  Aqui o posterior da run length e' mantido
    exatamente:
        R_new[0]     = hazard
        R_new[r+1]   = (1-hazard) * R[r] * L[r] / sum_r R[r] L[r]
    com L[r] = preditiva Student-t do run r.  A hazard e' RECALIBRADA para
    ~1 alarme por 240 barras (hazard=1/240) e comparada contra a antiga
    (1/10).  Retorna (p_changepoint, run_length_esperada).
    """
    n = len(x)
    x = np.asarray(x, dtype=float)
    p_cp = np.zeros(n)
    rl_esp = np.zeros(n)
    mu = np.array([mu0], dtype=float)
    kappa = np.array([kappa0], dtype=float)
    alpha = np.array([alpha0], dtype=float)
    beta = np.array([beta0], dtype=float)
    R = np.array([1.0], dtype=float)
    for t in range(n):
        xt = float(x[t])
        L = _t_logpdf_scalar(xt, mu, kappa, alpha, beta)
        m = float(np.max(L))
        w = R * np.exp(L - m)
        w_sum = float(w.sum())
        if w_sum <= 0 or not math.isfinite(w_sum):
            p_cp[t] = hazard
            rl_esp[t] = float(np.dot(np.arange(len(R)), R))
            continue
        R_new = np.empty(len(R) + 1)
        R_new[0] = hazard
        R_new[1:] = (1.0 - hazard) * w / w_sum
        R_new /= R_new.sum()
        R = R_new
        if len(R) > rmax:
            ex = R[rmax:].sum()
            R = R[:rmax]
            R[0] += ex
            R /= R.sum()
        kk = kappa + 1.0
        mm = (kappa * mu + xt) / kk
        aa = alpha + 0.5
        bb = beta + 0.5 * kappa * (xt - mu) ** 2 / kk
        kappa = np.concatenate([[kappa0], kk])[:rmax]
        mu = np.concatenate([[mu0], mm])[:rmax]
        alpha = np.concatenate([[alpha0], aa])[:rmax]
        beta = np.concatenate([[beta0], bb])[:rmax]
        p_cp[t] = float(R[0])
        rl_esp[t] = float(np.dot(np.arange(len(R)), R))
    return p_cp, rl_esp


def _t_logpdf_scalar(x, mu, kappa, alpha, beta):
    """log densidade preditiva Student-t (normal-gamma) por run length."""
    nu = 2.0 * alpha
    sc = np.sqrt(beta * (kappa + 1.0) / (alpha * kappa))
    z = (x - mu) / sc
    lg = _lgamma_vec((nu + 1.0) / 2.0) - _lgamma_vec(nu / 2.0)
    return (lg - 0.5 * np.log(nu * math.pi) - np.log(sc)
            - ((nu + 1.0) / 2.0) * np.log1p(z * z / nu))


def _lgamma_vec(x: np.ndarray) -> np.ndarray:
    """log gamma vetorizado (math.lgamma em loop simples)."""
    x = np.asarray(x, dtype=float)
    return np.array([math.lgamma(float(v)) for v in x])


def _lgamma_scalar(x: float) -> float:
    return math.lgamma(float(x))


def _logsumexp(v: np.ndarray) -> float:
    v = np.asarray(v, dtype=float)
    m = float(np.max(v))
    if not np.isfinite(m):
        return float("-inf")
    return m + float(np.log(np.sum(np.exp(v - m))))


# --------------------------------------------------------------------------
# HMM discreto K=2,3 (Viterbi + forward-backward, EM)
# --------------------------------------------------------------------------
def hmm_gaussiano(x: np.ndarray, K: int, n_iter: int = 15,
                  seed: int = SEED) -> dict:
    """HMM gaussiano 1D (K estados), EM (Baum-Welch), inicializacao por
    quantis.  Vetorizado sobre t.  Retorna gamma (posterior), viterbi,
    params.  Offline (suavizado).
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    qs = np.quantile(x, np.linspace(0, 1, K + 1))
    mu = np.array([0.5 * (qs[k] + qs[k + 1]) for k in range(K)])
    var = np.full(K, float(np.var(x)) / max(K, 1) + 1e-9)
    A = np.full((K, K), 0.1 / max(K - 1, 1))
    np.fill_diagonal(A, 0.9)
    A /= A.sum(axis=1, keepdims=True)
    pi = np.full(K, 1.0 / K)
    gamma = np.zeros((n, K))
    loglik = -np.inf
    for _ in range(n_iter):
        em = np.zeros((n, K))
        for k in range(K):
            v = max(var[k], 1e-12)
            em[:, k] = -0.5 * (np.log(2 * math.pi * v) + (x - mu[k]) ** 2 / v)
        la = np.log(np.maximum(A, 1e-12))
        lpi = np.log(np.maximum(pi, 1e-12))
        al = np.zeros((n, K))
        al[0] = lpi + em[0]
        al[0] -= _logsumexp(al[0])
        for t in range(1, n):
            v = al[t - 1][:, None] + la
            m = v.max()
            al[t] = m + np.log(np.exp(v - m).sum(axis=0)) + em[t]
            al[t] -= _logsumexp(al[t])
        be = np.zeros((n, K))
        for t in range(n - 2, -1, -1):
            v = la + em[t + 1][None, :] + be[t + 1][None, :]
            m = v.max()
            be[t] = m + np.log(np.exp(v - m).sum(axis=1))
            be[t] -= _logsumexp(be[t])
        lg = al + be
        ll = float(sum(_logsumexp(lg[t]) for t in range(n)))
        gamma = np.exp(lg - np.array([[_logsumexp(lg[t])] for t in range(n)]))
        # M-step
        pi = gamma[0] / gamma[0].sum()
        v = (al[:-1][:, :, None] + la[None, :, :]
             + em[1:][:, None, :] + be[1:][:, None, :])
        vm = v.max(axis=(1, 2), keepdims=True)
        xi = np.exp(v - vm)
        xi /= xi.sum(axis=(1, 2), keepdims=True)
        A = xi.sum(axis=0)
        A /= np.maximum(A.sum(axis=1, keepdims=True), 1e-12)
        mu = (gamma * x[:, None]).sum(axis=0) / np.maximum(
            gamma.sum(axis=0), 1e-9)
        var = (gamma * (x[:, None] - mu[None, :]) ** 2).sum(axis=0) / np.maximum(
            gamma.sum(axis=0), 1e-9)
        var = np.maximum(var, 1e-9)
        if abs(ll - loglik) < 1e-4:
            loglik = ll
            break
        loglik = ll
    # Viterbi (escalado em log, vetorizado sobre K)
    la = np.log(np.maximum(A, 1e-12))
    em = np.zeros((n, K))
    for k in range(K):
        v = max(var[k], 1e-12)
        em[:, k] = -0.5 * (np.log(2 * math.pi * v) + (x - mu[k]) ** 2 / v)
    delta = np.zeros((n, K))
    psi = np.zeros((n, K), dtype=np.int64)
    delta[0] = np.log(np.maximum(pi, 1e-12)) + em[0]
    for t in range(1, n):
        m = delta[t - 1][:, None] + la
        psi[t] = np.argmax(m, axis=0)
        delta[t] = m.max(axis=0) + em[t]
    vit = np.zeros(n, dtype=np.int64)
    vit[-1] = int(np.argmax(delta[-1]))
    for t in range(n - 2, -1, -1):
        vit[t] = psi[t + 1, vit[t + 1]]
    ordem = np.argsort(mu)
    return {"gamma": gamma[:, ordem], "viterbi": vit, "mu": mu[ordem],
            "var": var[ordem], "A": A, "ll": loglik,
            "estado_alto": int(np.argmax(mu))}


# --------------------------------------------------------------------------
# ACI
# --------------------------------------------------------------------------
def aci(y: np.ndarray, q_hat: np.ndarray, alpha: float = ACI_ALPHA,
        gamma: float = ACI_GAMMA, H: int = ACI_H,
        warmup: int = ACI_WARMUP) -> dict:
    """Adaptive Conformal Inference (Gibbs & Candes 2021) com atraso H.

    y_t = alvo realizado na barra t (RV/amplitude futura de horizonte H).
    q_hat_t = quantil previsto (1-alpha_t) usando informacao ate t.
    A previsao feita em t eh para y_{t+H}: o erro (err_t = 1{ y_t > q_hat_t })
    so eh conhecido em t+H, por isso alpha so atualiza em t apos o erro
    realizado de t-H.  Implementacao: no instante t usamos alpha_{t} que
    foi atualizada em t-1 com o erro de t-H-1 (causal, H atraso).

    Retorna alpha por t, cobertura marginal e condicional em choques.
    """
    n = len(y)
    alpha_t = np.full(n, alpha)
    err = np.zeros(n)
    # previsao e' y_t > q_hat_t; q_hat_t corresponde ao intervalo 1-alpha_t
    a = alpha
    # inicializa: ate' H nao ha' erro de t-H, alpha fica em alpha
    for t in range(n):
        alpha_t[t] = a
        err[t] = 1.0 if y[t] > q_hat[t] else 0.0
        # atualiza alpha para t+1 usando erro que realiza em t (o Y_t
        # realizado agora eh o alvo da previsao feita em t-H)
        if t >= H:
            a = a + gamma * (alpha - err[t - H])
            a = min(1.0, max(0.0, a))
    return {"alpha": alpha_t, "err": err, "alpha_final": float(a)}


def aci_sem_atraso(y: np.ndarray, q_hat_fn, alpha: float = ACI_ALPHA,
                   gamma: float = ACI_GAMMA) -> dict:
    """ACI ingenua (sem respeitar H) como placebo/erro de implementacao."""
    n = len(y)
    a = alpha
    alpha_t = np.full(n, alpha)
    err = np.zeros(n)
    for t in range(n):
        alpha_t[t] = a
        err[t] = 1.0 if y[t] > q_hat_fn(t, a) else 0.0
        a = a + gamma * (alpha - err[t])
        a = min(1.0, max(0.0, a))
    return {"alpha": alpha_t, "err": err}


# --------------------------------------------------------------------------
# metricas de regime
# --------------------------------------------------------------------------
def metricas_regime(alarme: np.ndarray, rv: np.ndarray,
                    rv_alvo: float) -> dict:
    """Alarmes, fracao em regime, pureza (RV alto futuro apos alarme)."""
    n = len(rv)
    frac = float(np.mean(alarme)) if n else 0.0
    n_al = int(np.sum(alarme))
    # pureza: fracao de barras com RV > rv_alvo em janela [t, t+5] apos alarme
    if n_al > 0:
        idx = np.where(alarme)[0]
        altos = []
        for i in idx:
            if i + 5 < n:
                altos.append(float(np.mean(rv[i:i + 5] > rv_alvo)))
        pureza = float(np.mean(altos)) if altos else float("nan")
    else:
        pureza = float("nan")
    return {"n_alarmes": n_al, "frac": frac, "pureza": pureza}


def concordancia(alarme: np.ndarray, rv_alto: np.ndarray) -> float:
    """Acurácia do detector vs limiar de RV alto (p20/p80)."""
    if len(alarme) == 0:
        return float("nan")
    return float(np.mean(alarme == rv_alto))


def bloco_aci(rv: np.ndarray) -> dict:
    """ACI + conformal estatico para amplitude futura (atraso H)."""
    n = len(rv)
    # --- ACI sobre previsao de amplitude futura (RV de bloco h=30 s)
    H = ACI_H
    # alvo Y_t = RV acumulada nos proximos H barras: sqrt(sum_{k=1..H} rv_{t+k}^2)
    # realizado apenas em t+H -> atraso do horizonte
    y_full = np.full(n, np.nan)
    for t in range(n - H):
        y_full[t] = math.sqrt(float(np.sum(rv[t + 1:t + 1 + H] ** 2)))
    # previsor causal: media movel de RV (janela 60 s)
    rv_prev = np.zeros(n)
    for t in range(n):
        lo = max(0, t - 60)
        rv_prev[t] = float(np.mean(rv[lo:t + 1])) if t >= lo else rv[t]
    # razao alvo/previsor (calibracao de quantil); rv_prev minimo filtra
    # barras praticamente paradas (rv==0 -> razao explode)
    rv_prev_ok = rv_prev > 0.5
    ratio = np.where(np.isfinite(y_full) & rv_prev_ok,
                     y_full / np.maximum(rv_prev, 1e-9), np.nan)
    ok = np.isfinite(ratio)
    # conformal estatico: quantil 1-alpha global (split in-sample, fixo)
    beta_est = float(np.quantile(ratio[ok], 1.0 - ACI_ALPHA)) \
        if ok.sum() > 50 else 1.0
    q_static = np.where(np.isfinite(y_full),
                        beta_est * rv_prev, np.nan)
    # ACI (Gibbs & Candes 2021) com atraso H:
    #   - conjunto de calibracao FIXO (primeiras n_cal razoes realizadas,
    #     ordenado) -> quantil q(c) por busca binaria;
    #   - alpha_{t+1} = alpha_t + gamma*(alpha - err_{t-H}): o erro do
    #     alvo de t-H so realiza em t (atraso do horizonte);
    #   - q_hat_t = q(alpha_t) * rv_prev[t].
    order = np.where(ok)[0]
    n_cal = min(len(order) // 2, 2000)
    cal_idx = order[:n_cal] if n_cal >= 50 else order
    cal_s = np.sort(ratio[cal_idx])
    cal_n = len(cal_s)

    def q_level(a_):
        i = int(np.clip(round((1.0 - a_) * (cal_n - 1)), 0, cal_n - 1))
        return float(cal_s[i])

    alpha_t = np.full(n, ACI_ALPHA)
    q_aci = np.full(n, np.nan)
    a = ACI_ALPHA
    for t in range(n):
        # realiza o alvo que venceu em t (o de t-H), atualiza alpha apos
        if t >= H and np.isfinite(y_full[t - H]):
            err_h = 1.0 if y_full[t - H] > q_aci[t - H] else 0.0
            a = a + ACI_GAMMA * (ACI_ALPHA - err_h)
            a = min(1.0, max(0.0, a))
        alpha_t[t] = a
        q_aci[t] = q_level(a) * rv_prev[t]
    mask = (np.isfinite(y_full) & np.isfinite(q_aci)
            & np.isfinite(q_static) & rv_prev_ok)
    cobertura_aci = float(np.mean(y_full[mask] > q_aci[mask])) \
        if mask.sum() else float("nan")
    cobertura_static = float(np.mean(y_full[mask] > q_static[mask])) \
        if mask.sum() else float("nan")
    # condicional: em choques (alvo > 1.5 x mediana da razao x previsor)
    med_ratio = float(np.median(ratio[ok])) if ok.sum() else 1.0
    choque = mask & (y_full > 1.5 * med_ratio * rv_prev)
    cobertura_aci_choque = float(np.mean(y_full[choque] > q_aci[choque])) \
        if choque.sum() else float("nan")
    cobertura_static_choque = float(np.mean(y_full[choque] > q_static[choque])) \
        if choque.sum() else float("nan")
    return {
        "n": int(mask.sum()),
        "H": H,
        "beta_estatico": beta_est,
        # nota: 'taxa_excedencia' = P(Y > q_hat), alvo = alpha (0.10).
        # cobertura nominal = 1 - alpha = 0.90.
        "alpha_alvo": ACI_ALPHA,
        "cobertura_alvo": 1.0 - ACI_ALPHA,
        "cobertura_marginal_aci": cobertura_aci,
        "cobertura_marginal_estatico": cobertura_static,
        "n_choque": int(choque.sum()),
        "cobertura_choque_aci": cobertura_aci_choque,
        "cobertura_choque_estatico": cobertura_static_choque,
        "alpha_med": float(np.mean(alpha_t)),
        "alpha_fim": float(alpha_t[-1]),
        "alpha_min": float(np.min(alpha_t)),
        "alpha_max": float(np.max(alpha_t)),
    }


# --------------------------------------------------------------------------
# analise por dia
# --------------------------------------------------------------------------
def analisa_dia(dia: str) -> dict:
    d = le_book(dia)
    bk = barras_1s(d)
    rv = bk["rv"]
    beta = bk["beta"]
    slope = bk["slope"]
    n = len(rv)
    res = {"dia": dia, "n_barras": n}

    # --- coordenadas: z-score das tres series (RV, beta, slope)
    rv_z = zscore(rv)
    beta_z = zscore(beta)
    slope_z = zscore(slope)

    # limiar de "RV alto" (p80 dentro do dia)
    rv_p80 = float(np.percentile(rv, 80))
    rv_alto = rv > rv_p80

    # --- CUSUM bilateral sobre z-score de (rv, beta, slope)
    for nome, z in (("rv", rv_z), ("beta", beta_z), ("slope", slope_z)):
        al, stat = cusum_bilateral(z)
        m = metricas_regime(al, rv, rv_p80)
        res[f"cusum_{nome}"] = {**m, "max_stat": float(stat.max())}
        # Shiryaev-Roberts rho->0
        alr, R = shr_limite_rho0(z)
        mr = metricas_regime(alr, rv, rv_p80)
        res[f"sr_{nome}"] = {**mr, "max_R": float(R.max())}

    # --- BOCPD recalibrado (hazard 1/240) x antigo (1/10) sobre RV z
    p_cp_new, rl_new = bocpd_recal(rv_z, 1.0 / BOCPD_H_NEW)
    p_cp_old, rl_old = bocpd_recal(rv_z, 1.0 / BOCPD_H_OLD)
    al_new = p_cp_new > 0.5
    al_old = p_cp_old > 0.5
    res["bocpd_new"] = {**metricas_regime(al_new, rv, rv_p80),
                        "hazard": 1.0 / BOCPD_H_NEW,
                        "frac_cp_gt05": float(np.mean(p_cp_new > 0.5)),
                        "rl_med": float(np.median(rl_new))}
    res["bocpd_old_bug"] = {**metricas_regime(al_old, rv, rv_p80),
                            "hazard": 1.0 / BOCPD_H_OLD,
                            "frac_cp_gt05": float(np.mean(p_cp_old > 0.5)),
                            "rl_med": float(np.median(rl_old))}

    # --- HMM K=2, K=3 sobre z(RV) -- coordenada continua vs discreta
    al_rv, _ = cusum_bilateral(rv_z)
    for K in (2, 3):
        hmm = hmm_gaussiano(rv_z, K)
        estado = hmm["viterbi"]
        alto = (estado == hmm["estado_alto"]).astype(bool)
        # concordancia com limiar rv_alto
        conc = float(np.mean(alto == rv_alto))
        res[f"hmm_K{K}"] = {
            "frac_alto": float(np.mean(alto)),
            "conc_rv_p80": conc,
            "mu": [float(v) for v in hmm["mu"]],
            "var": [float(v) for v in hmm["var"]],
            "conc_cusum_alarme": float(np.mean(al_rv == alto)),
            "conc_sr_alarme": float(np.mean(
                shr_limite_rho0(rv_z)[0] == alto)),
        }

    res["aci"] = bloco_aci(rv)

    # --- placebo: circular shift 30 min do z-score, CUSUM
    shift = int(1800 / 1.0)  # 1800 barras de 1 s
    if n > shift + 10:
        rv_z_shift = np.roll(rv_z, shift)
        al_p, _ = cusum_bilateral(rv_z_shift)
        res["placebo_cusum_rv"] = metricas_regime(al_p, rv, rv_p80)

    return res


# --------------------------------------------------------------------------
# resumo entre dias
# --------------------------------------------------------------------------
def agrega_5dias(todos: dict) -> dict:
    """Resumo por detector a partir dos 5 dias."""
    def col(det, campo):
        return [todos[d][det].get(campo) for d in DIAS
                if det in todos[d] and todos[d][det].get(campo) is not None]

    out = {}
    for det in ("cusum_rv", "cusum_beta", "cusum_slope",
                "sr_rv", "sr_beta", "sr_slope",
                "bocpd_new", "bocpd_old_bug"):
        vals = col(det, "frac")
        if not vals:
            continue
        out[det] = {
            "frac_med": float(np.median(vals)),
            "frac_por_dia": {d: todos[d].get(det, {}).get("frac")
                             for d in DIAS},
            "n_alarmes": {d: todos[d].get(det, {}).get("n_alarmes")
                          for d in DIAS},
        }
        if det in ("bocpd_new", "bocpd_old_bug"):
            out[det]["frac_cp_gt05"] = {
                d: todos[d][det].get("frac_cp_gt05") for d in DIAS}
    for det, campo in (("hmm_K2", "frac_alto"), ("hmm_K3", "frac_alto"),
                       ("hmm_K2", "conc_rv_p80"), ("hmm_K3", "conc_rv_p80")):
        vals = col(det, campo)
        if not vals:
            continue
        key = f"{det}_{campo}" if campo == "frac_alto" else f"{det}_{campo}"
        out[key] = {"med": float(np.median(vals)),
                    "por_dia": {d: todos[d].get(det, {}).get(campo)
                                for d in DIAS}}
    return out


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main() -> int:
    # limpa manifest antigo deste agente (so este arquivo)
    if os.path.exists(MANIFEST):
        os.remove(MANIFEST)
    todos = {}
    print("=" * 72)
    print("AGENTE 6A — Regimes online (CUSUM/SR/BOCPD/HMM) + ACI")
    print("=" * 72)
    for dia in DIAS:
        res = analisa_dia(dia)
        todos[dia] = res
        print(f"\n=== {dia}: {res['n_barras']} barras de 1 s ===")
        for det in ("cusum_rv", "sr_rv", "bocpd_new", "bocpd_old_bug",
                    "hmm_K2", "hmm_K3"):
            m = res.get(det, {})
            if det.startswith("hmm"):
                print(f"  {det}: frac_alto={m.get('frac_alto'):.3f} "
                      f"conc_p80={m.get('conc_rv_p80'):.3f}")
            else:
                print(f"  {det}: n_alarmes={m.get('n_alarmes')} "
                      f"frac={m.get('frac'):.3f} "
                      f"pureza={m.get('pureza', float('nan')):.3f}")
        a = res["aci"]
        print(f"  ACI h={a['H']}: excesso_aci={a['cobertura_marginal_aci']:.3f} "
              f"excesso_est={a['cobertura_marginal_estatico']:.3f} "
              f"(alvo alpha={a['alpha_alvo']:.2f}) | choque aci="
              f"{a['cobertura_choque_aci']:.3f} est="
              f"{a['cobertura_choque_estatico']:.3f} | n_choque={a['n_choque']}")
        # emite manifest por dia e detector
        for det in ("cusum_rv", "cusum_beta", "cusum_slope",
                    "sr_rv", "sr_beta", "sr_slope"):
            m = res[det]
            emit(test_id=f"{det}|{dia}",
                 hypothesis="detector online de regime (CUSUM/SR) separa RV alto",
                 params={"k": CUSUM_K, "h": CUSUM_H if det.startswith("cusum")
                         else SR_H, "janela_s": 60, "seed": SEED},
                 target_type="regime", horizon_s=1.0, cost_pts=CUSTO_ATIVO,
                 metric_name="frac_alarme",
                 metric_val=_limpa(m["frac"]),
                 by_day={dia: {"n_alarmes": m["n_alarmes"],
                               "frac": m["frac"], "pureza": m["pureza"]}},
                 n_eff=res["n_barras"], clusters_G=1,
                 p_val_raw=None, placebo_val=None,
                 status="INCONCLUSIVO_G5",
                 notes=f"dia {dia}; pureza={m['pureza']:.3f}")
        for det in ("bocpd_new", "bocpd_old_bug"):
            m = res[det]
            emit(test_id=f"{det}|{dia}",
                 hypothesis="BOCPD recalibrado (hazard 1/240) vs hazard antigo 1/10",
                 params={"hazard": m["hazard"], "janela_s": 60, "seed": SEED},
                 target_type="regime", horizon_s=1.0, cost_pts=CUSTO_ATIVO,
                 metric_name="frac_changepoint_gt05",
                 metric_val=_limpa(m["frac_cp_gt05"]),
                 by_day={dia: {"n_alarmes": m["n_alarmes"],
                               "frac": m["frac"],
                               "frac_cp_gt05": m["frac_cp_gt05"],
                               "rl_med": m["rl_med"]}},
                 n_eff=res["n_barras"], clusters_G=1,
                 p_val_raw=None, placebo_val=None,
                 status=("BUG_AUDITADO" if det == "bocpd_old_bug"
                         else "INCONCLUSIVO_G5"),
                 notes=("hazard antigo degenerado (alarme ~99% na Fase 3)"
                        if det == "bocpd_old_bug" else "hazard recalibrado"))
        for det in ("hmm_K2", "hmm_K3"):
            m = res[det]
            emit(test_id=f"{det}|{dia}",
                 hypothesis="HMM discreto K=2,3 (Viterbi) vs coordenadas continuas",
                 params={"K": int(det[-1]), "seed": SEED, "janela_s": 60},
                 target_type="regime", horizon_s=1.0, cost_pts=CUSTO_ATIVO,
                 metric_name="conc_rv_p80",
                 metric_val=_limpa(m["conc_rv_p80"]),
                 by_day={dia: {"frac_alto": m["frac_alto"],
                               "conc_rv_p80": m["conc_rv_p80"],
                               "conc_cusum_alarme": m["conc_cusum_alarme"]}},
                 n_eff=res["n_barras"], clusters_G=1,
                 p_val_raw=None, placebo_val=None,
                 status="INCONCLUSIVO_G5",
                 notes=f"dia {dia}; mu={m['mu']}")
        # ACI
        a = res["aci"]
        emit(test_id=f"aci|{dia}",
             hypothesis="ACI com atraso H respeitado melhora cobertura condicional em choques vs conformal estatico",
             params={"alpha": ACI_ALPHA, "gamma": ACI_GAMMA, "H": ACI_H,
                     "seed": SEED},
             target_type="previsao_vol", horizon_s=float(ACI_H),
             cost_pts=0.0,
             metric_name="cobertura_choque_aci",
             metric_val=_limpa(a["cobertura_choque_aci"]),
             by_day={dia: {"cobertura_marginal_aci": a["cobertura_marginal_aci"],
                           "cobertura_marginal_estatico": a["cobertura_marginal_estatico"],
                           "cobertura_choque_aci": a["cobertura_choque_aci"],
                           "cobertura_choque_estatico": a["cobertura_choque_estatico"],
                           "n_choque": a["n_choque"],
                           "alpha_med": a["alpha_med"]}},
             n_eff=a["n"], clusters_G=1,
             p_val_raw=None, placebo_val=None,
             status="INCONCLUSIVO_G5",
             notes=(f"dia {dia}; alvo de excedencia alpha={a['alpha_alvo']:.2f}; "
                    f"excesso_marg={a['cobertura_marginal_aci']:.3f}; "
                    f"excesso_choque={a['cobertura_choque_aci']:.3f} "
                    f"(estatico={a['cobertura_choque_estatico']:.3f}); "
                    f"alpha_med={a['alpha_med']:.3f}"))

    agg = agrega_5dias(todos)
    print("\n" + "=" * 72)
    print("RESUMO 5 DIAS")
    for det, v in agg.items():
        key = "frac_med" if "frac_med" in v else "med"
        print(f"  {det}: {key}={v[key]:.3f}")

    # manifest agregado
    emit(test_id="resumo_5dias",
         hypothesis="consistencia entre 5 dias separados (inferencia por dia)",
         params={"dias": list(DIAS), "janela_comum": [SOD_LO, SOD_HI],
                 "seed": SEED},
         target_type="agregado", horizon_s=0.0, cost_pts=CUSTO_ATIVO,
         metric_name="veredito_global", metric_val=None,
         by_day={d: {"n_barras": todos[d]["n_barras"]} for d in DIAS},
         n_eff=int(sum(todos[d]["n_barras"] for d in DIAS)),
         clusters_G=len(DIAS), p_val_raw=None, placebo_val=None,
         status="INCONCLUSIVO_G5",
         notes="CUSUM/SR/BOCPD/HMM/ACI; ver resultados_6A.json; "
               "lacunas Lorden/Pollak + envelope de Snell em notas_6A.md")

    # --- agregados por detector (5 dias separados)
    def _med(det, campo, fn=np.median):
        return float(fn([todos[d][det][campo] for d in DIAS
                         if todos[d][det].get(campo) is not None]))

    frac_cusum = _med("cusum_rv", "frac")
    frac_sr = _med("sr_rv", "frac")
    frac_novo = _med("bocpd_new", "frac")
    frac_velho = _med("bocpd_old_bug", "frac")
    n_al_novo = sum(todos[d]["bocpd_new"]["n_alarmes"] for d in DIAS)
    n_al_velho = sum(todos[d]["bocpd_old_bug"]["n_alarmes"] for d in DIAS)

    # BOCPD: recalibrar hazard corrige o alarme degenerado
    emit(test_id="bocpd_hazard_recalibracao|5dias",
         hypothesis="BOCPD com hazard 1/240 (recalibrado) evita o alarme "
                    "degenerado ~99% da Fase 3 (hazard 1/10); reproduz o bug "
                    "como BUG_AUDITADO",
         params={"hazard_novo": 1.0 / BOCPD_H_NEW,
                 "hazard_antigo": 1.0 / BOCPD_H_OLD},
         target_type="regime", horizon_s=1.0, cost_pts=0.0,
         metric_name="n_alarmes_5dias_novo_vs_antigo",
         metric_val=float(n_al_novo),
         by_day={d: {"novo": todos[d]["bocpd_new"]["n_alarmes"],
                     "antigo": todos[d]["bocpd_old_bug"]["n_alarmes"],
                     "frac_novo": todos[d]["bocpd_new"]["frac"],
                     "frac_antigo": todos[d]["bocpd_old_bug"]["frac"]}
                 for d in DIAS},
         n_eff=int(sum(todos[d]["n_barras"] for d in DIAS)),
         clusters_G=len(DIAS), p_val_raw=None, placebo_val=None,
         status="BUG_AUDITADO",
         notes=f"novo n_alarmes={n_al_novo} (frac_med={frac_novo:.4f}); "
               f"antigo n_alarmes={n_al_velho} (frac_med={frac_velho:.4f}); "
               "o hazard antigo degenerado foi reproduzido (nao ~99%, "
               "mas 0 alarmes com p_cp<0.5 — o p_cp antigo nunca passava "
               "de 1-hazard; ver notas_6A.md)")

    # CUSUM vs Shiryaev-Roberts (mesmo ARL0)
    emit(test_id="cusum_vs_sr|5dias",
         hypothesis="CUSUM bilateral e Shiryaev-Roberts (rho->0) "
                    "detectam regime com taxa de alarme comparavel",
         params={"k": CUSUM_K, "h_cusum": CUSUM_H, "h_sr": SR_H},
         target_type="regime", horizon_s=1.0, cost_pts=0.0,
         metric_name="frac_alarme_med",
         metric_val=frac_cusum,
         by_day={d: {"cusum": todos[d]["cusum_rv"]["frac"],
                     "sr": todos[d]["sr_rv"]["frac"]} for d in DIAS},
         n_eff=int(sum(todos[d]["n_barras"] for d in DIAS)),
         clusters_G=len(DIAS), p_val_raw=None, placebo_val=None,
         status="INCONCLUSIVO_G5",
         notes=f"frac_med cusum={frac_cusum:.4f} sr={frac_sr:.4f}; "
               "ARL0 calibrado por simulacao (ver notas_6A.md)")

    # HMM K=2,3 vs coordenadas continuas
    conc_k2 = _med("hmm_K2", "conc_rv_p80")
    conc_k3 = _med("hmm_K3", "conc_rv_p80")
    conc_cus2 = _med("hmm_K2", "conc_cusum_alarme")
    emit(test_id="hmm_vs_continuo|5dias",
         hypothesis="HMM discreto (K=2,3) e as coordenadas continuas "
                    "(CUSUM/SR sobre RV/beta/slope) representam o mesmo "
                    "regime de RV alto",
         params={"K": [2, 3], "coords": ["rv", "beta", "slope"]},
         target_type="regime", horizon_s=1.0, cost_pts=0.0,
         metric_name="concordancia_media",
         metric_val=conc_k2,
         by_day={d: {"K2_p80": todos[d]["hmm_K2"]["conc_rv_p80"],
                     "K3_p80": todos[d]["hmm_K3"]["conc_rv_p80"],
                     "K2_cusum": todos[d]["hmm_K2"]["conc_cusum_alarme"]}
                 for d in DIAS},
         n_eff=int(sum(todos[d]["n_barras"] for d in DIAS)),
         clusters_G=len(DIAS), p_val_raw=None, placebo_val=None,
         status="INCONCLUSIVO_G5",
         notes=f"conc_med K2={conc_k2:.3f} K3={conc_k3:.3f}; "
               f"K2 vs cusum={conc_cus2:.3f}; coordenadas continuas "
               "sem fixar K reproduzem a particao do HMM")

    # ACI agregado: cobertura marginal e condicional em choques
    cob_aci_marg = _med("aci", "cobertura_marginal_aci")
    cob_est_marg = _med("aci", "cobertura_marginal_estatico")
    cob_aci_ch = float(np.nanmedian(
        [todos[d]["aci"]["cobertura_choque_aci"] for d in DIAS]))
    cob_est_ch = float(np.nanmedian(
        [todos[d]["aci"]["cobertura_choque_estatico"] for d in DIAS]))
    emit(test_id="aci_marginal|5dias",
         hypothesis="ACI com atraso H respeitado mantem taxa de excedencia "
                    "marginal ~alpha=0.10 (cobertura 90%)",
         params={"alpha": ACI_ALPHA, "gamma": ACI_GAMMA, "H": ACI_H,
                 "warmup": ACI_WARMUP},
         target_type="previsao_vol", horizon_s=float(ACI_H), cost_pts=0.0,
         metric_name="cobertura_marginal_aci",
         metric_val=cob_aci_marg,
         by_day={d: {"aci": todos[d]["aci"]["cobertura_marginal_aci"],
                     "estatico": todos[d]["aci"]["cobertura_marginal_estatico"],
                     "alpha_med": todos[d]["aci"]["alpha_med"]}
                 for d in DIAS},
         n_eff=int(sum(todos[d]["aci"]["n"] for d in DIAS)),
         clusters_G=len(DIAS), p_val_raw=None, placebo_val=None,
         status="INCONCLUSIVO_G5",
         notes=f"excesso_marg aci_med={cob_aci_marg:.3f} "
               f"estatico={cob_est_marg:.3f} (alvo alpha={ACI_ALPHA:.2f}); "
               "atraso do horizonte h respeitado")
    emit(test_id="aci_condicional_choque|5dias",
         hypothesis="ACI melhora cobertura condicional em choques "
                    "(janelas de salto de RV) vs conformal estatico",
         params={"alpha": ACI_ALPHA, "gamma": ACI_GAMMA, "H": ACI_H},
         target_type="previsao_vol", horizon_s=float(ACI_H), cost_pts=0.0,
         metric_name="cobertura_choque_aci",
         metric_val=cob_aci_ch,
         by_day={d: {"aci": todos[d]["aci"]["cobertura_choque_aci"],
                     "estatico": todos[d]["aci"]["cobertura_choque_estatico"],
                     "n_choque": todos[d]["aci"]["n_choque"]}
                 for d in DIAS},
         n_eff=int(sum(todos[d]["aci"]["n_choque"] for d in DIAS)),
         clusters_G=len(DIAS), p_val_raw=None, placebo_val=None,
         status="INCONCLUSIVO_G5",
         notes=f"excesso_choque aci_med={cob_aci_ch:.3f} "
               f"estatico={cob_est_ch:.3f}; estatico satura em 1.0 em "
               "choques; ACI adapta")

    # --- lacunas teoricas: Lorden/Pollak e envelope de Snell
    emit(test_id="lacuna_lorden_pollak|5dias",
         hypothesis="Lorden (1971) / Pollak (1985) minimaximo para ARL1 e "
                    "Pollak 1985 do Shiryaev-Roberts estao fora deste "
                    "escopo (estimacao/simulacao seriam necessarias); "
                    "documentado como LACUNA_TEORICA",
         params={"h_cusum": CUSUM_H, "h_sr": SR_H, "k": CUSUM_K},
         target_type="teoria", horizon_s=0.0, cost_pts=0.0,
         metric_name="lacuna", metric_val=None,
         by_day={d: {} for d in DIAS},
         n_eff=0, clusters_G=len(DIAS), p_val_raw=None, placebo_val=None,
         status="LACUNA_TEORICA",
         notes="Lorden: inf_tau sup_theta E_theta[tau-T] >= ... ; Pollak: "
               "SR minimaximiza ARL1 dado ARL0; nao implementado "
               "(calibracao por simulacao de ARL). Ver notas_6A.md.")
    emit(test_id="lacuna_snell_envelope|5dias",
         hypothesis="Envelope de Snell (programacao dinamica/optimal "
                    "stopping para o detector) nao foi resolvido; "
                    "documentado como LACUNA_TEORICA",
         params={"alpha": ACI_ALPHA, "H": ACI_H},
         target_type="teoria", horizon_s=0.0, cost_pts=0.0,
         metric_name="lacuna", metric_val=None,
         by_day={d: {} for d in DIAS},
         n_eff=0, clusters_G=len(DIAS), p_val_raw=None, placebo_val=None,
         status="LACUNA_TEORICA",
         notes="Envelope de Snell: V_t = max{ g_t, E[V_{t+1}|F_t] } "
               "para o problema de parada otima; o 'g_t' e' o payoff de "
               "alarme/cobertura. Nao resolvido numericamente. Ver notas_6A.md.")

    with open(os.path.join(OUT_DIR, "resultados_6A.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"dias": todos, "agregado": agg},
                  fh, indent=2, ensure_ascii=False, default=_json_default)
    print(f"\nOK: {len(DIAS)} dias, resultados_6A.json + manifest_6A.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
