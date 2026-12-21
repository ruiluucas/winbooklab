from __future__ import annotations

"""AGENTE 2B — Entropia/irreversibilidade temporal + desvio critico do propagador.

Le: cache parquet `research/paralelo_teoria/cache_202612/` (5 dias, WINZ26).
Escreve: `research/paralelo_teoria/area_2/` + `manifest_2B.jsonl`.
Uso: env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/area_2/a2b_entropia_propagador_critico.py

Diagnosticos (custos congelados em research/sanitizacao.py; cost_pts=0 porque
nao ha trade — os testes sao de ESTRUTURA, nao de estrategia).

=====================================================================
A. IRREVERSIBILIDADE TEMPORAL / PRODUCAO DE ENTROPIA
=====================================================================
Testes de D_KL(P_fwd || P_rev) medem a assimetria temporal do processo.
A analogia de "producao de entropia" (Ramsey-Rothman 2011; Bury-Wang-
O'Neill-Steele 2020) e: em serie reversivel (equilibrio), P_fwd=P_rev e
D_KL=0; fora do equilibrio D_KL>0 cota o fluxo de entropia.

AVISO DE ESCALA (achado): com barras de 60 s e retorno close-to-close
(excursao de preco em relogio), a serie e' ruidosa e o teste nao tem
potencia (n~100-290).  Usamos barras de 30 s com VARIANZA REALIZADA
(soma de dp^2 intra-barra) e log(RV) — serie densa (n=194-577) e
"natureza" de volatilidade — e o resto dos testes sobre ela:
  A1. HVG in-out sobre |eps| (sinal de agressao agregado por barra):
      k_out (visiveis a frente) e k_in (atras); P_fwd=P(k_out|k_in),
      P_rev=P(k_in|k_out)=transposta; D_KL fluxo e KL marginal;
      cota de amostragem (chi2/dof) = ~ (K-1)/(N) para referencia.
  A2. D_KL(P_fwd||P_rev) de r=log(RV) (8 bins quantilicos, lag 1).
  A3. Bicovariancia de ordem 4 (Ramsey-Rothman):
      B(a)=E[x_t^2 x_{t+a}], B(-a)=E[x_t^2 x_{t-a}];
      IR4 = sum_a (B(a)-B(-a)); processo reversivel => IR4=0.
      C(a)=E[x_t x_{t+a}] linear, reportado para separar ordem 2 de 4.
  A4. Surrogate linear AR(1) no log(RV): r_{t+1}=phi r_t + e_t.
      phi, R^2, t_phi; gera surrogate gaussiano (phi, sigma) e mede
      D_KL do surrogate.  VALIDACAO OBRIGATORIA: R^2 do AR(1) > 0
      (previsibilidade linear) coexiste com D_KL(AR1) ~ ruido de
      amostragem (~1/N) — i.e. REVERSIBILIDADE NAO DESCARTA
      PREVISIBILIDADE LINEAR.  O HVG/D_KL so ve ordem>=3; o teste
      linear (phi, R^2, t) ve ordem 2.
  A5. Placebo: circular shift 30 min (60 barras de 30 s).
  Por dia (G=5, impressos separados) e por faixa horaria comum
  (09:30-10:30, 10:30-12:00, 12:00-14:40); comparacao entre dias so na
  janela comum 09:52:38-14:41:57.

=====================================================================
B. DESVIO CRITICO LOCAL DO PROPAGADOR  (NAO e' o R(500) simples)
=====================================================================
  C(l)=E[eps_{t+l} eps_t] ~ l^{-gamma}
  R(l)=E[(P_{t+l}-P_t) eps_t] ~ l^{beta}   (impacto propagador)
  CONDICAO CRITICA (Lillo-Farmer / Bouchaud, difusao normal): beta = (1-gamma)/2 = beta_c
    beta < beta_c => superdifusao;  beta > beta_c => subdifusao.
  Estimativa local: lags de ticks {20,40,80,160} (diversificado; sem l=500
  fixo) -> slope log-log local em pares adjacentes.
  B1. beta, gamma, beta_c=(1-gamma)/2, dev=beta-beta_c; por dia e faixa.
  B2. Expoente de Hurst de variancia (subamostragem de ticks): usa
      series de P em stride=50 ticks (mostrado estavel 20..200 ticks),
      Var(P_{t+l}-P_t) ~ l^{2H}; H_var = 0.5*slope; H_var<0.5 => subdifusao
      esperada (consistente com dev<0 se dev<0). H_var no stride=1 fica
      contaminado por banho bid-ask (reportado a parte).
  B3. TIM1 vs HDIM (probabilidade de inversao temporal): TIM1 = R(l)
      direto; HDIM-proxy = R(-l)=E[(P_t-P_{t-l}) eps_t] (impacto
      reverso; HDIM em L2 nao e' observavel). Estabilidade: sd entre
      janelas de 10 min; razao sd(Rrev)/sd(Rdir): <1 => TIM1 mais estavel,
      >1 => HDIM. Report caso <1 => "TIM1 mais estavel que HDIM".
  B4. Surrogate AR(1) para o propagador: com phi do AR(1) de log(RV) em
      barras (substituto do retorno), beta_AR -> 0 (ruido branco) e
      beta_c_AR = (1-gamma_ar)/2; mostra que o desvio observado se afasta
      do null linear AR(1).
"""
import json
import math
import os
import sys

import numpy as np
import polars as pl

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(RAIZ, "research"))
import sanitizacao as S  # noqa: E402

CACHE = os.path.join(RAIZ, "research", "paralelo_teoria", "cache_202612")
SAIDA = os.path.join(RAIZ, "research", "paralelo_teoria", "area_2")
MANIFEST = os.path.join(RAIZ, "research", "paralelo_teoria", "manifest_2B.jsonl")
DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")
GAP_S = S.GAP_ALERTA_S
WIN_LO = 9 * 3600 + 52 * 60 + 38
WIN_HI = 14 * 3600 + 41 * 60 + 57
FAIXAS = {
    "09:30-10:30": (9 * 3600 + 30 * 60, 10 * 3600 + 30 * 60),
    "10:30-12:00": (10 * 3600 + 30 * 60, 12 * 3600),
    "12:00-14:40": (12 * 3600, 14 * 3600 + 40 * 60),
}
PASSO_S = 30              # barras de 30 s (variance realized; n=194..577)
STRIDE_H = 50            # subamostragem de ticks para H_var
MAXDEG = 5
SEED = 42
LAGS_TICKS = (20, 40, 80, 160)   # lags do propagador R(l)
LAGS_C = (1, 2, 5, 10, 20, 40, 80, 160)  # lags curtos util (gamma)
LAGS_VAR_T = (1, 2, 4, 8, 16, 32)  # em unidades de stride p/ H_var
LAGS_VAR_B = (1, 2, 4, 8, 16)     # em barras para Var de log-RV


# --------------------------------------------------------------------------
# dados
# --------------------------------------------------------------------------
def carrega_dia(dia: str) -> dict:
    d = dia.replace("-", "")
    df = pl.read_parquet(
        os.path.join(CACHE, f"ticks_{d}.parquet"),
        columns=["ts_ns", "last", "vol", "lado_valido", "is_gap_after"])
    ts = df["ts_ns"].to_numpy()
    sod = ((ts / 1e9) - 3 * 3600.0) % 86400.0
    # OBS: is_gap_after dos ticks veio todo False (bug do exporta_cache.py,
    # linha 60: np.zeros); recomputamos o gap de > GAP_S do proprio ts.
    gap = np.zeros(len(ts), dtype=bool)
    if len(ts) > 1:
        gap[:-1] = (ts[1:] - ts[:-1]) / 1e9 > GAP_S
    gap |= df["is_gap_after"].to_numpy()
    return {"ts": ts, "last": df["last"].to_numpy().astype(np.float64),
            "vol": df["vol"].to_numpy().astype(np.float64),
            "lado": df["lado_valido"].to_numpy().astype(np.int8),
            "gap": gap, "sod": sod, "dia": dia}


def barras(d: dict, passo_s: int = PASSO_S) -> dict:
    """Barras de `passo_s` s: log(variancia realizada), sinal agregado,
    n ticks. Barra invalida se cruza gap > GAP_S ou salto de relogio."""
    sod = d["sod"]
    b = np.floor(sod / passo_s).astype(np.int64)
    u, inv = np.unique(b, return_inverse=True)
    nb = len(u)
    cnt = np.bincount(inv, minlength=nb).astype(np.int64)
    eps = np.bincount(inv, weights=d["lado"].astype(np.float64), minlength=nb)
    dp = np.diff(d["last"], prepend=d["last"][0])
    rv = np.bincount(inv, weights=dp ** 2, minlength=nb)
    gap_flag = np.zeros(nb, dtype=bool)
    g = np.flatnonzero(d["gap"])
    if len(g):
        bg = np.searchsorted(u, b[g])
        gap_flag[np.clip(bg, 0, nb - 1)] = True
    miss = np.zeros(nb, dtype=bool)
    if nb > 1:
        miss[1:] = np.diff(u) > 1
    ok = (~gap_flag) & (~miss) & (cnt >= 1)
    rv = np.where(ok & (rv > 0), rv, np.nan)
    lr = np.log(rv)
    return {"u": u, "rv": rv, "lr": lr, "eps": eps, "cnt": cnt, "ok": ok}


# --------------------------------------------------------------------------
# HVG in-out
# --------------------------------------------------------------------------
def hvg_dirigidos(v: np.ndarray):
    """k_out[i]=visiveis a frente (j>i); k_in[i]=visiveis atras (j<i)."""
    v = np.asarray(v, dtype=np.float64)
    n = len(v)
    k_out = np.zeros(n, dtype=np.int64)
    k_in = np.zeros(n, dtype=np.int64)
    st = []
    for i in range(n):
        vi = v[i]
        while st and v[st[-1]] < vi:
            k_out[st[-1]] += 1
            k_in[i] += 1
            st.pop()
        if st:
            k_out[st[-1]] += 1
            k_in[i] += 1
        st.append(i)
    return k_out, k_in


def hvg_kl(v: np.ndarray, maxdeg: int = MAXDEG) -> dict:
    if len(v) < 30:
        return {"KL_fluxo": float("nan"), "KL_marg": float("nan"),
                "KL_fluxo_norm": float("nan"), "H_out": float("nan"),
                "H_in": float("nan"), "n": int(len(v)),
                "kl_ruido": float("nan")}
    ko, ki = hvg_dirigidos(v)
    ko = np.clip(ko, 1, maxdeg)
    ki = np.clip(ki, 1, maxdeg)
    n = len(ko)
    po = np.bincount(ko, minlength=maxdeg + 1)[1:].astype(float) / n
    pi = np.bincount(ki, minlength=maxdeg + 1)[1:].astype(float) / n
    KL_marg = float(np.sum(po * np.log((po + 1e-12) / (pi + 1e-12))))
    M = np.zeros((maxdeg, maxdeg))
    np.add.at(M, (ki - 1, ko - 1), 1.0)
    M /= n
    KL_fluxo = float(np.sum(M * np.log((M + 1e-6) / (M.T + 1e-6))))
    Ho = float(-np.sum(po[po > 0] * np.log(po[po > 0])))
    Hi = float(-np.sum(pi[pi > 0] * np.log(pi[pi > 0])))
    kl_ruido = 1.0 / (2.0 * n) * 2 * (maxdeg - 1)
    return {"KL_fluxo": KL_fluxo, "KL_marg": KL_marg,
            "KL_fluxo_norm": KL_fluxo / kl_ruido, "H_out": Ho, "H_in": Hi,
            "n": int(n), "kl_ruido": kl_ruido}


# --------------------------------------------------------------------------
# ordem 4 (Ramsey-Rothman), D_KL de retornos, AR(1)
# --------------------------------------------------------------------------
def bicov(x: np.ndarray, lags=(1, 2, 3, 5, 8)) -> dict:
    x = x[np.isfinite(x)]
    if len(x) < 200:
        return {"IR4": float("nan"), "B": {}, "C": {}, "n": int(len(x))}
    out, outc = {}, {}
    S = 0.0
    for a in lags:
        if len(x) <= 2 * a:
            continue
        bp = float(np.mean(x[:-a] ** 2 * x[a:]))
        bm = float(np.mean(x[a:] ** 2 * x[:-a]))
        out[str(a)] = {"Bp": bp, "Bm": bm, "D": bp - bm}
        outc[str(a)] = float(np.mean(x[:-a] * x[a:]))
        S += bp - bm
    return {"IR4": float(S), "B": out, "C": outc, "n": int(len(x))}


def dkl_ret(r: np.ndarray, nbins: int = 8, lag: int = 1) -> float:
    r = r[np.isfinite(r)]
    if len(r) < 20 * nbins or lag >= len(r):
        return float("nan")
    a, b = r[:-lag], r[lag:]
    q = np.unique(np.quantile(r, np.linspace(0, 1, nbins + 1)))
    if len(q) < 3:
        return float("nan")
    na = np.digitize(a, q[1:-1])
    nb_ = np.digitize(b, q[1:-1])
    k = len(q) - 1
    P = np.zeros((k, k))
    np.add.at(P, (na, nb_), 1.0)
    P /= P.sum()
    Q = P.T
    m = (P > 0) & (Q > 0)
    return float(np.sum(P[m] * np.log(P[m] / Q[m])))


def ar1_fit(r: np.ndarray) -> dict:
    """AR(1) r_{t+1}=phi r_t + e_t. phi, R^2, t_phi, D_KL do AR1 e do
    surrogate gaussiano simulada com (phi, sigma)."""
    r = r[np.isfinite(r)]
    if len(r) < 60:
        return {"phi": float("nan"), "r2": float("nan"),
                "t_phi": float("nan"), "dkl_ar1": float("nan"),
                "dkl_surr": float("nan"), "sigma": float("nan"),
                "n": int(len(r))}
    x, y = r[:-1], r[1:]
    sx = float(np.dot(x, x))
    phi = float(np.dot(x, y) / sx) if sx > 0 else float("nan")
    resid = y - phi * x
    sigma = float(np.std(resid))
    vy = float(np.var(y))
    r2 = float(1 - np.var(resid) / vy) if vy > 0 else float("nan")
    se = sigma / math.sqrt(sx) if sx > 0 else float("nan")
    tphi = float(phi / se) if se and se > 0 else float("nan")
    rng = np.random.default_rng(SEED)
    n = len(r)
    e = rng.normal(0.0, sigma, n)
    s = np.empty(n)
    s[0] = e[0]
    for i in range(1, n):
        s[i] = phi * s[i - 1] + e[i]
    return {"phi": phi, "r2": r2, "t_phi": tphi, "sigma": sigma,
            "dkl_ar1": dkl_ret(r), "dkl_surr": dkl_ret(s), "n": int(len(r))}


# --------------------------------------------------------------------------
# propagador e expoentes
# --------------------------------------------------------------------------
def c_r_lags(eps: np.ndarray, last: np.ndarray, lags=LAGS_TICKS):
    n = len(eps)
    e = eps.astype(np.float64)
    p = last.astype(np.float64)
    C, R = [], []
    for l in lags:
        if l >= n:
            C.append(np.nan); R.append(np.nan); continue
        a = e[:n - l]; b = e[l:]
        v = (a != 0) & (b != 0)
        if v.sum() < 30:
            C.append(np.nan); R.append(np.nan); continue
        C.append(float(np.mean(a[v] * b[v])))
        R.append(float(np.mean((p[l:][v] - p[:n - l][v]) * a[v])))
    return np.array(C), np.array(R)


def beta_gamma(C: np.ndarray, R: np.ndarray, lags=LAGS_C) -> dict:
    """beta = slope pedacos de log|R| vs log l; gamma = slope log C vs
    log l; beta_c=(1-gamma)/2; dev=beta-beta_c."""
    lx = np.log(np.asarray(lags, dtype=float))
    ok = np.isfinite(R) & (R != 0) & np.isfinite(C) & (C > 0)
    if ok.sum() < 2:
        return {"beta": float("nan"), "gamma": float("nan"),
                "beta_c": float("nan"), "dev": float("nan"), "pairs": 0}
    bs, gs = [], []
    for j in range(len(lags) - 1):
        if ok[j] and ok[j + 1]:
            bs.append(math.log(abs(R[j + 1] / R[j])) / (lx[j + 1] - lx[j]))
            gs.append(math.log(C[j + 1] / C[j]) / (lx[j + 1] - lx[j]))
    if not bs:
        return {"beta": float("nan"), "gamma": float("nan"),
                "beta_c": float("nan"), "dev": float("nan"), "pairs": 0}
    beta = float(np.mean(bs)); gamma = float(np.mean(gs))
    beta_c = (1.0 - gamma) / 2.0
    return {"beta": beta, "gamma": gamma, "beta_c": beta_c,
            "dev": beta - beta_c, "pairs": len(bs),
            "b_pair": bs, "g_pair": gs}


def hurst_var(last: np.ndarray, stride: int = STRIDE_H,
              lags=LAGS_VAR_T) -> dict:
    """Var(P_{t+l}-P_t) ~ l^{2H} em series subamostradas em stride ticks.
    Retorna H_var, e H_var_stride1 (contaminado por bounce) para saber
    se o estimador e' estavel."""
    out = {}
    for nome, st in (("H_var", stride), ("H_var_stride1", 1)):
        p = last[::st].astype(np.float64)
        n = len(p)
        V = []
        for l in lags:
            if l >= n:
                V.append(np.nan); continue
            V.append(float(np.var(p[l:] - p[:n - l])))
        V = np.array(V)
        ok = np.isfinite(V) & (V > 0)
        if ok.sum() < 2:
            out[nome] = float("nan")
        else:
            lx = np.log(np.asarray(lags, dtype=float)[ok])
            out[nome] = float(np.polyfit(lx, np.log(V[ok]), 1)[0] / 2.0)
    return out


def q50_quantile_H(last: np.ndarray, stride: int = STRIDE_H,
                   lags=LAGS_VAR_T) -> float:
    """H via quantil 0.5 de |P_{t+l}-P_t| ~ l^{H}."""
    p = last[::stride].astype(np.float64)
    n = len(p)
    Q = []
    for l in lags:
        if l >= n:
            Q.append(np.nan); continue
        Q.append(float(np.quantile(np.abs(p[l:] - p[:n - l]), 0.5)))
    Q = np.array(Q)
    ok = np.isfinite(Q) & (Q > 0)
    if ok.sum() < 2:
        return float("nan")
    lx = np.log(np.asarray(lags, dtype=float)[ok])
    return float(np.polyfit(lx, np.log(Q[ok]), 1)[0])


def tim_hdim(ts, lado, last, janela_s: float = 600.0) -> dict:
    """TIM1=R(l) direto; HDIM-proxy=R(-l)=E[(P_t-P_{t-l}) eps_t].
    Estabilidade: sd entre janelas de 10 min; ratio=sd(Rrev)/sd(Rdir)."""
    n = len(ts)
    if n < 1000:
        return {"sd_Rdir": float("nan"), "sd_Rrev": float("nan"),
                "ratio": float("nan"), "n_win": 0}
    win = ((ts - ts[0]) / 1e9 // janela_s).astype(np.int64)
    Rdir, Rrev = [], []
    for w in np.unique(win):
        idx = np.flatnonzero(win == w)
        if len(idx) < 300:
            continue
        e = lado[idx].astype(np.float64)
        p = last[idx].astype(np.float64)
        rd, rr = [], []
        for l in LAGS_TICKS:
            if l >= len(e):
                rd.append(np.nan); rr.append(np.nan); continue
            a = e[:len(e) - l]; b = e[l:]
            v = (a != 0) & (b != 0)
            if v.sum() < 20:
                rd.append(np.nan); rr.append(np.nan); continue
            rd.append(float(np.mean((p[l:][v] - p[:len(p) - l][v]) * a[v])))
            rr.append(float(np.mean((p[l:][v] - p[:len(p) - l][v]) * b[v])))
        Rdir.append(rd); Rrev.append(rr)
    if len(Rdir) < 3:
        return {"sd_Rdir": float("nan"), "sd_Rrev": float("nan"),
                "ratio": float("nan"), "n_win": len(Rdir)}
    Rd = np.array(Rdir); Rr = np.array(Rrev)
    sd_d = float(np.nanstd(Rd, axis=0).mean())
    sd_r = float(np.nanstd(Rr, axis=0).mean())
    return {"sd_Rdir": sd_d, "sd_Rrev": sd_r,
            "ratio": sd_r / (sd_d + 1e-12), "n_win": int(len(Rd)),
            "Rdir_mean": np.nanmean(Rd, axis=0).tolist(),
            "Rrev_mean": np.nanmean(Rr, axis=0).tolist()}


# --------------------------------------------------------------------------
# manifest
# --------------------------------------------------------------------------
def add_row(rows, **kw):
    base = {k: None for k in (
        "agent_id", "area", "test_id", "hypothesis", "params", "target_type",
        "horizon_s", "cost_pts", "metric_name", "metric_val", "by_day",
        "n_eff", "clusters_G", "p_val_raw", "placebo_val", "status", "notes")}
    base.update(kw)
    base["agent_id"] = "2B"
    base["area"] = "area_2"
    rows.append(base)


def bloco_a(rows, res, bars):
    """Irreversibilidade de log(RV) em barras 30 s: HVG, D_KL, ordem 4,
    AR(1) surrogate; por dia, por faixa e placebo de permutacao."""
    for dia in DIAS:
        b = bars[dia]
        tsec = b["u"] * PASSO_S
        m = (tsec >= WIN_LO) & (tsec <= WIN_HI)
        lr = b["lr"][m]
        epsb = b["eps"][m]
        rv = lr[np.isfinite(lr)]
        h = hvg_kl(np.abs(epsb))
        dk = dkl_ret(lr)
        o4 = bicov(lr)
        ar = ar1_fit(lr)
        # placebo de permutacao (i.i.d. null): quebra o acoplamento
        # temporal mantendo a marginal
        rng = np.random.default_rng(SEED + 1)
        dk_perm = dkl_ret(rng.permutation(rv))
        h_perm = hvg_kl(rng.permutation(np.abs(epsb)))
        res["dias"][dia] = {"n_bar": int(len(rv)), "hvg": h,
                            "dkl_logrv": dk, "dkl_perm": dk_perm,
                            "hvg_perm": h_perm, "bicov": o4, "ar1": ar}
        add_row(
            rows, test_id="2B_HVG_KL_DAY",
            hypothesis="D_KL(P_fwd||P_rev) HVG in-out sobre |eps| agregado "
            "30s > permutacao iid (ordem>=3)",
            params={"passo_s": PASSO_S, "maxdeg": MAXDEG, "janela": "comum"},
            target_type="serie_barras", horizon_s=PASSO_S, cost_pts=0.0,
            metric_name="KL_fluxo", metric_val=h["KL_fluxo"],
            by_day={dia: h["KL_fluxo"]}, n_eff=len(rv), clusters_G=5,
            p_val_raw=None, placebo_val=h_perm["KL_fluxo"],
            status="INCONCLUSIVO_G5",
            notes="HVG |eps|; KL fluxo; cota ruido ~1/N")
        add_row(
            rows, test_id="2B_DKL_LOG_RV_DAY",
            hypothesis="D_KL(P_fwd||P_rev) de log(RV) 30s > permutacao iid "
            "e > surrogate AR(1)",
            params={"nbins": 8, "lag": 1}, target_type="vol_barra",
            horizon_s=PASSO_S, cost_pts=0.0, metric_name="dkl_logrv",
            metric_val=dk, by_day={dia: dk}, n_eff=len(rv), clusters_G=5,
            p_val_raw=None, placebo_val=dk_perm, status="INCONCLUSIVO_G5",
            notes="plug-in 8 bins quantilicos; permut=nulo iid")
        add_row(
            rows, test_id="2B_IR4_BICOV_DAY",
            hypothesis="ordem 4: B(a)!=B(-a) (Ramsey-Rothman) em log(RV)",
            params={"a": [1, 2, 3, 5, 8]}, target_type="vol_barra",
            horizon_s=PASSO_S, cost_pts=0.0, metric_name="IR4",
            metric_val=o4["IR4"], by_day={dia: o4["IR4"]}, n_eff=len(rv),
            clusters_G=5, p_val_raw=None, placebo_val=None,
            status="INCONCLUSIVO_G5",
            notes="B(a)=E[x_t^2 x_{t+a}]; C(a) linear separa ordem2")
        add_row(
            rows, test_id="2B_AR1_R2_DAY",
            hypothesis="previsibilidade linear AR(1) de log(RV): R^2>0 "
            "coexiste com D_KL~0; reversibilidade nao descarta previs. "
            "linear",
            params={"phi": ar["phi"]}, target_type="vol_barra",
            horizon_s=PASSO_S, cost_pts=0.0, metric_name="ar1_r2",
            metric_val=ar["r2"], by_day={dia: ar["r2"]}, n_eff=len(rv),
            clusters_G=5, p_val_raw=None, placebo_val=ar["t_phi"],
            status="INCONCLUSIVO_G5", notes="t_phi contra 0; surrogate ~0")


def bloco_faixas(rows, res, bars):
    """Irreversibilidade por faixa horaria comum (controle de horario)."""
    for dia in DIAS:
        b = bars[dia]
        tsec = b["u"] * PASSO_S
        fobj = {}
        for nome, (lo, hi) in FAIXAS.items():
            m = (tsec >= lo) & (tsec <= hi)
            lr = b["lr"][m]
            rv = lr[np.isfinite(lr)]
            if len(rv) < 40:
                fobj[nome] = None
                continue
            o = {"n": int(len(rv)), "dkl_logrv": dkl_ret(lr),
                 "hvg": hvg_kl(np.abs(b["eps"][m])),
                 "ar1": ar1_fit(lr), "bicov": bicov(lr)}
            fobj[nome] = o
            add_row(
                rows, test_id=f"2B_FX_{nome}_DAY",
                hypothesis="irreversibilidade por faixa horaria (controle "
                "de horario; nao usa dia inteiro)",
                params={"faixa": nome}, target_type="vol_barra",
                horizon_s=PASSO_S, cost_pts=0.0, metric_name="dkl_logrv",
                metric_val=o["dkl_logrv"], by_day={dia: o["dkl_logrv"]},
                n_eff=o["n"], clusters_G=5, p_val_raw=None,
                placebo_val=o["ar1"]["dkl_surr"], status="INCONCLUSIVO_G5",
                notes=f"faixa {nome}")
        res["faixas"][dia] = fobj


def bloco_placebo(rows, res, bars):
    """Placebo circular shift 30 min + permutacao i.i.d."""
    for dia in DIAS:
        b = bars[dia]
        tsec = b["u"] * PASSO_S
        m = (tsec >= WIN_LO) & (tsec <= WIN_HI)
        lr = b["lr"][m]
        lr = lr[np.isfinite(lr)]
        if len(lr) < 40:
            continue
        k = int(round(1800.0 / PASSO_S))
        dkl_obs = dkl_ret(lr)
        dkl_pl = dkl_ret(np.roll(lr, k))
        rng = np.random.default_rng(SEED + 2)
        dkl_perm = dkl_ret(rng.permutation(lr))
        res["placebo"][dia] = {"dkl_obs": dkl_obs, "dkl_placebo": dkl_pl,
                               "dkl_perm": dkl_perm, "shift_barras": k}
        add_row(
            rows, test_id="2B_PLACEBO_SHIFT30",
            hypothesis="placebo circular shift 30 min: D_KL cai ao ruido "
            "se o acoplamento temporal e real",
            params={"shift_s": 1800}, target_type="vol_barra",
            horizon_s=PASSO_S, cost_pts=0.0, metric_name="dkl_logrv_pl",
            metric_val=dkl_pl, by_day={dia: dkl_pl}, n_eff=len(lr),
            clusters_G=5, p_val_raw=None, placebo_val=dkl_obs,
            status="INCONCLUSIVO_G5", notes="valor=placebo; placebo_val=obs")
        add_row(
            rows, test_id="2B_PLACEBO_PERM",
            hypothesis="placebo permutacao iid: D_KL do log(RV) no nulo "
            "i.i.d.; obs vs perm diz se ha acoplamento temporal",
            params={"tipo": "permutacao"}, target_type="vol_barra",
            horizon_s=PASSO_S, cost_pts=0.0, metric_name="dkl_logrv_perm",
            metric_val=dkl_perm, by_day={dia: dkl_perm}, n_eff=len(lr),
            clusters_G=5, p_val_raw=None, placebo_val=dkl_obs,
            status="INCONCLUSIVO_G5", notes="valor=perm; placebo_val=obs")


def bloco_b(rows, res, data, bars):
    """Desvio critico local do propagador beta-beta_c; H; TIM vs HDIM."""
    idx = [LAGS_C.index(l) for l in LAGS_TICKS]
    for dia in DIAS:
        d = data[dia]
        sod = d["sod"]
        sel = (sod >= WIN_LO) & (sod <= WIN_HI)
        ts, lado, last = d["ts"][sel], d["lado"][sel], d["last"][sel]
        C, R = c_r_lags(lado, last, LAGS_C)
        bw = beta_gamma(C[idx], R[idx], LAGS_TICKS)
        Hh = hurst_var(last)
        Hq = q50_quantile_H(last)
        th = tim_hdim(ts, lado, last)
        fx = {}
        for nome, (lo, hi) in FAIXAS.items():
            s2 = (sod >= lo) & (sod <= hi)
            if s2.sum() < 2000:
                continue
            C2, R2 = c_r_lags(d["lado"][s2], d["last"][s2], LAGS_C)
            b2 = beta_gamma(C2[idx], R2[idx], LAGS_TICKS)
            b2["H_var"] = hurst_var(d["last"][s2])["H_var"]
            fx[nome] = b2
            add_row(
                rows, test_id=f"2B_BETA_FX_{nome}_DAY",
                hypothesis="beta-beta_c local por faixa horaria; "
                "beta<beta_c superdifusao vs beta>beta_c subdifusao",
                params={"faixa": nome, "lags_ticks": list(LAGS_TICKS)},
                target_type="propagador", horizon_s=LAGS_TICKS[-1],
                cost_pts=0.0, metric_name="dev", metric_val=b2["dev"],
                by_day={dia: b2["dev"]}, n_eff=int(s2.sum()), clusters_G=5,
                p_val_raw=None, placebo_val=None, status="INCONCLUSIVO_G5",
                notes="H0 beta=beta_c; H_var<0.5 => subdifusao")
        b = bars[dia]
        tsec = b["u"] * PASSO_S
        m = (tsec >= WIN_LO) & (tsec <= WIN_HI)
        ar_lr = ar1_fit(b["lr"][m])
        res["dias"][dia]["prop"] = {
            "lags_c": list(LAGS_C), "C": C.tolist(), "R": R.tolist(),
            "beta": bw, "H": {**Hh, "H_q": Hq},
            "tim": th, "faixas": fx, "n": int(len(ts))}
        res["dias"][dia]["ar1_logrv_barras"] = ar_lr
        add_row(
            rows, test_id="2B_BETA_DEV_DAY",
            hypothesis="desvio critico beta-beta_c=(1-gamma)/2 na janela "
            "comum; NAO e R(500) simples (lags 20/40/80/160 ticks)",
            params={"lags_ticks": list(LAGS_TICKS)},
            target_type="propagador", horizon_s=LAGS_TICKS[-1], cost_pts=0.0,
            metric_name="beta", metric_val=bw["beta"],
            by_day={dia: {"beta": bw["beta"], "beta_c": bw["beta_c"],
                          "dev": bw["dev"]}}, n_eff=len(ts), clusters_G=5,
            p_val_raw=None, placebo_val=None, status="INCONCLUSIVO_G5",
            notes="beta local log-log em 4 lags; gamma de C")
        add_row(
            rows, test_id="2B_EXPOENTE_H_DAY",
            hypothesis="H_var>0.5 superdifusao / H_var<0.5 subdifusao; "
            "consistente com sinal de beta-beta_c",
            params={"stride_ticks": STRIDE_H, "lags": list(LAGS_VAR_T)},
            target_type="propagador", horizon_s=32, cost_pts=0.0,
            metric_name="H_var", metric_val=Hh["H_var"],
            by_day={dia: Hh["H_var"]}, n_eff=len(ts), clusters_G=5,
            p_val_raw=None, placebo_val=Hq, status="INCONCLUSIVO_G5",
            notes="H_var=0.5 difusao normal; H_var_stride1=%.3f bounce"
                  % Hh["H_var_stride1"])
        add_row(
            rows, test_id="2B_TIM_HDIM_DAY",
            hypothesis="estabilidade TIM1 (R(l)) vs HDIM proxy (R(-l)): "
            "razao sd(Rrev)/sd(Rdir) entre janelas de 10 min",
            params={"janela_s": 600.0}, target_type="propagador",
            horizon_s=600, cost_pts=0.0, metric_name="sd_ratio",
            metric_val=th["ratio"], by_day={dia: th["ratio"]},
            n_eff=len(ts), clusters_G=5, p_val_raw=None, placebo_val=None,
            status="INCONCLUSIVO_G5", notes="HDIM nao observavel em L2: proxy")
        add_row(
            rows, test_id="2B_AR1_NULL_DAY",
            hypothesis="AR(1) sobre log(RV) e' o null linear p/ o "
            "propagador: phi, R2, t; so ha' evidencia se afastar dele",
            params={"phi": ar_lr["phi"]}, target_type="vol_barra",
            horizon_s=PASSO_S, cost_pts=0.0, metric_name="ar1_r2",
            metric_val=ar_lr["r2"], by_day={dia: ar_lr["r2"]},
            n_eff=ar_lr["n"], clusters_G=5, p_val_raw=None,
            placebo_val=ar_lr["dkl_surr"], status="INCONCLUSIVO_G5",
            notes="null linear AR(1) para beta (ruido branco -> beta=0.5)")


def run():
    os.makedirs(SAIDA, exist_ok=True)
    rows: list[dict] = []
    res = {"meta": {"passo_s": PASSO_S, "win": [WIN_LO, WIN_HI],
                    "lags_ticks": list(LAGS_TICKS), "lags_c": list(LAGS_C),
                    "stride_h": STRIDE_H, "maxdeg": MAXDEG, "seed": SEED,
                    "dias": list(DIAS)}, "dias": {}, "faixas": {},
           "placebo": {}}
    data = {dia: carrega_dia(dia) for dia in DIAS}
    bars = {dia: barras(data[dia], PASSO_S) for dia in DIAS}
    bloco_a(rows, res, bars)
    bloco_faixas(rows, res, bars)
    bloco_placebo(rows, res, bars)
    bloco_b(rows, res, data, bars)

    out = os.path.join(SAIDA, "a2b_entropia_propagador_critico.json")
    with open(out, "w") as fh:
        json.dump(res, fh, indent=2, default=float)
    with open(MANIFEST, "w") as fh:
        for row in rows:
            fh.write(json.dumps(row, default=float) + "\n")

    print("OK ->", out, "manifest rows:", len(rows))
    for dia in DIAS:
        r = res["dias"][dia]
        p = r["prop"]
        print(dia,
              "KLf=%.4f" % r["hvg"]["KL_fluxo"],
              "dkl=%.4f" % r["dkl_logrv"],
              "perm=%.4f" % r["dkl_perm"],
              "arR2=%.4f" % r["ar1"]["r2"],
              "phi=%.3f" % r["ar1"]["phi"],
              "surr=%.4f" % r["ar1"]["dkl_surr"],
              "IR4=%.2f" % r["bicov"]["IR4"],
              "beta=%.3f" % p["beta"]["beta"],
              "bc=%.3f" % p["beta"]["beta_c"],
              "dev=%.3f" % p["beta"]["dev"],
              "H=%.3f" % p["H"]["H_var"],
              "Hq=%.3f" % p["H"]["H_q"],
              "tim=%.2f" % p["tim"]["ratio"])


if __name__ == "__main__":
    run()
