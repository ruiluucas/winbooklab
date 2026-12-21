from __future__ import annotations

"""Constantes e prontuario estatistico do harness (regua unica, Fase 1).

Custos da missao (NAO 2.56/7.56): CUSTO_PASSIVO = 2.5, CUSTO_ATIVO = 7.5.
Horizontes unicos: h in {5, 15, 30, 60} s.
Unidade de independencia: o pregao (cluster de dia, G-1 g.l.).
Purging + embargo: 300 s (o bloco de treino perde 300 s antes e 300 s
depois de cada bloco de teste, so dentro do mesmo dia).

Nada aqui importa de fora do pacote: so numpy/stdlib.
"""

import math
import os

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRIALS = os.path.join(RAIZ, "research", "trials")
TRIALS_GLOBAL = os.path.join(RAIZ, "research", "trials_global.csv")

# REGUA OFICIAL DE CUSTO (alinhada com research/sanitizacao.py): 2.56/7.56.
# A fase 1 usou 2.5/7.5 da missao; os dois sao aceitos (CUSTOS_VALIDOS) mas
# o oficial do proximo bloco e' 2.56/7.56. Use CUSTO_PASSIVO/CUSTO_ATIVO.
CUSTO_PASSIVO = 2.56
CUSTO_ATIVO = 7.56
CUSTOS_VALIDOS = (2.5, 2.56, 7.5, 7.56)
HORIZONTES = (5, 15, 30, 60)            # referencia (fase 1)
HORIZONTES_ESTENDIDOS = (180, 300, 900)  # bloco novo (pre-registro)
HORIZONTES_TODOS = HORIZONTES + HORIZONTES_ESTENDIDOS
EMBARGO_S = 300.0
PURGE_PADRAO_S = 300.0
N_DIAS = 5
MIN_EVENTOS = 30                        # < 30 ou <= 2 dias -> DADOS INSUFICIENTES

AGENTES = ("A", "B", "C", "D")
TRIALS_POR_AGENTE = 15

# Portoes (hypotheses.md)
P1_MIN_T = 2.0
P1_MIN_DIAS_POS = 3
DSR_REJEITA = 0.95
PBO_REJEITA = 0.30
CSCV_S = 16
CSCV_PARTICOES_ESPERADAS = 12870        # C(16, 8)
DSR_MIN_BTL = 5                         # n de trials sobre o qual Sh[~] e calculado

E1 = 0.5772156649015329                 # constante de Euler-Mascheroni
SQRT2 = 1.4142135623730951


# ---------------------------------------------------------------------------
# Contas base
# ---------------------------------------------------------------------------
def mean(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    return float(x.mean()) if len(x) else float("nan")


def mean_t(x):
    """(mean, t) em numpy puro (sem scipy); ddof=1."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n == 0:
        return float("nan"), 0.0
    mu = float(x.mean())
    if n < 2:
        return mu, 0.0
    sd = float(x.std(ddof=1))
    if sd == 0.0:
        return mu, 0.0
    return mu, mu / (sd / math.sqrt(n))


def _ranks(v):
    n = len(v)
    order = np.argsort(v, kind="mergesort")
    sv = v[order]
    out = np.empty(n, dtype=float)
    i = 0
    while i < n:
        j = i + 1
        while j < n and sv[j] == sv[i]:
            j += 1
        out[order[i:j]] = 0.5 * (i + j - 1) + 1.0
        i = j
    return out


def spearman(x, y):
    """IC Spearman (postos medios p/ empates; Pearson sobre postos)."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if len(x) < 3:
        return float("nan")
    rx = _ranks(x)
    ry = _ranks(y)
    rx = rx - rx.mean()
    ry = ry - ry.mean()
    d = math.sqrt(float((rx * rx).sum()) * float((ry * ry).sum()))
    if d == 0.0:
        return float("nan")
    return float((rx * ry).sum() / d)


def normal_cdf(z):
    """Phi(z) (std normal) em numpy/math puros."""
    z = np.atleast_1d(np.asarray(z, dtype=float))
    out = np.array([0.5 * (1.0 + math.erf(float(v) / SQRT2)) for v in z])
    return float(out[0]) if out.size == 1 else out


def _norm_pdf(z):
    return math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)


def t_pvalor_bilateral(t, df):
    """p bilateral de Student com df graus (serie/incomp. beta via math)."""
    if df <= 0 or not math.isfinite(t):
        return 1.0
    x = df / (df + t * t)
    return _inc_beta(df / 2.0, 0.5, x)


def _inc_beta(a, b, x):
    """Beta incompleta regularizada I_x(a,b) por fracao continuada."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    pref = math.exp(a * math.log(x) + b * math.log(1.0 - x) - lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        return pref * _betacf(a, b, x) / a
    return 1.0 - pref * _betacf(b, a, 1.0 - x) / b


def _betacf(a, b, x):
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    d = tiny if abs(d) < tiny else d
    d = 1.0 / d
    h = d
    for m in range(1, 200):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = tiny if abs(d) < tiny else d
        c = 1.0 + aa / c
        c = tiny if abs(c) < tiny else c
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = tiny if abs(d) < tiny else d
        c = 1.0 + aa / c
        c = tiny if abs(c) < tiny else c
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < 3e-14:
            break
    return h


# ---------------------------------------------------------------------------
# Cluster de dia: t com G-1 g.l. e Wild Cluster Bootstrap (G <= 20)
# ---------------------------------------------------------------------------
def _rotulos(dias):
    return sorted(set(np.asarray(dias).tolist()))


def cluster_t(vals, dias):
    """Media pooled, erro-padrao por cluster de dia e t com (G-1) g.l.

    `vals` (n,) e `dias` (n,) com rotulo do pregao.
    Erro-padrao: sqrt( sum_g w_g (m_g - mu)^2 ) / sqrt(W) * sqrt(G/(G-1)),
    com w_g = n_g, m_g = media do dia, W = sum n_g (Liang-Zeger com pesos).
    df = G - 1.
    """
    vals = np.asarray(vals, dtype=float)
    ok = np.isfinite(vals)
    vals = vals[ok]
    dias = np.asarray(dias)[ok]
    if len(vals) == 0:
        return {"mean": float("nan"), "se_cluster": float("nan"),
                "t": 0.0, "df": 0, "n_clusters": 0, "n_obs": 0, "por_dia": {}}
    rot = _rotulos(dias)
    G = len(rot)
    n = len(vals)
    mu = float(vals.mean())
    if G < 2:
        return {"mean": mu, "se_cluster": float("nan"), "t": 0.0,
                "df": max(G - 1, 0), "n_clusters": G, "n_obs": n,
                "por_dia": {str(k): int(vals[dias == k].size) for k in rot}}
    g_mean = np.array([vals[dias == k].mean() for k in rot], dtype=float)
    w = np.array([int((dias == k).sum()) for k in rot], dtype=float)
    W = float(w.sum())
    se = math.sqrt(float(np.sum(w * (g_mean - mu) ** 2))) / math.sqrt(W) * math.sqrt(G / (G - 1.0))
    t = mu / se if se > 0 else 0.0
    return {"mean": mu, "se_cluster": se, "t": float(t), "df": G - 1,
            "n_clusters": G, "n_obs": n,
            "por_dia": {str(k): int(w[i]) for i, k in enumerate(rot)}}


def wild_cluster_bootstrap(vals, dias, n_boot=2000, seed=12345):
    """Wild Cluster Bootstrap (Rademacher, bootstrap-0) para media 0.

    Use se G <= 20 (pre-registro). Devolve p bilateral e t observado.
    """
    vals = np.asarray(vals, dtype=float)
    ok = np.isfinite(vals)
    vals = vals[ok]
    dias = np.asarray(dias)[ok]
    base = cluster_t(vals, dias)
    G = base["n_clusters"]
    if G <= 1 or not math.isfinite(base["se_cluster"]) or base["se_cluster"] <= 0:
        return {"p_wild": 1.0, "n_boot": 0, "aviso": "G<2 ou se=0"}
    if G > 20:
        return {"p_wild": float("nan"), "n_boot": 0,
                "aviso": "G>20: nao aplicar WCB (usar t com G-1 g.l.)"}
    if base["se_cluster"] <= 0.0 and abs(base["mean"]) > 0.0:
        # variacao nula entre clusters: o bootstrap-0 degenera (t*=0/0).
        # Nesse caso o t e' infinito e o p e' 1/(n_boot+1) nao e' valido;
        # devolve-se p_wild = 0.0 apenas se ha' signficancia por t
        # (G-1 g.l.), marcando o aviso.
        p = util.t_pvalor_bilateral(base["t"], G - 1)
        if abs(base["t"]) > 50.0:
            return {"p_wild": 0.0, "n_boot": n_boot, "t_obs": float(base["t"]),
                    "G": int(G), "aviso": "variancia entre clusters nula; WCB degenerado"}
        return {"p_wild": float(p), "n_boot": 0, "t_obs": float(base["t"]),
                "G": int(G), "aviso": "variancia entre clusters nula"}
    rot = _rotulos(dias)
    idx = [np.where(dias == k)[0] for k in rot]
    g_means = np.array([vals[i].mean() for i in idx], dtype=float)
    w = np.array([i.size for i in idx], dtype=float)
    W = float(w.sum())
    t_obs = abs(base["t"])
    rng = np.random.default_rng(seed)
    ge = 0
    for _ in range(n_boot):
        s = rng.choice(np.array([-1.0, 1.0]), size=G)
        v = s * g_means        # bootstrap-0: residuo por cluster com media zero
        mu_b = float((v * w).sum() / W)
        se_b = math.sqrt(float(np.sum(w * (v - mu_b) ** 2))) / math.sqrt(W) * math.sqrt(G / (G - 1.0))
        if se_b > 0 and abs(mu_b / se_b) >= t_obs:
            ge += 1
    return {"p_wild": (ge + 1.0) / (n_boot + 1.0), "n_boot": n_boot,
            "t_obs": float(base["t"]), "G": int(G)}


# ---------------------------------------------------------------------------
# LODO, purga e embargo
# ---------------------------------------------------------------------------
def lodo_folds(dias_vetor):
    """Lista de (dia_teste, mascara_treino) na ordem dos dias unicos.

    Com < 2 dias ha um fold unico 'todos' sem treino (mascara falsa).
    """
    dias = np.asarray(dias_vetor)
    rot = _rotulos(dias)
    if len(rot) < 2:
        return [("todos", np.zeros(len(dias), dtype=bool))]
    return [(k, dias != k) for k in rot]


def mascara_purga(t_treino, t_teste_min, purge_s=PURGE_PADRAO_S):
    """True para eventos de treino fora da purga antes de t_teste_min."""
    return np.asarray(t_treino, dtype=float) <= (float(t_teste_min) - purge_s)


def mascara_embargo(t_treino, t_teste_max, embargo_s=EMBARGO_S):
    """True para eventos de treino fora do embargo apos t_teste_max."""
    return np.asarray(t_treino, dtype=float) >= (float(t_teste_max) + embargo_s)


def mascara_treino_limpa(t_treino, dia_treino, dia_teste, t_teste_min, t_teste_max,
                         purge_s=PURGE_PADRAO_S, embargo_s=EMBARGO_S):
    """False para qualquer evento de treino a < purge_s ou > embargo_s do teste.

    Aplicado a todos os dias: so os dias iguais ao dia de teste tem
    eventos dentro de purga/embargo; os outros dias passam inteiros.
    """
    t_treino = np.asarray(t_treino, dtype=float)
    dia_treino = np.asarray(dia_treino)
    dia_teste = np.asarray(dia_teste)
    ok = np.ones(len(t_treino), dtype=bool)
    mesmo = dia_treino == dia_teste
    if np.any(mesmo):
        ok &= ~(mesmo & ~mascara_purga(t_treino, t_teste_min, purge_s))
        ok &= ~(mesmo & ~mascara_embargo(t_treino, t_teste_max, embargo_s))
    return ok


def janela_valida(t0, t1, h):
    """True se [t0, t1+h] nao atravessa lacuna > 3 s de sessao."""
    dt = np.asarray(t1, dtype=float) - np.asarray(t0, dtype=float)
    return (dt <= 3.0 + 1e-9) & (np.asarray(h, dtype=float) >= 0)
