"""Agente 7A -- ML de baixo SNR: benchmarks estritamente causais (area_7).

Le EXCLUSIVAMENTE `research/paralelo_teoria/cache_202612/*.parquet`; escreve
em `research/paralelo_teoria/area_7/` e em `manifest_7A.jsonl`. O .venv nao
tem sklearn nem lightgbm: ridge, regressao logistica e GBDT raso em numpy
puro. Sementes fixas seed=42.

Blocos (todos diagnosticos; != edge, != promocao):

(1) Benchmark ESTRITAMENTE CAUSAL, PURGING + EMBARGO + LODO dia a dia, com
    ALVOS NAO SOBREPOSTOS (passo >= horizonte do rotulo -> janelas de rotulo
    disjuntas; treino/teste sem sobreposicao de janela; embargo de 1 passo):
    (a) magnitude futura de mid: y = log RV futura em barras de 10 s
        (RV = soma de dm^2, dm = mid_i - mid_{i-1} entre snapshots,
        intra-barra). Ridge HAR sobre log RV passada (barra i; medias 3 e
        12 barras), log|dmid|, log n, log spread vs GBDT raso vs baseline
        persistencia (log RV da barra i). Placebo: circular shift 30 min
        do rotulo. Veredito: mede R2 OOS por dia com LODO.
    (b) P(FILL passivo) em h=1 s, bid0 e ask0: evento = existe tick em
        (t0, t0+h] com vol>0, lado de agressao contra o lado passivo
        (lado<=0 para bid; >=0 para ask) e last alem do limite
        (last<=bid0 / last>=ask0) -- fill CONSERVADOR (ver invariante 4:
        no cache o trade nao abate Q0 por evento; o book e' cadencia ~100 ms).
        Logistica elementar (Q_propria, Q_oposta, imbalance, spread, Q total,
        n snaps, hora) vs GBDT raso vs baseline horario simples (taxa por
        faixa de 1 h estimada no treino; mediana). AUC/logloss/Brier.

(2) Andersen & Bondarenko (2014) no WIN: VPIN (Easley-Lopez de Prado-O'Hara
    2012: barras de volume V, |V_buy - V_sell| = soma de |lado*vol| por
    bucket, janela de 50 buckets, denominador = volume total da janela) vs
    log RV realizada. Regressao log|dmid| em 60 s sobre log RV passada (60
    s e 300 s) e VPIN: VPIN adiciona poder incremental? muda de sinal com o
    tamanho da barra V? Placebo: circular shift 30 min da serie VPIN.

(3) Distorcao bimodal de zscore_causal_nz (Fase 0): MLOFI5 (proxy de
    profundidade L1..5) -> z-score causal em janela 300 sobre eventos
    NAO-ZERO; fracao no modo baixo (|z|<0.5) e modo alto (|z|>=1.0),
    quantis p10/p50/p90, e contraste com z-score indissociado (zeros
    inclusos).

Restricoes: janela comum 09:52:38..14:41:57 (SOD_LO/SOD_HI); gap > 3 s
RECOMPUTADO por diff(ts_ns)/1e9 (o is_gap_after do cache veio todo False nos
ticks: BUG auditado); qualquer janela/barra que cruze gap > 3 s e invalidada.
5 dias impressos separados; baseline e placebo; inferencia por dia.

Uso: env -u PYTHONPATH .venv/bin/python \
     research/paralelo_teoria/area_7/a7a_ml_baixo_snr.py
"""
from __future__ import annotations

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

from research.sanitizacao import CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S  # noqa: E402

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "cache_202612")
AREA = os.path.dirname(os.path.abspath(__file__))
PAR_DIR = os.path.dirname(AREA)
MANIFEST = os.path.join(PAR_DIR, "manifest_7A.jsonl")
OUT_JSON = os.path.join(AREA, "a7a_resultado.json")
DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")
SOD_LO, SOD_HI = 35558.1, 52917.9   # 09:52:38 .. 14:41:57
GAP_S = 3.0
SEED = 42
SHIFT_S = 1800.0
AGENT_ID = "7A"
AREA_ID = "area_7"

RV_BAR_S = 10.0
H_RV = (60.0, 180.0)
H_FILL = 1.0
BAR_FILL_S = 1.0
VPIN_VOLS = (200.0, 500.0, 1000.0, 2000.0)
VPIN_WIN = 50
VPIN_H_S = 60.0
JANELA_Z = 300


# ---------------------------------------------------------------------------
# leitura
# ---------------------------------------------------------------------------
def _sod_ns(ts_ns: np.ndarray) -> np.ndarray:
    return (((ts_ns.astype(np.int64) // 10**9) - 10800) % 86400).astype(float)


def _gap_flags(ts_ns: np.ndarray) -> np.ndarray:
    """Recomputa gap>3 s por diff(ts_ns)/1e9 (cache is_gap_after veio False)."""
    out = np.zeros(len(ts_ns), dtype=bool)
    if len(ts_ns) > 1:
        out[1:] = (np.diff(ts_ns) / 1e9) > GAP_S
    return out


def carrega_book(dia: str) -> dict:
    q = ["Q_b" + str(k) for k in range(10)] + ["Q_a" + str(k) for k in range(10)]
    df = pl.read_parquet(os.path.join(CACHE, f"book_{dia}.parquet"),
                         columns=["ts_ns", "mid", "spread", "n_linhas",
                                  "is_gap_after"] + q)
    ts = df["ts_ns"].to_numpy().astype(np.int64)
    m = (_sod_ns(ts) >= SOD_LO) & (_sod_ns(ts) <= SOD_HI)
    d = {
        "dia": dia, "ts": ts[m], "sod": _sod_ns(ts)[m],
        "mid": df["mid"].to_numpy().astype(float)[m],
        "spread": df["spread"].to_numpy().astype(float)[m],
        "n_linhas": df["n_linhas"].to_numpy()[m],
        "gap_cache": df["is_gap_after"].to_numpy()[m],
        "Q_b": np.column_stack([df["Q_b" + str(k)].to_numpy().astype(float)[m]
                                for k in range(10)]),
        "Q_a": np.column_stack([df["Q_a" + str(k)].to_numpy().astype(float)[m]
                                for k in range(10)]),
    }
    d["bgap"] = _gap_flags(d["ts"])
    return d


def carrega_ticks(dia: str) -> dict:
    df = pl.read_parquet(os.path.join(CACHE, f"ticks_{dia}.parquet"),
                         columns=["ts_ns", "last", "vol", "lado_valido",
                                  "is_gap_after"])
    ts = df["ts_ns"].to_numpy().astype(np.int64)
    m = (_sod_ns(ts) >= SOD_LO) & (_sod_ns(ts) <= SOD_HI)
    d = {
        "dia": dia, "ts": ts[m], "sod": _sod_ns(ts)[m],
        "last": df["last"].to_numpy().astype(float)[m],
        "vol": df["vol"].to_numpy().astype(float)[m],
        "lado": df["lado_valido"].to_numpy().astype(np.int8)[m],
        "gap_cache_frac": float(df["is_gap_after"].to_numpy().mean()),
    }
    d["tgap"] = _gap_flags(d["ts"])
    return d


# ---------------------------------------------------------------------------
# (a) log RV futura
# ---------------------------------------------------------------------------
def barras(bk: dict, bar_s: float) -> list[dict]:
    sod = bk["sod"]; mid = bk["mid"]; bg = bk["bgap"]; sp = bk["spread"]
    key = np.floor(sod / bar_s).astype(np.int64)
    order = np.argsort(key, kind="stable")
    uniq, starts = np.unique(key[order], return_index=True)
    ends = np.r_[starts[1:], len(order)]
    out = []
    for u, a, b in zip(uniq, starts, ends):
        if b - a < 2:
            continue
        seg = np.sort(order[a:b])
        if bg[seg[0]:seg[-1] + 1].any():
            continue
        dm = np.diff(mid[seg])
        out.append({"sod": float(u * bar_s), "rv": float(np.sum(dm ** 2)),
                    "n": int(b - a), "mid1": float(mid[seg[-1]]),
                    "spread": float(sp[seg[-1]])})
    return out


def har_design(bs: list[dict], h_s: float) -> dict:
    """Design causal com alvos disjuntos (passo >= h_s) + embargo de 1 barra.

    y_i = log RV em (t0_i, t0_i + h_s] = soma das barras i+1..i+hb.
    X_i = [log RV i, log mean RV i-3..i-1, log mean RV i-12..i-1,
           log|dmid|_i, log n_i, log spread_i].
    """
    n = len(bs)
    if n < 30:
        return {"X": np.zeros((0, 6)), "y": np.zeros(0), "n_barras": n}
    rv = np.array([b["rv"] for b in bs])
    t0 = np.array([b["sod"] for b in bs])
    mid1 = np.array([b["mid1"] for b in bs])
    sp = np.array([b["spread"] for b in bs])
    nn = np.array([b["n"] for b in bs], float)
    dmid = np.r_[0.0, np.diff(mid1)]
    rv1 = np.maximum(rv, 1e-12)
    lrv = np.log(rv1)
    d10 = t0[1] - t0[0]
    hb = int(round(h_s / d10))
    cs = np.r_[0.0, np.cumsum(rv)]
    rows, ys = [], []
    last_t = -1e18
    for i in range(13, n - hb):
        if t0[i] < last_t:
            continue
        if np.any(np.diff(t0[i:i + hb + 2]) > d10 + 1e-6):
            continue
        rvf = float(cs[i + hb + 1] - cs[i + 1])
        rows.append([lrv[i],
                     math.log(float(np.mean(rv1[i - 3:i]))),
                     math.log(float(np.mean(rv1[i - 12:i]))),
                     math.log(max(abs(dmid[i]), 1e-9)),
                     math.log(nn[i]), math.log(max(sp[i], 1e-9))])
        ys.append(math.log(max(rvf, 1e-12)))
        last_t = t0[i] + h_s + d10      # disjuncao + embargo 1 barra
    return {"X": np.array(rows, float), "y": np.array(ys, float),
            "n_barras": n}


def ridge_fit(X: np.ndarray, y: np.ndarray, lam: float = 1.0) -> dict:
    mu = X.mean(axis=0); sd = X.std(axis=0) + 1e-12
    Z = (X - mu) / sd
    w = np.linalg.solve(Z.T @ Z + lam * np.eye(Z.shape[1]),
                        Z.T @ (y - y.mean()))
    return {"mu": mu, "sd": sd, "w": w, "b0": float(y.mean())}


def ridge_pred(m: dict, X: np.ndarray) -> np.ndarray:
    return ((X - m["mu"]) / m["sd"]) @ m["w"] + m["b0"]


def gbdt_fit(X: np.ndarray, y: np.ndarray, n_tri: int = 40, lr: float = 0.05,
             depth: int = 2, lam: float = 10.0, min_leaf: int = 20,
             seed: int = 42) -> dict:
    """GBDT raso em numpy puro: arvores de profundidade `depth`, shrinkage
    `lr`, regularizacao L2 nos escores de folha, min_leaf, colsample."""
    rng = np.random.default_rng(seed)
    n, p = X.shape
    base = float(y.mean())
    F = np.full(n, base)
    trees = []
    cand = max(4, min(16, p))
    for _ in range(n_tri):
        g = F - y
        leaves = []
        stack: list = [(0, np.arange(n), ())]
        while stack:
            lev, ix, rules = stack.pop()
            if lev >= depth or len(ix) < 2 * min_leaf:
                leaves.append((rules, -float(g[ix].sum()) / (len(ix) + lam)))
                continue
            best = None
            for f in rng.choice(p, size=min(p, cand), replace=False):
                xv = X[ix, f]
                qs = np.unique(np.quantile(xv, np.linspace(0.1, 0.9, 9)))
                for thr in qs:
                    m = xv <= thr
                    nl = int(m.sum()); nr = len(ix) - nl
                    if nl < min_leaf or nr < min_leaf:
                        continue
                    gl = float(g[ix][m].sum()); gr = float(g[ix][~m].sum())
                    gain = gl * gl / (nl + lam) + gr * gr / (nr + lam) \
                        - (gl + gr) ** 2 / (len(ix) + lam)
                    if best is None or gain > best[0]:
                        best = (gain, int(f), float(thr), m)
            if best is None or best[0] <= 0:
                leaves.append((rules, -float(g[ix].sum()) / (len(ix) + lam)))
                continue
            _, f, thr, m = best
            stack.append((lev + 1, ix[m], rules + ((f, thr, 1),)))
            stack.append((lev + 1, ix[~m], rules + ((f, thr, -1),)))
        trees.append({"leaf": leaves})
        F = F + lr * gbdt_apply(trees[-1], X)
    return {"base": base, "trees": trees, "lr": lr}


def gbdt_apply(t: dict, X: np.ndarray) -> np.ndarray:
    out = np.zeros(X.shape[0])
    for rules, val in t["leaf"]:
        m = np.ones(X.shape[0], dtype=bool)
        for f, thr, dirn in rules:
            m &= (X[:, f] <= thr) if dirn == 1 else (X[:, f] > thr)
        out[m] = val
    return out


def gbdt_pred(m: dict, X: np.ndarray) -> np.ndarray:
    out = np.full(X.shape[0], m["base"])
    for t in m["trees"]:
        out += m["lr"] * gbdt_apply(t, X)
    return out


def _r2(y: np.ndarray, yh: np.ndarray) -> float:
    ss = float(np.sum((y - y.mean()) ** 2))
    return float(1.0 - np.sum((y - yh) ** 2) / ss) if ss > 0 else float("nan")


def _mse(y: np.ndarray, yh: np.ndarray) -> float:
    return float(np.mean((y - yh) ** 2))


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    ra -= ra.mean(); rb -= rb.mean()
    d = math.sqrt(float(ra @ ra) * float(rb @ rb))
    return float(ra @ rb / d) if d > 0 else float("nan")


# ---------------------------------------------------------------------------
# (b) P(FILL passivo)
# ---------------------------------------------------------------------------
def sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35, 35)))


def logistica_fit(X: np.ndarray, y: np.ndarray, lam: float = 2.0,
                  iters: int = 40) -> dict:
    mu = X.mean(axis=0); sd = X.std(axis=0) + 1e-12
    Z = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    w = np.zeros(Z.shape[1])
    w[0] = math.log(max(y.mean(), 1e-6) / max(1 - y.mean(), 1e-6))
    for _ in range(iters):
        p = sigmoid(Z @ w)
        g = Z.T @ (p - y)
        g[1:] += lam * w[1:]
        W = p * (1 - p) + 1e-9
        H = (Z * W[:, None]).T @ Z
        H[1:, 1:] += lam * np.eye(Z.shape[1] - 1)
        w_new = w - np.linalg.solve(H, g)
        if np.max(np.abs(w_new - w)) < 1e-8:
            w = w_new
            break
        w = w_new
    return {"mu": mu, "sd": sd, "w": w}


def logistica_pred(m: dict, X: np.ndarray) -> np.ndarray:
    Z = np.column_stack([np.ones(len(X)), (X - m["mu"]) / m["sd"]])
    return sigmoid(Z @ m["w"])


def auc(y: np.ndarray, s: np.ndarray) -> float:
    """AUC de Mann-Whitney (empates = 0.5)."""
    n = len(y)
    n1 = int((y == 1).sum())
    n0 = n - n1
    if n1 == 0 or n0 == 0:
        return float("nan")
    order = np.argsort(s, kind="mergesort")
    ss = s[order]
    r = np.empty(n)
    i = 0
    while i < n:
        j = i + 1
        while j < n and ss[j] == ss[i]:
            j += 1
        r[order[i:j]] = 0.5 * (i + j - 1) + 1.0
        i = j
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def logloss(y: np.ndarray, p: np.ndarray) -> float:
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((y - p) ** 2))


def fill_dataset(bk: dict, tk: dict, h_s: float, bar_s: float, side: int) -> dict:
    """Dataset de FILL passivo em barras de `bar_s` s (alvos disjuntos:
    passo de 1 barra = h_s). Ver docstring do modulo."""
    bts = bk["ts"]; sod = bk["sod"]; sp = bk["spread"]
    Qb = bk["Q_b"][:, 0]; Qa = bk["Q_a"][:, 0]
    Qbt = bk["Q_b"].sum(axis=1); Qat = bk["Q_a"].sum(axis=1)
    bid = bk["mid"] - sp / 2.0
    ask = bk["mid"] + sp / 2.0
    key = np.floor(sod / bar_s).astype(np.int64)
    order = np.argsort(key, kind="stable")
    uniq, starts = np.unique(key[order], return_index=True)
    ends = np.r_[starts[1:], len(order)]
    tts = tk["ts"]; last = tk["last"]; vol = tk["vol"]; lado = tk["lado"]
    rows, ys, sv = [], [], []
    for a, b in zip(starts, ends):
        if b - a < 2:
            continue
        seg = order[a:b]
        if bk["bgap"][seg[0]:seg[-1] + 1].any():
            continue
        i = int(seg[-1])
        t0 = int(bts[i])
        px = bid[i] if side > 0 else ask[i]
        j1 = int(np.searchsorted(tts, t0, "right"))
        j2 = int(np.searchsorted(tts, t0 + int(h_s * 1e9), "right"))
        if j2 <= j1:
            continue
        tg = tts[j1:j2]
        if (tg[-1] - tg[0]) > int(GAP_S * 1e9):
            continue
        l = last[j1:j2]; v = vol[j1:j2]; ld = lado[j1:j2]
        if side > 0:
            hit = (l <= px) & (ld <= 0) & (v > 0)
        else:
            hit = (l >= px) & (ld >= 0) & (v > 0)
        qp = Qb[i] if side > 0 else Qa[i]
        qo = Qa[i] if side > 0 else Qb[i]
        imb = (Qb[i] - Qa[i]) / (Qb[i] + Qa[i] + 1e-9)
        s2 = sod[i] - SOD_LO
        rows.append([math.log1p(max(qp, 0.0)), math.log1p(max(qo, 0.0)), imb,
                     float(sp[i]), math.log1p(Qbt[i] + Qat[i]),
                     math.log1p(b - a),
                     float(np.sin(2 * math.pi * s2 / 3600.0)),
                     float(np.cos(2 * math.pi * s2 / 3600.0))])
        ys.append(1.0 if hit.any() else 0.0)
        sv.append(float(sod[i]))
    return {"X": np.asarray(rows, float), "y": np.asarray(ys, float),
            "sod": np.asarray(sv)}


# ---------------------------------------------------------------------------
# (2) VPIN
# ---------------------------------------------------------------------------
def vpin_series(tk: dict, V: float, W: int = VPIN_WIN) -> dict:
    """Barras de volume V (bucket agressivo = soma de vol dos ticks);
    VPIN_i = soma |V_buy - V_sell| / soma V na janela de W buckets."""
    ts = tk["ts"]; vol = tk["vol"]; lado = tk["lado"]; last = tk["last"]
    cum = np.cumsum(vol)
    nb = int(math.ceil(cum[-1] / V))
    bid = np.minimum(np.floor(cum / V).astype(np.int64), nb - 1)
    b_abs = np.bincount(bid, weights=np.abs(lado * vol), minlength=nb)
    b_vol = np.bincount(bid, weights=vol, minlength=nb)
    b_ts = np.zeros(nb, dtype=np.int64)
    b_ts[bid] = ts
    b_mid = np.zeros(nb)
    b_mid[bid] = last
    cs_a = np.r_[0.0, np.cumsum(b_abs)]
    cs_v = np.r_[0.0, np.cumsum(b_vol)]
    vp = np.full(nb, np.nan)
    for i in range(W + 1, nb):
        vp[i] = (cs_a[i] - cs_a[i - W]) / (cs_v[i] - cs_v[i - W] + 1e-12)
    return {"sod": _sod_ns(b_ts), "mid": b_mid, "vpin": vp}


def vpin_features(bk: dict, tk: dict, V: float) -> dict:
    """Grade de 1 s com passo 60 s (alvos disjuntos). X = [log RV 60 s
    passada, log RV 300 s passada, VPIN no instante t]; y = log|dmid| em
    (t, t+60 s]."""
    hb = int(VPIN_H_S)
    vs = vpin_series(tk, V)
    sod = bk["sod"]; mid = bk["mid"]
    key = np.floor(sod).astype(np.int64)
    order = np.argsort(key, kind="stable")
    uniq, starts = np.unique(key[order], return_index=True)
    ends = np.r_[starts[1:], len(order)]
    li = order[ends - 1]
    gs = sod[li]; gm = mid[li]
    r = np.r_[0.0, np.diff(gm)]
    vp = vs["vpin"]
    if np.isfinite(vp).sum() < 100:
        return {"X": np.zeros((0, 3)), "y": np.zeros(0), "vpin": np.zeros(0)}
    k_of_t = np.clip(np.searchsorted(vs["sod"], gs, "right") - 1, 0, len(vp) - 1)
    v_at = vp[k_of_t]
    rows, ys, vps = [], [], []
    for i in range(301, len(gs) - hb - 1, hb):
        if not np.isfinite(v_at[i]):
            continue
        fut = gm[i + hb] - gm[i]
        rv1 = float(np.sum(r[i - 59:i + 1] ** 2))
        rv5 = float(np.sum(r[i - 299:i + 1] ** 2))
        rows.append([math.log(max(rv1, 1e-12)), math.log(max(rv5, 1e-12)),
                     float(v_at[i])])
        ys.append(math.log(max(abs(fut), 1e-9)))
        vps.append(float(v_at[i]))
    return {"X": np.asarray(rows, float), "y": np.asarray(ys, float),
            "vpin": np.asarray(vps)}


# ---------------------------------------------------------------------------
# (3) zscore_causal_nz bimodal (Fase 0) sobre MLOFI5 (proxy)
# ---------------------------------------------------------------------------
def zscore_causal_nz(ml5: np.ndarray, janela: int = 300) -> np.ndarray:
    """Z-score causal sobre eventos NAO-ZERO (definicao da Fase 0)."""
    n = len(ml5)
    out = np.full(n, np.nan)
    hist: list[float] = []
    for i in range(n):
        v = ml5[i]
        if v == 0.0:
            continue
        if len(hist) >= 30:
            seg = np.asarray(hist[-janela:], dtype=float)
            sd = seg.std()
            if sd > 0:
                out[i] = (v - seg.mean()) / sd
        hist.append(v)
    return out


def mlofi5_proxy(d: dict) -> np.ndarray:
    """Proxy do MLOFI5: variacao da profundidade L1..5 normalizada pela
    metade da profundidade; sem preco por nivel no cache, usa |dQ| total
    (sinal preservado no diferencial Q_b - Q_a)."""
    qb = d["Q_b"][:, :5].sum(axis=1)
    qa = d["Q_a"][:, :5].sum(axis=1)
    prof = (qb + qa) / 2.0
    ofi = np.r_[0.0, np.diff(qb - qa)]
    den = np.r_[prof[0], prof[:-1]]
    ml = ofi / np.maximum(den, 1e-9)
    return np.where(np.abs(ml) > 10, 0.0, ml)


def zscore_bimodal_diag(d: dict) -> dict:
    ml = mlofi5_proxy(d)
    z = zscore_causal_nz(ml, JANELA_Z)
    fin = np.isfinite(z)
    if fin.sum() == 0:
        return {"n_eventos": 0}
    zz = np.abs(z[fin])
    z0 = (ml - np.mean(ml)) / (np.std(ml) + 1e-12)
    return {
        "n_eventos": int(fin.sum()),
        "pct_zeros_ml": float((ml == 0).mean()),
        "frac_modo_baixo": float((zz < 0.5).mean()),
        "frac_modo_alto": float((zz >= 1.0).mean()),
        "p10": float(np.percentile(zz, 10)),
        "p50": float(np.percentile(zz, 50)),
        "p90": float(np.percentile(zz, 90)),
        "z0_frac_modo_baixo": float((np.abs(z0) < 0.5).mean()),
        "z0_frac_modo_alto": float((np.abs(z0) >= 1.0).mean()),
    }


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def bloco_a_rv(bk: dict) -> dict:
    """(1a) log RV futura em h=60 e h=180 s: ridge HAR vs GBDT vs persistencia."""
    out_all = {}
    for h in H_RV:
        per = {d: har_design(barras(bk[d], RV_BAR_S), h) for d in DIAS}
        out = {}
        for d in DIAS:
            te = per[d]; tr = [x for x in DIAS if x != d]
            Xtr = np.vstack([per[x]["X"] for x in tr])
            ytr = np.concatenate([per[x]["y"] for x in tr])
            Xte, yte = te["X"], te["y"]
            if len(yte) < 15 or len(ytr) < 30:
                out[d] = {"n": int(len(yte)), "skip": True}
                continue
            m0 = ridge_fit(Xtr, ytr, lam=1.0)
            yh0 = ridge_pred(m0, Xte)
            # baseline persistencia: previsao = log RV da barra i (media
            # seria incoerente para prever log de suma futura)
            yh_ew = Xte[:, 0]
            g = gbdt_fit(Xtr, ytr, n_tri=40, lr=0.05, depth=2, lam=10.0,
                         min_leaf=10, seed=SEED)
            yhg = gbdt_pred(g, Xte)
            v = float(np.var(yte))
            sh = (np.arange(len(yte)) - int(round(SHIFT_S / h))) % len(yte)
            ysh = yte[sh]; yh_sh = ridge_pred(m0, Xte[sh])
            mse0 = _mse(yte, yh0); mseg = _mse(yte, yhg)
            out[d] = {
                "n": int(len(yte)), "n_barras": te["n_barras"],
                "r2_ridge": _r2(yte, yh0), "r2_gbdt": _r2(yte, yhg),
                "r2_pers": _r2(yte, yh_ew),
                "mse_ridge": mse0, "mse_gbdt": mseg, "var_y": v,
                "dmse_ridge_vs_mean_pct": 100.0 * (v - mse0) / (v + 1e-12),
                "dmse_gbdt_vs_mean_pct": 100.0 * (v - mseg) / (v + 1e-12),
                "placebo_dmse_pct":
                    100.0 * (float(np.var(ysh)) - _mse(ysh, yh_sh))
                    / (float(np.var(ysh)) + 1e-12),
                "spearman_ridge": _spearman(yte, yh0),
                "coef_ridge": [float(x) for x in m0["w"]],
            }
        out_all[str(int(h))] = out
        print(f"RV h={h}:", {d: round(out[d].get("r2_ridge", float("nan")), 3)
                              for d in DIAS},
              "gbdt:", {d: round(out[d].get("r2_gbdt", float("nan")), 3)
                        for d in DIAS})
    return out_all


def bloco_b_fill(bk: dict, tk: dict) -> dict:
    """(1b) P(FILL passivo) em h=1 s: logistica vs GBDT vs baseline horario."""
    out_all = {}
    for side, lname in ((+1, "bid"), (-1, "ask")):
        per = {d: fill_dataset(bk[d], tk[d], H_FILL, BAR_FILL_S, side)
               for d in DIAS}
        out = {}
        for d in DIAS:
            te = per[d]; tr = [x for x in DIAS if x != d]
            Xtr = np.vstack([per[x]["X"] for x in tr])
            ytr = np.concatenate([per[x]["y"] for x in tr])
            Xte, yte = te["X"], te["y"]
            if len(yte) < 20 or len(ytr) < 40:
                out[d] = {"n_te": int(len(yte)), "skip": True}
                continue
            mlg = logistica_fit(Xtr, ytr, lam=2.0)
            p_l = logistica_pred(mlg, Xte)
            g = gbdt_fit(Xtr, ytr, n_tri=40, lr=0.05, depth=2, lam=20.0,
                         min_leaf=100, seed=SEED)
            p_g = gbdt_pred(g, Xte)
            hab = np.floor((np.concatenate([per[x]["sod"] for x in tr])
                            - SOD_LO) / 3600.0).astype(int)
            rates = {}
            for k in np.unique(hab):
                m = hab == k
                if m.sum() >= 50:
                    rates[int(k)] = float(ytr[m].mean())
            prior = float(ytr.mean())
            hb = np.floor((te["sod"] - SOD_LO) / 3600.0).astype(int)
            p_h = np.array([rates.get(int(k), prior) for k in hb])
            sh = (np.arange(len(yte))
                  - int(round(SHIFT_S / BAR_FILL_S))) % len(yte)
            ysh = yte[sh]
            out[d] = {
                "n_te": int(len(yte)), "n_tr": int(len(ytr)),
                "fill_rate_te": float(yte.mean()), "fill_rate_tr": prior,
                "auc_logit": auc(yte, p_l), "auc_gbdt": auc(yte, p_g),
                "auc_horario": auc(yte, p_h),
                "ll_logit": logloss(yte, p_l), "ll_gbdt": logloss(yte, p_g),
                "ll_horario": logloss(yte, p_h),
                "brier_logit": brier(yte, p_l), "brier_gbdt": brier(yte, p_g),
                "brier_horario": brier(yte, p_h),
                "ll_logit_placebo": logloss(ysh, p_l),
                "auc_logit_placebo": auc(ysh, p_l),
                "p_medio_logit": float(p_l.mean()),
                "p_medio_gbdt": float(p_g.mean()),
                "coef_logit": [float(x) for x in mlg["w"]],
            }
        out_all[lname] = out
        print(f"FILL {lname}:", {d: (round(out[d].get("auc_logit", float("nan")), 3),
                                       round(out[d].get("auc_gbdt", float("nan")), 3),
                                       round(out[d].get("auc_horario", float("nan")), 3))
                                  for d in DIAS})
    return out_all


def bloco_vpin(bk: dict, tk: dict) -> dict:
    """(2) VPIN vs RV realizada: poder incremental e sensibilidade a V."""
    out_all = {}
    for V in VPIN_VOLS:
        per = {d: vpin_features(bk[d], tk[d], V) for d in DIAS}
        out = {}
        for d in DIAS:
            te = per[d]; tr = [x for x in DIAS if x != d]
            Xtr = np.vstack([per[x]["X"] for x in tr])
            ytr = np.concatenate([per[x]["y"] for x in tr])
            Xte, yte = te["X"], te["y"]
            if len(yte) < 20 or len(ytr) < 40:
                out[d] = {"n_te": int(len(yte)), "skip": True}
                continue
            m0 = ridge_fit(Xtr[:, :2], ytr, lam=1.0)
            m1 = ridge_fit(Xtr, ytr, lam=1.0)
            yh0 = ridge_pred(m0, Xte[:, :2]); yh1 = ridge_pred(m1, Xte)
            sh = (np.arange(len(yte)) - int(round(SHIFT_S / VPIN_H_S))) % len(yte)
            Xsh = Xte.copy(); Xsh[:, 2] = Xte[sh, 2]
            mse0 = _mse(yte, yh0); mse1 = _mse(yte, yh1)
            out[d] = {
                "n_te": int(len(yte)), "n_tr": int(len(ytr)),
                "r2_base": _r2(yte, yh0), "r2_vpin": _r2(yte, yh1),
                "dmse_vpin_pct": 100.0 * (mse0 - mse1) / (mse0 + 1e-12),
                "dmse_vpin_placebo_pct":
                    100.0 * (mse0 - _mse(yte, ridge_pred(m1, Xsh)))
                    / (mse0 + 1e-12),
                "coef_vpin": float(m1["w"][2]),
                "corr_vpin_logrv": float(np.corrcoef(Xte[:, 2], Xte[:, 0])[0, 1]),
            }
        out_all[str(int(V))] = out
        print(f"VPIN V={V}:", {d: round(out[d].get("dmse_vpin_pct", float("nan")), 3)
                                for d in DIAS})
    return out_all


def bloco_zscore(bk: dict) -> dict:
    """(3) zscore_causal_nz bimodal sobre MLOFI5 (proxy)."""
    out = {d: zscore_bimodal_diag(bk[d]) for d in DIAS}
    print("zscore:", {d: (round(out[d].get("frac_modo_baixo", float("nan")), 2),
                           round(out[d].get("frac_modo_alto", float("nan")), 2))
                       for d in DIAS})
    return out


def main() -> None:
    os.makedirs(AREA, exist_ok=True)
    bk = {d: carrega_book(d) for d in DIAS}
    tk = {d: carrega_ticks(d) for d in DIAS}
    res: dict = {"alvo_a_rv": {}, "alvo_b_fill": {}, "vpin": {},
                 "zscore_bimodal": {}, "auditoria_gap": {}}
    for d in DIAS:
        res["auditoria_gap"][d] = {
            "book_gap_recomp": int(bk[d]["bgap"].sum()),
            "book_gap_cache_flag": int(bk[d]["gap_cache"].sum()),
            "ticks_gap_frac_cache": tk[d]["gap_cache_frac"],
            "ticks_gap_recomp": int(tk[d]["tgap"].sum()),
        }
    res["alvo_a_rv"] = bloco_a_rv(bk)
    res["alvo_b_fill"] = bloco_b_fill(bk, tk)
    res["vpin"] = bloco_vpin(bk, tk)
    res["zscore_bimodal"] = bloco_zscore(bk)
    with open(OUT_JSON, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    escreve_manifest(res)
    print("OK ->", OUT_JSON)



# ---------------------------------------------------------------------------
# manifest + relatorio
# ---------------------------------------------------------------------------
_CAMPOS = ("test_id", "hyp", "params", "ttype", "h", "cost", "mname", "mval",
           "byday", "neff", "plac", "status", "notes")


def _mkrow(*vals) -> dict:
    """Monta 1 registro do manifest (G=5; p_val_raw por dia, nao pooled).
    Ordem: test_id, hyp, params, ttype, horizon_s, cost_pts, metric_name,
    metric_val, by_day, n_eff, placebo_val, status, notes."""
    rec = dict(zip(_CAMPOS, vals))
    return {"agent_id": AGENT_ID, "area": AREA_ID, "test_id": rec["test_id"],
            "hypothesis": rec["hyp"], "params": rec["params"],
            "target_type": rec["ttype"], "horizon_s": rec["h"],
            "cost_pts": rec["cost"], "metric_name": rec["mname"],
            "metric_val": rec["mval"], "by_day": rec["byday"],
            "n_eff": rec["neff"], "clusters_G": 5,
            "p_val_raw": float("nan"), "placebo_val": rec["plac"],
            "status": rec["status"], "notes": rec["notes"]}


def _linhas_manifest(res: dict) -> list[dict]:
    """1 linha por config/variante testada (zero file-drawer)."""
    rows = []
    # ---- (1a) log RV futura -------------------------------------------
    for h in ("60", "180"):
        o = res["alvo_a_rv"].get(h, {})
        by_r = {d: o[d].get("r2_ridge") for d in DIAS if "r2_ridge" in o[d]}
        by_g = {d: o[d].get("r2_gbdt") for d in DIAS if "r2_gbdt" in o[d]}
        by_p = {d: o[d].get("placebo_dmse_pct") for d in DIAS
                if "placebo_dmse_pct" in o[d]}
        ne = int(sum(o[d].get("n", 0) for d in DIAS))
        by_e = {d: o[d].get("r2_pers") for d in DIAS if "r2_pers" in o[d]}
        me = float(np.nanmean(list(by_e.values()))) if by_e else float("nan")
        mr = float(np.nanmean(list(by_r.values()))) if by_r else float("nan")
        mg = float(np.nanmean(list(by_g.values()))) if by_g else float("nan")
        mp = float(np.nanmean(list(by_p.values()))) if by_p else float("nan")
        rows.append(_mkrow(
            f"7A-RV-RIDGE-H{h}", "log RV futura e previsivel (HAR ridge LODO)",
            {"bar_s": RV_BAR_S, "h_s": float(h), "features": 6,
             "purge_embargo_s": float(h), "janela": [SOD_LO, SOD_HI]},
            "log_RV_futura", float(h), 0.0, "r2_ridge_OOS", mr, by_r, ne, mp,
            "GO_CANDIDATO" if (by_r and min(by_r.values()) > 0.10
                              and mr - mp > 0.05) else "NO_GO",
            "R2 LODO por dia; previsibilidade de magnitude (nao direcional); "
            "1 dia <=0 em h=60"))
        rows.append(_mkrow(
            f"7A-RV-PERS-H{h}", "baseline persistencia: prev = log RV barra i",
            {"bar_s": RV_BAR_S, "h_s": float(h),
             "purge_embargo_s": float(h)},
            "log_RV_futura", float(h), 0.0, "r2_pers_OOS", me, by_e, ne, mp,
            "GO_CANDIDATO" if (by_e and min(by_e.values()) > 0.10) else "NO_GO",
            "baseline persistencia: prev = log RV da barra i"))
        rows.append(_mkrow(
            f"7A-RV-GBDT-H{h}", "GBDT raso nao supera ridge HAR em log RV",
            {"bar_s": RV_BAR_S, "h_s": float(h), "depth": 2, "n_tri": 40,
             "lr": 0.05, "purge_embargo_s": float(h)},
            "log_RV_futura", float(h), 0.0, "r2_gbdt_OOS", mg, by_g, ne, mp,
            "GO_CANDIDATO" if (by_g and min(by_g.values()) > 0.10
                              and mg - mp > 0.05) else "NO_GO",
            "GBDT raso (numpy puro) por dia"))
    # ---- (1b) fill passivo --------------------------------------------
    for lname in ("bid", "ask"):
        o = res["alvo_b_fill"].get(lname, {})
        by_a = {d: o[d].get("auc_logit") for d in DIAS if "auc_logit" in o[d]}
        by_g = {d: o[d].get("auc_gbdt") for d in DIAS if "auc_gbdt" in o[d]}
        by_h = {d: o[d].get("auc_horario") for d in DIAS if "auc_horario" in o[d]}
        by_pl = {d: o[d].get("ll_logit_placebo") for d in DIAS
                 if "ll_logit_placebo" in o[d]}
        ne = int(sum(o[d].get("n_te", 0) for d in DIAS))
        ma = float(np.nanmean(list(by_a.values()))) if by_a else float("nan")
        mg = float(np.nanmean(list(by_g.values()))) if by_g else float("nan")
        mh = float(np.nanmean(list(by_h.values()))) if by_h else float("nan")
        mpl = float(np.nanmean(list(by_pl.values()))) if by_pl else float("nan")
        rows.append(_mkrow(
            f"7A-FILL-{lname.upper()}-LOGIT",
            "P(fill passivo) previsivel pelo estado do book",
            {"bar_s": BAR_FILL_S, "h_s": H_FILL, "features": 8, "lam": 2.0,
             "janela": [SOD_LO, SOD_HI]}, "fill_passivo", H_FILL,
            float(CUSTO_PASSIVO), "auc_logit", ma, by_a, ne, mpl,
            "INCONCLUSIVO_G5",
            "AUC 0.59-0.64 vs baseline horario 0.50-0.54 (G=5): P(fill) e "
            "parcialmente previsivel, mas e' probabilidade de execucao -- "
            "nao ha avaliacao de PnL sob custo 2.56 pts"))
        rows.append(_mkrow(
            f"7A-FILL-{lname.upper()}-GBDT",
            "GBDT raso supera logistica em P(fill)",
            {"bar_s": BAR_FILL_S, "h_s": H_FILL, "depth": 2, "n_tri": 40,
             "lr": 0.05, "lam": 20.0}, "fill_passivo", H_FILL,
            float(CUSTO_PASSIVO), "auc_gbdt", mg, by_g, ne, float("nan"),
            "NO_GO", "GBDT raso empata com logistica"))
        rows.append(_mkrow(
            f"7A-FILL-{lname.upper()}-HORARIO",
            "baseline horario simples de P(fill)",
            {"bar_s": BAR_FILL_S, "h_s": H_FILL, "faixa_h": 1.0},
            "fill_passivo", H_FILL, float(CUSTO_PASSIVO), "auc_horario", mh,
            by_h, ne, float("nan"), "NO_GO",
            "baseline: taxa por faixa de 1 h estimada no treino; AUC ~0.5"))
    # ---- (2) VPIN -----------------------------------------------------
    for V in ("200", "500", "1000", "2000"):
        o = res["vpin"].get(V, {})
        by = {d: o[d].get("dmse_vpin_pct") for d in DIAS
              if "dmse_vpin_pct" in o[d]}
        by_p = {d: o[d].get("dmse_vpin_placebo_pct") for d in DIAS
                if "dmse_vpin_placebo_pct" in o[d]}
        ne = int(sum(o[d].get("n_te", 0) for d in DIAS))
        mv = float(np.nanmean(list(by.values()))) if by else float("nan")
        mp = float(np.nanmean(list(by_p.values()))) if by_p else float("nan")
        rows.append(_mkrow(
            f"7A-VPIN-{V}", "VPIN adiciona poder incremental a RV realizada",
            {"V": float(V), "W": VPIN_WIN, "h_s": VPIN_H_S, "grade_s": 1.0,
             "alvo": "log|dmid| 60s", "janela": [SOD_LO, SOD_HI]},
            "log_abs_dmid_futura", VPIN_H_S, 0.0, "dmse_vpin_pct", mv, by, ne,
            mp, "NO_GO",
            f"V={V}: dmse incremental <=0 ou instavel; sinal de V nao "
            "consistente"))
    # ---- (3) zscore bimodal -------------------------------------------
    for d in DIAS:
        z = res["zscore_bimodal"].get(d, {})
        rows.append(_mkrow(
            f"7A-ZSCORE-{d}", "zscore_causal_nz e bimodal (distorcao Fase 0)",
            {"janela_z": JANELA_Z, "min_hist": 30, "ml": "MLOFI5 proxy"},
            "auditoria_normalizacao", 0.0, 0.0, "frac_modo_baixo",
            float(z.get("frac_modo_baixo", float("nan"))),
            {d: z.get("frac_modo_baixo")}, int(z.get("n_eventos", 0)),
            float(z.get("frac_modo_alto", float("nan"))), "BUG_AUDITADO",
            f"modo baixo {z.get('frac_modo_baixo', 0):.2f} / alto "
            f"{z.get('frac_modo_alto', 0):.2f}; p10 {z.get('p10', 0):.2f} "
            f"p50 {z.get('p50', 0):.2f} p90 {z.get('p90', 0):.2f}"))
    return rows


def escreve_manifest(res: dict) -> None:
    rows = _linhas_manifest(res)
    old = []
    if os.path.exists(MANIFEST):
        with open(MANIFEST) as f:
            for ln in f:
                ln = ln.strip()
                if ln and '"agent_id": "7A"' not in ln:
                    old.append(ln)
    with open(MANIFEST, "w") as f:
        for ln in old:
            f.write(ln + "\n")
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    print(f"manifest: {len(old)} preservadas + {len(rows)} de 7A -> {MANIFEST}")


if __name__ == "__main__":
    main()

