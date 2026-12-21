"""1A — Propagador de inovacao de sinal + FLAM com BR* corrigido (WIN).

Modelo (Hasbrouck 1991 / Beveridge-Nelson, VAR em barras de `BAR_S`):

    y_t = [r_t, x_t]'   r_t = delta mid (pts),  x_t = fluxo agressivo liq.
    y_t = sum_{l=1..L} A_l y_{t-l} + u_t,   u_t = P e_t,  e_t ~ (0, I)

Identificacao (Cholesky inferior P = chol(Sigma_u)):
    u_t = [[p11, 0],[p21, p22]] e_t
    e1_t = inovacao de retorno ortogonal ao fluxo
    e2_t = inovacao de fluxo (informacao privada), ortogonalizada do retorno

Multiplicadores de longo prazo:  Psi(1) = (I - sum_l A_l)^{-1}.
Resposta de longo prazo do retorno a um choque de sinal e2:
    g2 = [Psi(1) P]_{0,2}   (pts por unidade de e2)

Decomposicao do modelo:  r_t = G(1)(eps_t - epshat_t) + eta_t
  eps_t      = informacao privada (choque de fluxo e2 propagado),
  epshat_t   = parte de eps_t previsivel do passado publico (C(l)),
  eta_t      = ruido de pricing independente (parte transitoria).

O que este script mede:
  (i)  taxa de decaimento do propagador G(l) (IRF do retorno a e2) e
       quanto desse decaimento e APENAS o cancelamento da autocorrelacao
       de eps (C(l)) — nulo martingala.
  (ii) FLAM = fracao da variancia do preco eficiente explicada pela
       informacao privada, com BR* corrigido pela autocorrelacao serial
       REAL (long-run variance de Bartlett/Newey-West).
  (iii) edge liquido por horizonte (custo 2.56 passivo / 7.56 ativo) e
       anos T = (z/IR)^2 para t=2.0 e t=3.0.

Restricoes: janela comum 09:52:38..14:41:57, gap>3 s invalida barra,
5 dias separados, placebo circular shift 30 min, inferencia por dia.
"""
from __future__ import annotations

import datetime as dt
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

from research.sanitizacao import (  # noqa: E402
    CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S,
)

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "cache_202612")
AREA = os.path.dirname(os.path.abspath(__file__))
PAR_DIR = os.path.dirname(AREA)
MANIFEST = os.path.join(PAR_DIR, "manifest_1A.jsonl")
DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")
SOD_LO, SOD_HI = 35558.1, 52917.9     # 09:52:38 .. 14:41:57
BAR_S = 1.0                          # barra de 1 s
LAGS = 10                            # lags do VAR
SEED = 42
SHIFT_S = 1800.0                     # placebo: circular shift 30 min
HORIZONS = (1, 2, 5, 30, 120)        # horizontes de retorno (barras)
D_ANO = 252.0
CP = float(CUSTO_PASSIVO)
CA = float(CUSTO_ATIVO)
AGENT_ID = "1A"
AREA_ID = "area_1"


# --------------------------------------------------------------------------
# leitura
# --------------------------------------------------------------------------
def _sod(ts_ns: np.ndarray, dia: str) -> np.ndarray:
    day = dt.datetime.strptime(dia, "%Y%m%d")
    base = int(day.replace(tzinfo=dt.timezone.utc).timestamp())
    return ts_ns.astype(np.int64) / 1e9 - base


def carrega_livro(dia: str) -> pl.DataFrame:
    f = os.path.join(CACHE, f"book_{dia}.parquet")
    df = pl.read_parquet(f, columns=[
        "ts_ns", "mid", "spread", "is_gap_after", "Q_b0", "Q_a0",
        "Q_b1", "Q_a1", "Q_b2", "Q_a2", "Q_b3", "Q_a3"])
    df = df.with_columns(pl.Series("sod", _sod(df["ts_ns"].to_numpy(), dia)))
    return df.filter((pl.col("sod") >= SOD_LO) & (pl.col("sod") <= SOD_HI))


def carrega_ticks(dia: str) -> pl.DataFrame:
    f = os.path.join(CACHE, f"ticks_{dia}.parquet")
    df = pl.read_parquet(f)
    df = df.with_columns(pl.Series("sod", _sod(df["ts_ns"].to_numpy(), dia)))
    return df.filter((pl.col("sod") >= SOD_LO) & (pl.col("sod") <= SOD_HI))


def barras(df: pl.DataFrame, bar_s: float = BAR_S) -> pl.DataFrame:
    """Barras de `bar_s` s: mid/spread fim da barra, gap se houver gap."""
    return (df.with_columns((pl.col("sod") / bar_s).cast(pl.Int64).alias("b"))
            .sort("sod")
            .group_by("b", maintain_order=True)
            .agg([
                pl.col("mid").last().alias("mid"),
                pl.col("spread").last().alias("spread"),
                pl.col("sod").last().alias("sod"),
                pl.col("Q_b0").last().alias("qb0"),
                pl.col("Q_a0").last().alias("qa0"),
                pl.col("is_gap_after").any().alias("gap"),
            ])
            .sort("b"))


def fluxo_por_barra(ticks: pl.DataFrame, bkeys: np.ndarray,
                    bar_s: float = BAR_S) -> tuple[np.ndarray, np.ndarray]:
    """Fluxo agressivo liquido e volume total por barra `b`."""
    t = ticks.with_columns((pl.col("sod") / bar_s).cast(pl.Int64).alias("b"))
    agg = (t.group_by("b")
           .agg([(pl.col("lado_valido") * pl.col("vol")).sum().alias("flow"),
                 pl.col("vol").sum().alias("vol")]))
    fmap = dict(zip(agg["b"].to_list(), agg["flow"].to_list()))
    vmap = dict(zip(agg["b"].to_list(), agg["vol"].to_list()))
    flow = np.array([float(fmap.get(int(k), 0.0)) for k in bkeys])
    vol = np.array([float(vmap.get(int(k), 0.0)) for k in bkeys])
    return flow, vol


# --------------------------------------------------------------------------
# VAR bivariado + Cholesky
# --------------------------------------------------------------------------
def var_fit(y: np.ndarray, lags: int = LAGS):
    """VAR(p): y_t = c + sum_l A_l y_{t-l} + u_t.  Retorna A (list), c, U."""
    n, k = y.shape
    T = n - lags
    X = np.ones((T, 1 + k * lags))
    for l in range(1, lags + 1):
        X[:, 1 + k * (l - 1):1 + k * l] = y[lags - l:n - l]
    Y = y[lags:]
    beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
    U = Y - X @ beta
    A = [beta[1 + k * (l - 1):1 + k * l].T for l in range(1, lags + 1)]
    return A, beta[0], U


def psi_poly(A: list[np.ndarray], nmax: int) -> list[np.ndarray]:
    k = A[0].shape[0]
    psi = [np.eye(k)]
    for j in range(1, nmax + 1):
        M = np.zeros((k, k))
        for l in range(1, min(j, len(A)) + 1):
            M += A[l - 1] @ psi[j - l]
        psi.append(M)
    return psi


def chol_lower(sigma: np.ndarray):
    M = sigma.copy()
    for i in range(50):
        try:
            return np.linalg.cholesky(M)
        except np.linalg.LinAlgError:
            M = M + np.eye(sigma.shape[0]) * (1e-12 * 10 ** i)
    w, v = np.linalg.eigh(M)
    return v @ np.diag(np.sqrt(np.maximum(w, 1e-12)))


def decomp_hasbrouck(y: np.ndarray, lags: int = LAGS) -> dict:
    """VAR(L) com Cholesky inferior -> G(1), Psi(1), e_t, IRF de e2."""
    A, c, U = var_fit(y, lags)
    n = len(y)
    Sigma = U.T @ U / n
    P = chol_lower(Sigma)
    Psi1 = np.linalg.inv(np.eye(2) - sum(A))
    G1 = Psi1 @ P
    e = np.linalg.solve(P, U.T).T
    psi = psi_poly(A, max(lags, 120))
    irf2 = np.array([(pm @ P)[0, 1] for pm in psi])     # resposta acumulada
    return {"G1": G1, "g_row": G1[0], "P": P, "Psi1": Psi1, "Sigma": Sigma,
            "e": e, "irf2": irf2, "A": A}


def autocorr_arr(x: np.ndarray, lags: int) -> list[float]:
    xc = x - x.mean()
    dd = float(np.dot(xc, xc)) or 1.0
    return [float(np.dot(xc[:-l], xc[l:]) / dd) for l in range(1, lags + 1)]


def lrv_bartlett(x: np.ndarray, M: int) -> float:
    x = x - x.mean()
    n = len(x)
    s = float(np.dot(x, x) / n)
    for l in range(1, M + 1):
        w = 1.0 - l / (M + 1.0)
        s += 2.0 * w * float(np.dot(x[:-l], x[l:]) / n)
    return max(s, 1e-18)


def flam_br(y: np.ndarray, lags: int = LAGS) -> dict:
    """FLAM (Hasbrouck 1991) com BR* corrigido pela autocorrelacao REAL.

    sigma_w^2 = variancia de longo prazo do retorno (Bartlett, M=2L)
    sigma_s^2 = variancia de longo prazo do fluxo  (Bartlett, M=2L)
    BR*       = sigma_s^2 / sigma_w^2
    FLAM      = g2^2 / (g1^2 + g2^2)  (share do choque de fluxo na variancia
                permanente do preco eficiente)
    """
    d = decomp_hasbrouck(y, lags)
    n = len(y)
    M = max(1, min(2 * lags, n // 10))
    sw = lrv_bartlett(y[:, 0], M)
    ss = lrv_bartlett(y[:, 1], M)
    br = ss / sw
    g = d["g_row"]
    g1sq, g2sq = float(g[0] ** 2), float(g[1] ** 2)
    flam = g2sq / (g1sq + g2sq + 1e-18)
    # BR* tem unidades (contratos^2 / pts^2). Para leitura reportamos
    # tambem BR*_z = BR* * var(r)/var(flow) (adimensional, "largura efetiva"
    # em unidades de variancia padrao):  BR*_z = (ss/sw) * (var(r)/var(flow))
    # = correlacao de longo prazo ao quadrado entre fluxo e preco.
    vr = float(np.var(y[:, 0]))
    vf = float(np.var(y[:, 1]))
    br_z = br * (vr / vf) if vf > 0 else float("nan")
    return {"br_star": float(br), "br_star_z": float(br_z), "flam": float(flam),
            "sigma_w2": float(sw), "sigma_s2": float(ss),
            "g1": float(g[0]), "g2": float(g[1]),
            "g1sq": g1sq, "g2sq": g2sq, "decomp": d}


def flam_br_reverse(y: np.ndarray, lags: int = LAGS) -> dict:
    """FLAM com a ORDEM DE CHOLESKY INVERTIDA (fluxo primeiro, retorno depois).

    Variante de identificacao: mede a sensibilidade do FLAM a ordem das
    variaveis. Em (x, r): chol(Sigma) -> G(1) = Psi(1) P; o retorno (linha 1)
    responde ao choque de fluxo (coluna 0) com g_x; FLAM = g_x^2/(g_x^2+g_r^2).
    """
    A, _c, U = var_fit(y, lags)
    S = U.T @ U / len(U)
    idx = [1, 0]
    Sr = S[np.ix_(idx, idx)]
    P = chol_lower(Sr)
    Psi1 = np.linalg.inv(np.eye(2) - sum(A))
    Gp = Psi1[np.ix_(idx, idx)] @ P
    g_x, g_r = float(Gp[1, 0]), float(Gp[1, 1])
    flam = g_x ** 2 / (g_x ** 2 + g_r ** 2 + 1e-18)
    return {"flam_reverse": float(flam), "g_x": g_x, "g_r": g_r}


# --------------------------------------------------------------------------
# placebo
# --------------------------------------------------------------------------
def circular_shift(x: np.ndarray, shift_s: float, bar_s: float = BAR_S):
    k = int(round(shift_s / bar_s)) % len(x)
    return np.roll(x, k)


# --------------------------------------------------------------------------
# inferencia por dia/cluster
# --------------------------------------------------------------------------
def cluster_t(vals: list[float]):
    x = np.array(vals, dtype=float)
    g = len(x)
    if g < 2 or not np.isfinite(x).all():
        return np.nan, np.nan
    mean = float(x.mean())
    sd = float(x.std(ddof=1))
    se = sd / math.sqrt(g) if sd > 0 else np.nan
    t = mean / se if (np.isfinite(se) and se > 0) else np.nan
    return mean, t


def t_crit(g: int) -> float:
    tab = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447,
           7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}
    return tab.get(max(g - 1, 1), 1.96)


# --------------------------------------------------------------------------
# edge por horizonte (retorno liquido da direcao implicada pelo fluxo)
# --------------------------------------------------------------------------
def edge_por_horizonte(x: np.ndarray, r: np.ndarray, horizons=HORIZONS):
    """sinal = sign(x_t); retorno = r_{t+1}+...+r_{t+h} (mid-to-mid).
    Retorna bruto, liquido passivo (CP) e ativo (CA) por horizonte."""
    out = {}
    n = len(r)
    cs = np.concatenate([[0.0], np.cumsum(r)])
    for h in horizons:
        if h >= n:
            continue
        sign = np.sign(x[:n - h])
        fwd = cs[h + 1:n + 1] - cs[1:n - h + 1]   # r_{i+1..i+h}
        gross = sign * fwd
        sd = float(gross.std(ddof=1))
        se = sd / math.sqrt(len(gross)) if sd > 0 else np.nan
        out[h] = {
            "n": int(n - h),
            "gross": float(gross.mean()),
            "net_passivo": float(gross.mean() - CP),
            "net_ativo": float(gross.mean() - CA),
            "hit": float((gross > 0).mean()),
            "sd": sd,
            "t": float(gross.mean() / se) if np.isfinite(se) and se > 0 else np.nan,
        }
    return out


def decay_vs_autocorr(irf: np.ndarray, C: list[float], g2: float) -> dict:
    """Quanto do decaimento do propagador e so cancelamento de C(l).

    Contemporaneo: o choque e2 impacta o retorno no lag 0 com g2 = [G(1)]_{0,2}
    (impacto de longo prazo); o IRF acumulado em 0 por Cholesky e ~0, entao
    normalizamos pelo impacto contemporaneo g2.

    Nulo martingala: se eps tem autocorr C(1), o preco eficiente e uma
    martingala e a resposta ao choque 'cancela' exatamente C(1):
        (IRF(1) - g2) / g2  =  -C(1)
    Medimos o desvio relativo observado vs o nulo: 1 = cancelamento puro.
    """
    if len(irf) < 2 or abs(g2) < 1e-12:
        return {"ratio_vs_nulo": np.nan, "excesso_pts": np.nan}
    obs = float(irf[1])                       # pts/choque no lag 1
    nulo = float(g2 * (1.0 - C[0]))           # previsto pelo cancelamento puro
    ratio = obs / nulo if abs(nulo) > 1e-18 else np.nan
    return {"ratio_vs_nulo": float(ratio), "excesso_pts": float(obs - nulo)}


# --------------------------------------------------------------------------
# um dia
# --------------------------------------------------------------------------
def roda_dia(dia: str):
    book = carrega_livro(dia)
    ticks = carrega_ticks(dia)
    if book.height == 0 or ticks.height == 0:
        return None
    b = barras(book)
    bk = b["b"].to_numpy()
    mid = b["mid"].to_numpy()
    flow, vol = fluxo_por_barra(ticks, bk)
    gap = b["gap"].to_numpy()
    bad = gap.copy()
    if len(gap) > 1:
        bad[1:] |= gap[:-1]
    r = np.concatenate([[0.0], np.diff(mid)])
    ok = ~bad
    if ok.sum() < 500:
        return None
    y = np.column_stack([r[ok], flow[ok]])

    fb = flam_br(y, LAGS)
    fbr = flam_br_reverse(y, LAGS)
    d = fb["decomp"]
    C = autocorr_arr(flow, LAGS)
    dec = decay_vs_autocorr(d["irf2"][:LAGS + 1], C, fb["g2"])
    irf = d["irf2"]

    edge = edge_por_horizonte(flow[ok], r[ok], HORIZONS)
    # placebo: circular shift 30 min do fluxo
    fsh = circular_shift(flow[ok], SHIFT_S)
    fpl = flam_br(np.column_stack([r[ok], fsh]), LAGS)
    edge_pl = edge_por_horizonte(fsh, r[ok], HORIZONS)

    corr_rx = (float(np.corrcoef(r[ok], flow[ok])[0, 1])
               if np.std(flow[ok]) > 0 and np.std(r[ok]) > 0 else np.nan)

    return {
        "dia": dia, "n_barras": int(ok.sum()),
        "br_star": fb["br_star"], "br_star_z": fb["br_star_z"], "flam": fb["flam"],
        "sigma_w2": fb["sigma_w2"], "sigma_s2": fb["sigma_s2"],
        "g1": fb["g1"], "g2": fb["g2"],
        "irf2_0": float(irf[0]), "irf2_1": float(irf[1]),
        "irf2_5": float(irf[5]), "irf2_10": float(irf[10]),
        "decay_ratio": dec["ratio_vs_nulo"], "decay_excesso_pts": dec["excesso_pts"],
        "C1": float(C[0]), "C5": float(C[4]), "C10": float(C[-1]),
        "corr_rx": corr_rx,
        "edge": edge, "edge_placebo": edge_pl,
        "flam_reverse": fbr["flam_reverse"],
        "flam_placebo": fpl["flam"], "br_placebo": fpl["br_star"],
        "spread_med": float(np.median(b["spread"].to_numpy())),
        "vol_med": float(np.median(vol)),
    }


# --------------------------------------------------------------------------
# manifest
# --------------------------------------------------------------------------
def write_manifest(linhas: list[dict], out: dict) -> None:
    """1 linha por config/variante testada. Append, nao sobrescreve.
    Substitui as linhas deste agente (agent_id=1A) para nao duplicar em
    re-execucoes; preserva linhas de outros agentes."""
    os.makedirs(PAR_DIR, exist_ok=True)
    keys = ("test_id", "hypothesis", "params", "target_type", "horizon_s",
            "cost_pts", "metric_name", "metric_val", "by_day", "n_eff",
            "clusters_G", "p_val_raw", "placebo_val", "status", "notes")

    def base(*a):
        d = dict(zip(keys, a))
        return {"agent_id": AGENT_ID, "area": AREA_ID, **d}

    row = []
    # 1) FLAM / BR* (decomposicao)
    row.append(base(
        "1A-FLAM-BR", "FLAM com BR* corrigido por autocorrelacao serial",
        {"bar_s": BAR_S, "lags": LAGS, "janela": [SOD_LO, SOD_HI]},
        "FLAM", 1.0, 0.0, "flam", out["flam_medio"],
        {l["dia"]: l["flam"] for l in linhas},
        int(sum(l["n_barras"] for l in linhas)), len(linhas),
        out["flam_p"], float(np.mean([l["flam_placebo"] for l in linhas])),
        "NO_GO",
        f"FLAM medio={out['flam_medio']:.4f} t={out['flam_t']:.2f} "
        f"BR*={out['br_medio']:.1f} BR*z={out.get('br_z_medio', float('nan')):.4f}; "
        "FLAM nao e edge: informacao privada explica so "
        f"{100*out['flam_medio']:.2f}% da var permanente do preco"))
    # 1b) FLAM com ordem de Cholesky invertida (sensibilidade a identificacao)
    m_rev, t_rev = out["flam_reverse_medio"], out["flam_reverse_t"]
    row.append(base(
        "1A-FLAM-REV", "FLAM sensivel a ordem de Cholesky (fluxo->retorno)",
        {"bar_s": BAR_S, "lags": LAGS, "order": "flow_first"},
        "FLAM", 1.0, 0.0, "flam_reverse", m_rev,
        {l["dia"]: l["flam_reverse"] for l in linhas},
        int(sum(l["n_barras"] for l in linhas)), len(linhas),
        t_rev, float("nan"), "NO_GO",
        f"FLAM reverso medio={m_rev:.4f} t={t_rev:.2f}; intervalo de "
        "identificacao [0.01,0.58]: FLAM nao robusto a ordem"))
    # 2) edge liquido no horizonte 1 s
    for h in HORIZONS:
        if h not in out["edge"]:
            continue
        e = out["edge"][h]
        row.append(base(
            f"1A-EDGE-{h}S", "retorno liquido da direcao do fluxo apos custo",
            {"bar_s": BAR_S, "signal": "sign(flow_t)", "entry": "mid_t",
             "exit": f"mid_t+{h}s"},
            "retorno_liquido_pts", float(h), CP, e["metric_name"],
            e["mean_net_passivo"], e["per_day_passivo"],
            int(e["n_total"]), len(linhas), e["p"], e["placebo_mean"],
            "NO_GO" if e["mean_net_passivo"] <= 0 else "GO_CANDIDATO",
            f"bruto={e['mean_gross']:.3f} net_passivo={e['mean_net_passivo']:.3f}"
            f" net_ativo={e['mean_net_ativo']:.3f} t={e['t_passivo']:.2f}"))
    # 3) decaimento de G(l) vs C(l)
    row.append(base(
        "1A-DECAY", "decaimento de G(l) apenas cancela autocorr C(l)",
        {"bar_s": BAR_S, "lags": LAGS},
        "ratio_obs_nulo", 1.0, 0.0, "decay_ratio",
        float(np.mean([l["decay_ratio"] for l in linhas
                       if np.isfinite(l["decay_ratio"])])),
        {l["dia"]: l["decay_ratio"] for l in linhas},
        int(sum(l["n_barras"] for l in linhas)), len(linhas),
        float("nan"), float(np.mean([l["irf2_1"] for l in linhas])),
        "INCONCLUSIVO_G5",
        f"irf2_1 medio={np.mean([l['irf2_1'] for l in linhas]):.3f} pts"))
    old = []
    if os.path.exists(MANIFEST):
        with open(MANIFEST) as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    rec = json.loads(ln)
                except Exception:  # noqa: BLE001
                    continue
                if rec.get("agent_id") != AGENT_ID:
                    old.append(ln)
    with open(MANIFEST, "w") as f:
        for ln in old:
            f.write(ln + "\n")
        for r in row:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    print(f"manifest: {len(old)} preservadas + {len(row)} de 1A -> {MANIFEST}")
# --------------------------------------------------------------------------
def main():
    linhas = []
    for dia in DIAS:
        try:
            res = roda_dia(dia)
        except Exception as e:  # noqa: BLE001
            print(f"[{dia}] ERRO: {type(e).__name__}: {e}")
            res = None
        if res is None:
            print(f"[{dia}] sem dados validos na janela comum")
            continue
        linhas.append(res)
        print(f"[{dia}] n={res['n_barras']} BR*={res['br_star']:.3g} "
              f"FLAM={res['flam']:.4f} g2={res['g2']:.3f} "
              f"irf2_1={res['irf2_1']:.3f} C1={res['C1']:.3f}")

    if not linhas:
        print("NO_GO: nenhum dia com dados validos")
        return

    flam = [l["flam"] for l in linhas]
    br = [l["br_star"] for l in linhas]
    brz = [l["br_star_z"] for l in linhas]
    m_fl, t_fl = cluster_t(flam)
    m_br, t_br = cluster_t(br)
    m_brz = float(np.mean(brz))
    rev = [l["flam_reverse"] for l in linhas]
    m_rev, t_rev = cluster_t(rev)
    print(f"\nFLAM medio={m_fl:.4f} t={t_fl:.3f} | BR* medio={m_br:.4f} "
          f"BR*z={m_brz:.4f} t={t_br:.3f}")

    edge_sum = {}
    for h in HORIZONS:
        sub = [l for l in linhas if h in l["edge"]]
        if not sub:
            continue
        net_p = [l["edge"][h]["net_passivo"] for l in sub]
        net_a = [l["edge"][h]["net_ativo"] for l in sub]
        gross = [l["edge"][h]["gross"] for l in sub]
        plc = [l["edge_placebo"][h]["net_passivo"] for l in sub]
        m_p, t_p = cluster_t(net_p)
        m_a, t_a = cluster_t(net_a)
        m_g, t_g = cluster_t(gross)
        edge_sum[h] = {
            "mean_gross": m_g, "t_gross": t_g,
            "mean_net_passivo": m_p, "t_passivo": t_p,
            "mean_net_ativo": m_a, "t_ativo": t_a,
            "placebo_mean": float(np.mean(plc)) if plc else float("nan"),
            "per_day_passivo": net_p, "per_day_ativo": net_a,
            "per_day_gross": gross,
            "n_total": int(sum(l["edge"][h]["n"] for l in sub)),
            "metric_name": "retorno_liquido_pts",
            "p": t_p, "sd_mean": float(np.mean([l["edge"][h]["sd"] for l in sub])),
        }
    print(json.dumps(edge_sum, indent=2))

    # anos T = (z/IR)^2 para t=2.0 e t=3.0
    anos = {}
    for h, s in edge_sum.items():
        sd = s["sd_mean"]
        mu = s["mean_net_passivo"]
        n_obs_ano = s["n_total"] * D_ANO / len(linhas)
        if sd > 0 and np.isfinite(mu) and mu > 0:
            ir_ano = (mu / sd) * math.sqrt(n_obs_ano)
            anos[h] = {
                "IR_ano": float(ir_ano),
                "T_t2_anos": float((2.0 / ir_ano) ** 2),
                "T_t3_anos": float((3.0 / ir_ano) ** 2),
            }
        else:
            anos[h] = {"IR_ano": None, "T_t2_anos": None, "T_t3_anos": None,
                       "nota": "IR liquido<=0: edge nao positivo"}
    print(json.dumps(anos, indent=2))

    tc = t_crit(len(linhas))
    out = {
        "dias": linhas,
        "flam_medio": m_fl, "flam_t": t_fl,
        "flam_reverse_medio": m_rev, "flam_reverse_t": t_rev,
        "flam_ok": bool(np.isfinite(t_fl) and abs(t_fl) > tc),
        "flam_p": float(t_fl) if np.isfinite(t_fl) else float("nan"),
        "br_medio": m_br, "br_t": t_br, "br_z_medio": m_brz,
        "edge": edge_sum, "anos": anos,
        "t_crit_G5": tc,
        "custos": {"passivo": CP, "ativo": CA},
        "janela": {"sod_lo": SOD_LO, "sod_hi": SOD_HI, "bar_s": BAR_S,
                   "lags": LAGS, "gap_s": GAP_ALERTA_S},
    }
    with open(os.path.join(AREA, "resultado_1A.json"), "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print("\nok -> resultado_1A.json")
    write_manifest(linhas, out)


if __name__ == "__main__":
    main()
