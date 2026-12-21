"""Area 8 (agente 8A) — Epistemologia e multiplos testes.

Biblioteca de deflacao / multiplos testes, VALIDADA em Monte Carlo. A regra
e': sob H0 (zero edge) nenhum procedimento pode rejeitar com frequencia
acima do nominal; sob H1 (edge plantado) deve ter poder.

Procedimentos implementados (formulas no relatorio_8A.md):

  1. DSR  (Bailey & Lopez de Prado 2014) com N trials, variancia dos
     Sharpes (E[V]), T, skew e curtose.
  2. MinBTL (Bailey & Lopez de Prado 2012) prospectivo: anos minimos de
     backtest para um SR observado nao ser so selecao de N trials.
  3. PBO via CSCV (Bailey, Borwein, Lopez de Prado & Zhu 2017):
     C(S, S/2) particoes exatas (S=16 -> 12.870), S compativel com o
     desenho do bloco (5 dias -> 5 blocos; blocos de h s -> S = floor(T/h)),
     mais a probabilidade P(R_{n*} < 0) (rank de teste negativo).
  4. Stationary Bootstrap (Politis & Romano 1994) com comprimento medio
     otimo (Politis & White 2004 / Patton, Politis & White 2009).
  5. HAC (Bartlett / Newey-West 1987) — variancia de longo prazo.
  6. Wild Cluster Bootstrap (WCB) de Cameron, Gelbach & Miller (2008) para
     G = 5 clusters (Rademacher, imposicao de H0, p bootstrap-t).
  7. White (2000) Reality Check; Hansen (2005) SPA; Romano & Wolf (2005)
     StepM; MCS (Hansen, Lunde & Nason 2011); Benjamini & Yekutieli (2001)
     BY-FDR.

Nada aqui le parquet de dados de mercado: o modulo e' puro numpy/stdlib.
Reutiliza (e refaz, de forma independente) `research.harness.deflacao`.
"""

from __future__ import annotations

import itertools
import math

import numpy as np

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
E1 = 0.5772156649015329  # Euler-Mascheroni
SQRT2 = 1.4142135623730951
Z_ALPHA05 = 1.6448536269514722  # Phi^{-1}(0.95) unilateral

_C_FACT = math.factorial

# Teto para a enumeracao exata das particoes CSCV (S=16 -> 12.870).
_MAX_PARTICOES_EXATAS = 20000


# ---------------------------------------------------------------------------
# Normal padrao (stdlib + numpy, sem scipy)
# ---------------------------------------------------------------------------
def norm_pdf(x):
    x = np.asarray(x, dtype=float)
    return np.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def norm_cdf(x):
    x = np.asarray(x, dtype=float)
    return 0.5 * (1.0 + np.vectorize(math.erf)(x / SQRT2))


def norm_ppf(p):
    """Phi^{-1}(p) por bisseccao sobre norm_cdf (p em (0,1))."""
    p = min(max(float(p), 1e-15), 1.0 - 1e-15)
    lo, hi = -12.0, 12.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if float(norm_cdf(mid)) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-13:
            break
    return 0.5 * (lo + hi)


def _axis01_cdf(z, grid):
    """Phi(z) por tabela: interpola em [0, 1] via exp(-z^2/2)."""
    z = np.asarray(z, dtype=float)
    return np.interp(z, grid, norm_cdf(grid))


def _tabela_normal():
    g = np.linspace(-10.0, 10.0, 40001)
    return g, norm_cdf(g)


_GRID_Z, _GRID_CDF = _tabela_normal()


def phi_tab(z):
    """Phi(z) rapido via tabela (erro < 1e-6)."""
    return _axis01_cdf(z, _GRID_Z)


# ---------------------------------------------------------------------------
# Momentos e Sharpe
# ---------------------------------------------------------------------------
def sharpe(r):
    """Sharpe por observacao: media / desvio (ddof=1)."""
    r = np.asarray(r, dtype=float)
    r = r[np.isfinite(r)]
    if r.size < 2:
        return float("nan")
    sd = float(r.std(ddof=1))
    if sd == 0.0:
        return 0.0
    return float(r.mean() / sd)


def skew_kurt(r):
    """Assimetria (g3) e curtose NAO-excesso (g4 - 3) da amostra do SR."""
    r = np.asarray(r, dtype=float)
    r = r[np.isfinite(r)]
    if r.size < 2:
        return float("nan"), float("nan")
    m = float(r.mean())
    sd = float(r.std(ddof=0))
    if sd == 0.0:
        return 0.0, 0.0
    z = (r - m) / sd
    g3 = float((z ** 3).mean())
    g4 = float((z ** 4).mean())
    return g3, g4 - 3.0


def var_do_sr(sr, g3, g4_ex):
    """Var(SR) de Mertens (2002) / Bailey-LdP:

        Var(SR) = (1 - g3*SR + (g4_ex + 2)/4 * SR^2) / T

    `g4_ex` e' a curtose de excesso (0 para gaussiana).
    """
    return max(1.0 - g3 * sr + (g4_ex + 2.0) / 4.0 * sr * sr, 1e-12)


def esperado_max_sr(n_trials, var_sr=1.0):
    """E[max_{n=1..N} SR_n] sob H0 — forma de Bailey & Lopez de Prado (2014, eq. 9).

        E[max] = (1-gamma) * Phi^{-1}(1 - 1/N)
                 + gamma * Phi^{-1}(1 - 1/(N*e))

    e' o maximo esperado de N Sharpes padronizados N(0,1) (T=1). Para T
    observacoes, E[max SR_T] = E[max]/sqrt(T) — escala usada em `min_btl`.
    `var_sr` (default 1.0) so multiplica por sqrt(var_sr) (usar 1.0 para
    a convencao padrao do harness).
    """
    n = max(int(n_trials), 1)
    if n == 1:
        return 0.0
    z1 = norm_ppf(1.0 - 1.0 / n)
    z2 = norm_ppf(1.0 - 1.0 / (n * math.e))
    return math.sqrt(max(float(var_sr), 0.0)) * ((1.0 - E1) * z1 + E1 * z2)


def n_eff_autovalor(M):
    """N efetivo de trials pela participacao (matriz de correlacao T x S).

    N_eff = (sum lambda)^2 / sum lambda^2  (numero de trial "independentes
    equivalentes" dado rho entre strategies).
    """
    M = np.asarray(M, dtype=float)
    if M.ndim != 2 or M.shape[1] < 2:
        n = M.shape[1] if M.ndim == 2 else 1
        return {"n_trials": int(n), "n_eff": float(n), "rho_medio": None,
                "rho_max": None}
    C = np.corrcoef(M.T)
    C = np.nan_to_num(C, nan=0.0)
    k = C.shape[0]
    iu = np.triu_indices(k, 1)
    rho = C[iu]
    lam = np.clip(np.linalg.eigvalsh(C), 0.0, None)
    n_eff = float((lam.sum() ** 2) / max((lam ** 2).sum(), 1e-12))
    return {"n_trials": k, "n_eff": n_eff,
            "rho_medio": float(rho.mean()) if rho.size else None,
            "rho_max": float(rho.max()) if rho.size else None}


# ---------------------------------------------------------------------------
# 1. DSR
# ---------------------------------------------------------------------------
def _dsr_critico(sr, T, sr0, g3, g4_ex, n_trials, n_obs, escala, var_sr):
    den = math.sqrt(var_do_sr(sr, g3, g4_ex))
    z = (sr - sr0) * math.sqrt(T - 1.0) / den
    return {"dsr": float(norm_cdf(z)), "sr": float(sr),
            "t_sr": float(sr * math.sqrt(T)), "sr0": float(sr0),
            "n_trials": int(n_trials), "n_obs": int(n_obs),
            "skew": float(g3), "kurt_ex": float(g4_ex),
            "z": float(z), "escala": escala, "var_sr": float(var_sr)}


def dsr(r, n_trials=1, var_sr=None, n_obs=None, escala="padrao"):
    """Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014).

    DSR = Phi( (SR_hat - SR0) * sqrt(T-1) /
               sqrt(1 - g3*SR_hat + (g4_ex+2)/4 * SR_hat^2) )

    Duas convencoes de escala para SR0:

    - `escala='padrao'` (default; IDENTICA a `research.harness.deflacao`):
        SR0 = E[max] = (1-gamma)Phi^{-1}(1-1/N) + gamma Phi^{-1}(1-1/(N e))
      e' a forma "Sharpe padronizado" (SR ~ N(0,1) por obs, T=1) da eq. 9
      de Bailey-LdP. O numerador fica (SR_hat - SR0)*sqrt(T-1), que
      equivale a studentizar o SR_hat (SR_hat*sqrt(T) vs SR0).
    - `escala='por_obs'`:
        SR0 = E[max] * sqrt(var_sr),  var_sr = variancia dos SRs por obs
      (a mesma estatistica re-escalada para a variancia REAL dos trials).

    Na formula, `den` usa a variancia de Mertens (2002) do SR_hat com
    skew e curtose amostrais: var = 1 - g3*SR + (g4_ex+2)/4*SR^2.

    r         : retornos por observacao da MELHOR configuracao.
    n_trials  : N (todos os trials); N_eff pode ir aqui se preferir.
    var_sr    : variancia dos SRs (por obs) sob H0; so em 'por_obs'.
    n_obs     : T efetivo (default len(r)).
    """
    r = np.asarray(r, dtype=float)
    r = r[np.isfinite(r)]
    T = int(n_obs) if n_obs is not None else int(r.size)
    if T < 3 or r.size < 3:
        return {"dsr": float("nan"), "sr": float("nan"), "t_sr": 0.0,
                "sr0": float("nan"), "n_trials": int(n_trials), "n_obs": T,
                "skew": float("nan"), "kurt_ex": float("nan"),
                "var_sr": float("nan"), "escala": escala}
    sr = sharpe(r)
    g3, g4 = skew_kurt(r)
    if var_sr is None:
        var_sr = 1.0 / max(T, 1)
    sr0 = esperado_max_sr(n_trials)
    if escala == "por_obs":
        sr0 = sr0 * math.sqrt(max(float(var_sr), 0.0))
    elif escala != "padrao":
        raise ValueError("escala deve ser 'padrao' ou 'por_obs'")
    return _dsr_critico(sr, T, sr0, g3, g4, n_trials, T, escala, var_sr)


def dsr_da_matriz(R, col=None, escala="padrao"):
    """DSR com N e variancia dos Sharpes estimados de uma matriz (T x S).

    - `col`: config escolhida (default: a de maior SR IS).
    - N = S; `var_sr` = variancia amostral dos SR das colunas (por obs,
      ddof=1) — reportada.
    - Devolve `dsr` (escala pedida), `dsr_neff` (N_eff por autovalores) e,
      quando escala='padrao', `dsr_por_obs` (mesma coisa na variancia real).
    """
    M = np.asarray(R, dtype=float)
    if M.ndim != 2:
        raise ValueError("R deve ser (T, S)")
    T, S = M.shape
    srs = np.array([sharpe(M[:, j]) for j in range(S)], dtype=float)
    ok = np.isfinite(srs)
    var = float(np.var(srs[ok], ddof=1)) if ok.sum() > 1 else 1.0 / T
    if col is None:
        col = int(np.nanargmax(srs)) if ok.any() else 0
    out = dsr(M[:, col], n_trials=S, var_sr=var, escala=escala)
    out["col_escolhida"] = int(col)
    out["sr_por_config"] = srs
    e = n_eff_autovalor(M)
    out["n_eff"] = e["n_eff"]
    out["rho_medio"] = e["rho_medio"]
    out["dsr_neff"] = dsr(M[:, col], n_trials=max(int(round(e["n_eff"])), 1),
                          var_sr=var, escala=escala)["dsr"]
    if escala == "padrao":
        out["dsr_por_obs"] = dsr(M[:, col], n_trials=S, var_sr=var,
                                 escala="por_obs")["dsr"]
    return out


# ---------------------------------------------------------------------------
# 2. MinBTL prospectivo
# ---------------------------------------------------------------------------
def min_btl(n_trials=1, sr_hat=None, skew=0.0, kurt_ex=0.0,
            obs_por_ano=252, alpha=0.05, var_sr=1.0, T=None):
    """MinBTL (Bailey & Lopez de Prado 2012) — PROSPECTIVO.

    "Quantos anos de backtest eu PRECISO para que um SR_hat observado nao
    seja atribuivel a selecao de N trials a nivel alpha?" (reportar em
    todo relatorio de candidato; nao e' 'quantos anos eu tive').

    `sr_hat` e' o SR POR OBSERVACAO da melhor config; `T_obs` e' o numero
    de observacoes que produziu esse SR_hat (T=252 -> ano). O `t_hat`
    implicito e' SR_hat*sqrt(T_obs); o limiar e' SR0(T_obs) = sqrt(E[max]^2
    / T_obs) ... na pratica:

        SR0_obs(T_obs) = E[max] / sqrt(T_obs)     (SR padronizado)
        T_min = var * (z_{1-alpha} / (SR_hat - SR0_obs))^2 + 1
        anos_min = T_min / obs_por_ano

    Se `T` (T_obs) nao e' dado, usa T_obs = obs_por_ano (um ano).
    Devolve `sr0_obs`, `t_min_obs` e `anos_min` (None se SR_hat <= SR0).

    Se `sr_hat` None: devolve `t_min` para um SR_hat de 1 desvio acima.
    """
    za = norm_ppf(1.0 - alpha)
    T_obs = float(T) if T is not None else float(obs_por_ano)
    sr0_pad = esperado_max_sr(n_trials) * math.sqrt(max(float(var_sr), 0.0))
    sr0_obs = sr0_pad / math.sqrt(T_obs)
    if sr_hat is None or not math.isfinite(float(sr_hat)):
        return {"sr0": float(sr0_obs), "sr0_padronizado": float(sr0_pad),
                "n_trials": int(n_trials), "T_obs": T_obs,
                "t_min_obs": None, "anos_min": None, "alpha": float(alpha),
                "nota": "informe sr_hat (Sharpe por observacao) para T_min"}
    sr = float(sr_hat)
    if sr <= sr0_obs:
        return {"sr0": float(sr0_obs), "sr0_padronizado": float(sr0_pad),
                "n_trials": int(n_trials), "T_obs": T_obs,
                "t_min_obs": None, "anos_min": None, "alpha": float(alpha),
                "nota": "SR_hat <= SR0_obs: nenhum T supera a selecao de N trials"}
    var = var_do_sr(sr, skew, kurt_ex)
    diff = max(sr - sr0_obs, 1e-12)
    t_min = float(var * (za / diff) ** 2 + 1.0)
    return {"sr0": float(sr0_obs), "sr0_padronizado": float(sr0_pad),
            "n_trials": int(n_trials), "T_obs": T_obs,
            "t_min_obs": t_min, "anos_min": t_min / float(obs_por_ano),
            "obs_por_ano": int(obs_por_ano), "alpha": float(alpha),
            "nota": "T_min = var*((z/(SR_obs-SR0_obs))^2)+1; anos=T_min/obs_por_ano"}


def min_btl_exigido(sr_hat, sr0, skew=0.0, kurt_ex=0.0, alpha=0.05):
    """T_min exclusivo do SR0 (para uso com SR0 calculado externamente)."""
    za = norm_ppf(1.0 - alpha)
    var = var_do_sr(sr_hat, skew, kurt_ex)
    diff = float(sr_hat) - float(sr0)
    if diff <= 0:
        return float("inf")
    return float(var * (za / diff) ** 2 + 1.0)


# ---------------------------------------------------------------------------
# 3. PBO / CSCV
# ---------------------------------------------------------------------------
def n_particoes_cscv(s=16):
    """C(s, s//2) — 12.870 para s=16 (NUNCA 12.780)."""
    if s % 2 != 0:
        return 0
    k = s // 2
    return _C_FACT(s) // (_C_FACT(k) ** 2)


def _sharpe_bloco(x):
    """Sharpe de um bloco (nan-safe), por obs."""
    mu = float(np.nanmean(x))
    sd = float(np.nanstd(x, ddof=1))
    if not math.isfinite(sd) or sd <= 0.0:
        return 0.0
    return mu / sd


def pbo_cscv(M, s_blocos=None, seed=0, max_particoes=None):
    """PBO via CSCV com particoes EXATAS C(S, S/2).

    Parametros
    ----------
    M : array (T, S) — T periodos (tempo), S configuracoes.
    s_blocos : numero de blocos contiguos. Se None, usa S. O CSCV classico
        pede S=16 -> C(16,8)=12.870. Para o desenho de 5 dias (5 blocos) o
        chamador passa `s_blocos=5` -> C(5,2)=10 particoes; para blocos de h
        segundos o chamador passa `s_blocos=T//h`.
    seed : inutil quando a enumeracao e' exata; mantido por API.
    max_particoes : se C(S,S/2) > max_particoes, usa amostragem aleatoria
        (reprodutivel com seed) em vez de enumerar (aviso no retorno).

    Devolve `pbo` = fracao de folds em que o rank OOS da config escolhida no
    treino fica <= S/2 (metade inferior = logit <= 0), `prob_rank_negativo`
    = fracao de folds com rank OOS < S/2 (R_{n*} < 0), `n_particoes`,
    `particoes_exatas`, e a curva IS vs OOS.
    """
    M = np.asarray(M, dtype=float)
    if M.ndim != 2:
        raise ValueError("M deve ser (T, S)")
    T, S = M.shape
    if S < 2:
        raise ValueError("M precisa de S >= 2 configuracoes")
    if s_blocos is None:
        s_blocos = S
    s_blocos = int(s_blocos)
    if s_blocos % 2 != 0:
        raise ValueError("s_blocos precisa ser par para C(S, S/2) do CSCV")
    if s_blocos > T:
        raise ValueError(f"s_blocos={s_blocos} > T={T}")
    if s_blocos % 2 != 0:
        raise ValueError("s_blocos precisa ser par")
    k = s_blocos // 2
    part = n_particoes_cscv(s_blocos)
    # blocos contiguos ~ T/s_blocos
    bordas = np.linspace(0, T, s_blocos + 1).astype(int)
    blocos = [np.arange(bordas[i], bordas[i + 1]) for i in range(s_blocos)]
    sh_b = np.zeros((s_blocos, S), dtype=float)
    for i in range(s_blocos):
        sub = M[blocos[i]]
        for j in range(S):
            sh_b[i, j] = _sharpe_bloco(sub[:, j])
    # combinacoes de k blocos de treino
    combos = list(itertools.combinations(range(s_blocos), k))
    exato = len(combos) <= (max_particoes or _MAX_PARTICOES_EXATAS)
    if not exato and max_particoes is not None:
        rng = np.random.default_rng(seed)
        sel = rng.choice(len(combos), size=max_particoes, replace=False)
        combos = [combos[i] for i in sorted(sel)]
    ranks = np.zeros(len(combos), dtype=float)
    n_is = np.zeros(len(combos), dtype=float)
    n_oos = np.zeros(len(combos), dtype=float)
    for idx, treino in enumerate(combos):
        m_in = np.zeros(s_blocos, dtype=bool)
        m_in[list(treino)] = True
        is_sh = sh_b[m_in].mean(axis=0)
        oos_sh = sh_b[~m_in].mean(axis=0)
        best = int(np.argmax(is_sh))
        rank_oos = int((oos_sh > oos_sh[best]).sum()) + 1  # 1 = melhor
        ranks[idx] = rank_oos
        n_is[idx] = is_sh[best]
        n_oos[idx] = oos_sh[best]
    # PBO = fracao de folds onde o escolhido no treino fica na metade
    # INFERIOR do ranking OOS (rank > S/2). Probabilidade de "shutdown"
    # OOS: o ganho IS nao se converte em ganho OOS.
    pbo = float((ranks > S / 2.0).mean())
    # P(R_{n*} < 0): o escolhido no treino tem RETORNO OOS NEGATIVO
    # (media OOS < 0) — a leitura mais literal de "probabilidade de o
    # escolhido perder dinheiro fora da amostra".
    prob_rank_neg = float((n_oos < 0.0).mean())
    return {"pbo": pbo, "prob_rank_negativo": prob_rank_neg,
            "n_particoes": int(len(combos)), "n_particoes_exatas": bool(exato),
            "n_blocos": s_blocos, "n_configs": S, "T": T,
            "sharpe_is_medio": float(n_is.mean()),
            "sharpe_oos_medio": float(n_oos.mean()),
            "curva_is": n_is, "curva_oos": n_oos, "ranks": ranks}


def pbo_diario(M, h_blocos=None, seed=0):
    """CSCV com blocos compatíveis com o desenho do bloco.

    - Se `h_blocos` e' dado, T e' cortado em `T // h_blocos` blocos
      (ex.: h=5 dias -> 5 blocos; h=60 minures -> S = floor(T/60)).
    - Se nao, usa S = 16 classico (12.870 particoes).

    So usa ainda um numero par de blocos (exigencia do CSCV). Se o numero
    resultante for impar, descarta o ultimo bloco.
    """
    M = np.asarray(M, dtype=float)
    T = M.shape[0]
    if h_blocos is None:
        s = 16
    else:
        s = int(T // max(int(h_blocos), 1))
    s = s - (s % 2)
    if s < 2:
        raise ValueError("T/h nao gera numero par de blocos >= 2")
    return pbo_cscv(M, s_blocos=s, seed=seed)


# ---------------------------------------------------------------------------
# 4. Stationary Bootstrap + comprimento otimo
# ---------------------------------------------------------------------------
def sb_comprimento_otimo(x, m_ratio=0.0):
    """Comprimento medio otimo do Stationary Bootstrap (Politis-White 2004).

    Formula (Politis & White 2004, "Automatic Block-Length Selection for
    the Bootstrap"; Patton, Politis & White 2009, §3):

        b_opt = ( 2 * G_hat^2 / D_hat )^{1/3} * T^{1/3}

    com
        G_hat = RAP(0) + 2 * sum_{k=1..m} l_m(k) RAP(k)   (long-run variance)
        D_hat = sum_{k=1..m} l_m(k) * k * |RAP(k)|         (gradiente)
        l_m(k) = 1{|k|/m <= 1}   (janela flat-top de Bartlett da literature)
        m = ceil(sqrt(T))  (default de Patton-Politis-White 2009 §4)

    Devolve b_opt em numero de observacoes (>= 1, capado em T).
    """
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    T = x.size
    if T < 8:
        return 1.0
    xc = x - x.mean()
    r0 = float((xc * xc).mean())
    if r0 <= 0.0:
        return 1.0
    m = max(int(math.ceil(math.sqrt(T))), 3)
    maxk = min(T - 1, m)
    rho = np.array([float((xc[k:] * xc[:-k]).mean())
                    for k in range(1, maxk + 1)])
    lm = np.clip(1.0 - np.arange(1, maxk + 1) / float(m), 0.0, 1.0)
    G = r0 + 2.0 * float(np.sum(lm * rho))
    D = float(np.sum(lm * np.arange(1, maxk + 1, dtype=float) * np.abs(rho)))
    if D <= 0.0:
        return max(1.0, float(m))
    b_opt = (2.0 * G ** 2 / D) ** (1.0 / 3.0) * (T ** (1.0 / 3.0))
    return float(np.clip(b_opt, 1.0, float(T)))


def stationary_bootstrap_indices(T, b_opt, n_boot=2000, seed=0):
    """Broadcast-blocks do SB: devolve (n_boot, T) de indices 0..T-1.

    Each block has start ~ U(0, T-1), length ~ Geometric(1/b_opt). Wraps
    circular (sobrevive a T finito). O mesmo indice pode repetir (o SB
    nao proibe — e' bootstrap, a reamostragem e' com reposicao).
    """
    T = int(T)
    b = max(float(b_opt), 1.0)
    p = min(1.0 / b, 1.0)
    rng = np.random.default_rng(seed)
    idx = np.empty((n_boot, T), dtype=np.int64)
    n_blocos_esperado = max(int(math.ceil(T / b)) + 3, 3)
    starts = rng.integers(0, T, size=(n_boot, n_blocos_esperado))
    lens = rng.geometric(p, size=(n_boot, n_blocos_esperado))
    for j in range(n_boot):
        out = []
        tot = 0
        k = 0
        while tot < T and k < n_blocos_esperado:
            L = int(lens[j, k])
            out.append((starts[j, k] + np.arange(L)) % T)
            tot += L
            k += 1
        if tot < T:
            # fallback: completa com um bloco do comeco (evita broadcast
            # mismatch em T muito menor que o esperado)
            out.append(np.arange(T - tot, dtype=np.int64) % T)
        idx[j] = np.concatenate(out)[:T]
    return idx


def sb_media_ic(x, b_opt=None, n_boot=2000, seed=0, alpha=0.05):
    """IC bootstrap da media via Stationary Bootstrap (Politis-Romano 1994)."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    T = x.size
    if T < 3:
        return {"mean": float(x.mean()) if T else float("nan"), "lo": float("nan"),
                "hi": float("nan"), "b_opt": float("nan"), "n_boot": 0}
    if b_opt is None:
        b_opt = sb_comprimento_otimo(x)
    idx = stationary_bootstrap_indices(T, b_opt, n_boot=n_boot, seed=seed)
    med = x[idx].mean(axis=1)
    return {"mean": float(x.mean()), "lo": float(np.quantile(med, alpha / 2.0)),
            "hi": float(np.quantile(med, 1.0 - alpha / 2.0)),
            "b_opt": float(b_opt), "n_boot": int(n_boot)}


def sb_t_ic(x, b_opt=None, n_boot=2000, seed=0, alpha=0.05):
    """Bootstrap do t (media/se) via SB (para inferencia de H0 media=0)."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    T = x.size
    if T < 3:
        return {"t": 0.0, "p": 1.0, "b_opt": float("nan"), "n_boot": 0}
    if b_opt is None:
        b_opt = sb_comprimento_otimo(x)
    n = float(T)
    mu = float(x.mean())
    se = float(x.std(ddof=1)) / math.sqrt(n)
    t_obs = mu / se if se > 0 else 0.0
    idx = stationary_bootstrap_indices(T, b_opt, n_boot=n_boot, seed=seed)
    xb = x[idx]
    mu_b = xb.mean(axis=1)
    se_b = xb.std(axis=1, ddof=1) / math.sqrt(n)
    se_b = np.where(se_b > 0, se_b, 1e-30)
    tb = (mu_b - mu) / se_b
    p = float((np.abs(tb) >= abs(t_obs)).mean())
    return {"t": float(t_obs), "p": min(1.0, p), "b_opt": float(b_opt),
            "n_boot": int(n_boot)}


# ---------------------------------------------------------------------------
# 5. HAC (Bartlett / Newey-West)
# ---------------------------------------------------------------------------
def hac_bartlett(x, lags=None, rule=None, nobs=None):
    """Variancia de longo prazo de HAC com kernel de Bartlett (Newey-West).

        S = g0 + 2 sum_{l=1..L} (1 - l/(L+1)) g_l,  g_l = mean_t (x_t-mu)(x_{t-l}-mu)

    Regras de L:
      - `lags` explicito -> L = lags
      - `rule='nw'` (default): L = floor(4 * (T/100)^(2/9))
      - `rule='t'`: L = floor(T^(1/3)) (regra de Newey-West classica)

    Devolve S (variancia de longo prazo), se = sqrt(S/T), t = mu/se, lags
    usados.
    """
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    T = x.size
    if T < 3:
        return {"mean": float(x.mean()) if T else float("nan"),
                "lrpv": float("nan"), "se": float("nan"), "t": 0.0,
                "lags": 0, "n_obs": T}
    n = int(nobs) if nobs is not None else T
    mu = float(x.mean())
    xc = x - mu
    if rule is None:
        rule = "nw"
    if lags is None:
        if rule == "t":
            L = int(math.floor(n ** (1.0 / 3.0)))
        elif rule == "nw":
            L = int(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)))
        else:
            L = 0
    else:
        L = int(lags)
    L = max(0, min(L, T - 1))
    S = float((xc * xc).mean())
    for l in range(1, L + 1):
        g = float((xc[l:] * xc[:-l]).mean())
        w = 1.0 - l / (L + 1.0)
        S += 2.0 * w * g
    S = max(S, 1e-30)
    se = math.sqrt(S / float(n))
    t = mu / se if se > 0 else 0.0
    return {"mean": mu, "lrpv": S, "se": se, "t": float(t), "lags": L,
            "n_obs": T}


# ---------------------------------------------------------------------------
# 6. Wild Cluster Bootstrap (G=5)
# ---------------------------------------------------------------------------
def _cluster_groups(dias):
    arr = np.asarray(dias)
    return [np.where(arr == k)[0] for k in np.unique(arr)]


def cluster_t(vals, dias):
    """Media pooled, SE por cluster de dia, t com G-1 g.l. (Liang-Zeger)."""
    from research.harness import util as hu
    return hu.cluster_t(vals, dias)


def cluster_te(vals, dias):
    """t por cluster sem usar o harness: SE = sqrt(sum_g w_g (m_g-mu)^2)/W * sqrt(G/(G-1))."""
    vals = np.asarray(vals, dtype=float)
    ok = np.isfinite(vals)
    vals = vals[ok]
    dias = np.asarray(dias)[ok]
    grp = _cluster_groups(dias)
    G = len(grp)
    n = vals.size
    mu = float(vals.mean()) if n else float("nan")
    if G < 2:
        return mu, 0.0, 0.0, G
    gm = np.array([vals[i].mean() for i in grp])
    w = np.array([i.size for i in grp], dtype=float)
    W = float(w.sum())
    se = math.sqrt(float(np.sum(w * (gm - mu) ** 2))) / math.sqrt(W) * math.sqrt(G / (G - 1.0))
    t = mu / se if se > 0 else 0.0
    return mu, se, float(t), G


def wcb(vals, dias, n_boot=2000, seed=0, tipo="rademacher"):
    """Wild Cluster Bootstrap (Cameron, Gelbach & Miller 2008), G=5.

    Hipoteses: H0: media=0 (nao ajustada). Passos:
      1. mu = media pooled; teste-estatistica t(cluster) = mu/se_cluster.
      2. Residuo sob H0: e_it = y_it (media 0), resto g_e = sum_i y_it / w_g.
      3. Bootstrap: y*_it = nu_g * e_g (nu_g = Rademacher +/-1, mesma
         realizacao para todos os i do cluster g).
      4. t*_b analogo; p_boot = (1 + #{|t*| >= |t|}) / (B+1).

    `tipo`: 'rademacher' (+/-1 equiprov.), 'webb' (6 pontos +-sqrt(1.5),
    +-1, +-sqrt(0.5), Pustejovsky-Webb 2017), 'mammen'.
    """
    vals = np.asarray(vals, dtype=float)
    ok = np.isfinite(vals)
    vals = vals[ok]
    dias = np.asarray(dias)[ok]
    grp = _cluster_groups(dias)
    G = len(grp)
    if G < 2:
        return {"p_wild": 1.0, "t_obs": 0.0, "G": G, "n_boot": 0,
                "aviso": "G<2"}
    mu, se, t_obs, _ = cluster_te(vals, dias)
    if not math.isfinite(se) or se <= 0.0:
        return {"p_wild": 1.0, "t_obs": float(t_obs), "G": G, "n_boot": 0,
                "aviso": "se_cluster<=0"}
    gm = np.array([vals[i].mean() for i in grp])
    w = np.array([i.size for i in grp], dtype=float)
    W = float(w.sum())
    rng = np.random.default_rng(seed)
    if tipo == "rademacher":
        nu = rng.choice(np.array([-1.0, 1.0]), size=(n_boot, G))
    elif tipo == "webb":
        pts = np.array([-math.sqrt(1.5), -1.0, -math.sqrt(0.5),
                        math.sqrt(0.5), 1.0, math.sqrt(1.5)])
        nu = rng.choice(pts, size=(n_boot, G))
    elif tipo == "mammen":
        a = (math.sqrt(5.0) + 1.0) / 2.0
        b = (math.sqrt(5.0) - 1.0) / 2.0
        vals_m = np.array([-a, -b, b, a])
        prob = np.array([(math.sqrt(5.0) + 1.0) / (2 * math.sqrt(5.0)),
                         (math.sqrt(5.0) - 1.0) / (2 * math.sqrt(5.0)),
                         (math.sqrt(5.0) - 1.0) / (2 * math.sqrt(5.0)),
                         (math.sqrt(5.0) + 1.0) / (2 * math.sqrt(5.0))])
        nu = rng.choice(vals_m, size=(n_boot, G), p=prob)
    else:
        raise ValueError(f"tipo desconhecido: {tipo}")
    # e_g = g_mean (residuo com media 0). y*_bvg = nu * g_mean
    # mu_b = sum w (nu gm)/W ; se_b = sqrt(sum w (nu gm - mu_b)^2)/sqrt(W)*sqrt(G/(G-1))
    mu_b = (nu * gm[None, :] * w[None, :]).sum(axis=1) / W
    dev = nu * gm[None, :] - mu_b[:, None]
    se_b = np.sqrt((dev ** 2 * w[None, :]).sum(axis=1)) / math.sqrt(W) * math.sqrt(G / (G - 1.0))
    with np.errstate(divide="ignore", invalid="ignore"):
        tb = np.where(se_b > 0, mu_b / se_b, 0.0)
    ge = int((np.abs(tb) >= abs(t_obs)).sum())
    return {"p_wild": float((ge + 1.0) / (n_boot + 1.0)), "t_obs": float(t_obs),
            "G": int(G), "n_boot": int(n_boot), "se_cluster": float(se),
            "tipo": tipo, "n_ge": ge}


def wcb_media(vals, dias, n_boot=2000, seed=0):
    """Alias amigavel para `wcb`."""
    return wcb(vals, dias, n_boot=n_boot, seed=seed)


# ---------------------------------------------------------------------------
# 7. Multiplos testes: White RC, Hansen SPA, Romano-Wolf StepM, MCS, BY-FDR
# ---------------------------------------------------------------------------
def _sharpe_cols(R):
    """Sharpe por coluna (por obs), nan-safe."""
    R = np.asarray(R, dtype=float)
    T, S = R.shape
    out = np.empty(S, dtype=float)
    for j in range(S):
        out[j] = sharpe(R[:, j])
    return out


def _studentized_stats(R, dias=None):
    """Estatistica t por configuracao: pooled cluster t se `dias` dado,
    senao t i.i.d. (media/se). Devolve (t, mu)."""
    R = np.asarray(R, dtype=float)
    T, S = R.shape
    mu = np.nanmean(R, axis=0)
    t = np.zeros(S, dtype=float)
    for j in range(S):
        x = R[:, j]
        ok = np.isfinite(x)
        if ok.sum() < 3:
            t[j] = 0.0
            continue
        if dias is None:
            sd = float(np.nanstd(x, ddof=1))
            t[j] = float(np.nanmean(x) / (sd / math.sqrt(ok.sum()))) if sd > 0 else 0.0
        else:
            _, _, tt, _ = cluster_te(x, dias)
            t[j] = tt
    return t, mu


def _bootstrap_tscore(R, t_obs, dias=None, n_boot=2000, seed=0, tipo="rademacher"):
    """Distribuicao bootstrap das t_j SOB H0 (centrado) — usada por RC/SPA/MCS.

    Sob H0 (E[mu_j]=0) a serie centrada e' x_t - mu_j. A reamostragem e':
      - `dias` dado: Wild Cluster Bootstrap por cluster (Rademacher): y*_g =
        nu_g * m_g onde m_g = media do cluster (bootstrap-0); reconstroi
        t*_b,j com a mesma SE cluster.
      - `dias` None: bootstrap i.i.d. de linhas da serie centrada.
    Devolve `T_b` (n_boot, S).
    """
    R = np.asarray(R, dtype=float)
    T, S = R.shape
    rng = np.random.default_rng(seed)
    if dias is None:
        X = R - np.nanmean(R, axis=0, keepdims=True)
        idx = rng.integers(0, T, size=(n_boot, T))
        Xb = X[idx]  # (B, T, S)
        mu_b = Xb.mean(axis=1)
        sd_b = Xb.std(axis=1, ddof=1) if T > 1 else np.zeros_like(mu_b)
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(sd_b > 0, mu_b / (sd_b / math.sqrt(T)), 0.0)
    arr = np.asarray(dias)
    grp = _cluster_groups(arr)
    G = len(grp)
    mu_c = np.array([[np.nanmean(R[i, j]) for j in range(S)] for i in grp])  # G x S
    w = np.array([i.size for i in grp], dtype=float)
    W = float(w.sum())
    nu = _wcb_idx(dias, n_boot, rng, tipo=tipo)  # (B, G)
    Yb = nu[:, :, None] * mu_c[None, :, :]  # (B, G, S)
    mu_b = (Yb * w[None, :, None]).sum(axis=1) / W
    dev = Yb - mu_b[:, None, :]
    se_b = (np.sqrt((dev ** 2 * w[None, :, None]).sum(axis=1)) /
            math.sqrt(W) * math.sqrt(G / (G - 1.0)))
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(se_b > 0, mu_b / se_b, 0.0)


def _scores(R, dias, tipo="cs"):
    """Scores por cluster para o bootstrap de multiplas estrategias.

    - dias=None -> cada linha e' um "cluster" (bootstrap sobre t).
    - dias dado -> soma por cluster dos desvios (y_it - mu_j) por config j.
    Devolve X (G x S) com colunas de scores centrados (linhas somam 0).
    """
    R = np.asarray(R, dtype=float)
    T, S = R.shape
    if dias is None:
        X = R - np.nanmean(R, axis=0, keepdims=True)
        return X
    arr = np.asarray(dias)
    grp = _cluster_groups(arr)
    G = len(grp)
    X = np.zeros((G, S), dtype=float)
    for g, idx in enumerate(grp):
        sub = R[idx]
        X[g] = np.nansum(sub - np.nanmean(R, axis=0, keepdims=True), axis=0)
    return X


def _t_from_scores(X):
    """t_j = sum_g X_gj / sqrt((T/G)*sum_g (X_gj - mean)^2) ... forma simples.

    Como os scores somam 0, a SE cluster e' sqrt(sum_g X_gj^2)/T com o
    fator G/(G-1). Aqui: para multiplicas estrategias usamos a versao
    studentizada padrao do RC/MCS:
        t_j = sqrt(T) * mu_j / sigma_j  ; sigma_j via ultima soma.
    Para o caso `dias=None`, `X` e' a serie centrada e recaicmos no t iid.
    """
    return X


def reality_check_white(R, n_boot=2000, seed=0, dias=None, tipo="rademacher"):
    """White (2000) Reality Check — H0: E[max_j mu_j] <= 0.

    Estatistica: t_hat = max_j t_j (t por config, pooled cluster se `dias`).
    Bootstrap de reamostragem (block bootstrap se `dias` dado):
      - sob H0 as series sao centradas (x - mu) para cada config;
      - reamostram-se blocos/clusters (ou linhas) e recomputa-se t*_j;
      - p = (1 + #{max_j t*_j >= t_hat}) / (B+1).
    """
    R = np.asarray(R, dtype=float)
    T, S = R.shape
    t, mu = _studentized_stats(R, dias)
    t_hat = float(np.nanmax(t)) if S else 0.0
    X = _scores(R, dias)
    if dias is None:
        Xb = _scores(R - np.nanmean(R, axis=0, keepdims=True), None)
    else:
        Xb = X
    rng = np.random.default_rng(seed)
    if dias is None:
        G = T
        idx = rng.integers(0, G, size=(n_boot, G))
    else:
        G = Xb.shape[0]
        idx = rng.integers(0, G, size=(n_boot, G))
    Xs = Xb[idx]  # (B, G, S)
    mu_b = Xs.mean(axis=1)
    sd_b = Xs.std(axis=1, ddof=1) if G > 1 else np.zeros_like(mu_b)
    with np.errstate(divide="ignore", invalid="ignore"):
        tb = np.where(sd_b > 0, mu_b / (sd_b / math.sqrt(G)), 0.0)
    tmax_b = tb.max(axis=1)
    p = float((1.0 + (tmax_b >= t_hat).sum()) / (n_boot + 1.0))
    return {"p_rc": p, "t_max": t_hat, "n_trials": int(S),
            "n_boot": int(n_boot), "t_por_config": t}


def _x_scores_resample(R, idx_rows):
    """Reamostragem: X[idx_rows] devolve matriz (B, n_rows, S)."""
    return R[idx_rows]


def _wcb_idx(dias, n_boot, rng, tipo="rademacher"):
    arr = np.asarray(dias)
    uniq = np.unique(arr)
    G = uniq.size
    if tipo == "rademacher":
        return rng.choice(np.array([-1.0, 1.0]), size=(n_boot, G))
    if tipo == "webb":
        pts = np.array([-math.sqrt(1.5), -1.0, -math.sqrt(0.5),
                        math.sqrt(0.5), 1.0, math.sqrt(1.5)])
        return rng.choice(pts, size=(n_boot, G))
    raise ValueError(tipo)


def _bootstrap_tscore(R, t_obs, dias=None, n_boot=2000, seed=0, tipo="rademacher"):
    """Distribuicao bootstrap das t_j sob H0 (centrado) — usada por RC/SPA/MCS.

    Devolve `T_b` (n_boot, S) com os t*_j.
    """
    R = np.asarray(R, dtype=float)
    T, S = R.shape
    rng = np.random.default_rng(seed)
    if dias is None:
        G = T
        idx = rng.integers(0, G, size=(n_boot, G))
        X = R - np.nanmean(R, axis=0, keepdims=True)
        # reamostra linhas (i.i.d.) -> cluster = linha
        model_a = None
        # usa bootstrap iid com WCB-alike
        w = rng.choice(np.array([-1.0, 1.0]), size=(n_boot, T))
        # t*: media ponderada / se ...
        # implementacao simples studentizada por linha reamostrada:
        Xb = X[idx]  # (B, T, S)
        mu_b = Xb.mean(axis=1)
        sd_b = Xb.std(axis=1, ddof=1) if T > 1 else np.zeros_like(mu_b)
        with np.errstate(divide="ignore", invalid="ignore"):
            tb = np.where(sd_b > 0, mu_b / (sd_b / math.sqrt(T)), 0.0)
        return tb
    # por cluster: Wild Cluster Bootstrap (bootstrap-t por cluster)
    arr = np.asarray(dias)
    grp = _cluster_groups(arr)
    G = len(grp)
    mu_c = np.array([[np.nanmean(R[i, j]) for j in range(S)] for i in grp])  # G x S
    w = np.array([i.size for i in grp], dtype=float)
    W = float(w.sum())
    nu = _wcb_idx(dias, n_boot, rng, tipo=tipo)  # (B, G)
    # y*_b,g,j = nu_bg * mu_gj  (bootstrap-0: residuo de cluster = media)
    Yb = nu[:, :, None] * mu_c[None, :, :]  # (B, G, S)
    mu_b = (Yb * w[None, :, None]).sum(axis=1) / W
    dev = Yb - mu_b[:, None, :]
    se_b = np.sqrt((dev ** 2 * w[None, :, None]).sum(axis=1)) / math.sqrt(W) * math.sqrt(G / (G - 1.0))
    with np.errstate(divide="ignore", invalid="ignore"):
        tb = np.where(se_b > 0, mu_b / se_b, 0.0)
    return tb


def hansen_spa(R, n_boot=2000, seed=0, dias=None, tipo="rademacher", gamma=0.5):
    """Hansen (2005) SPA — H0: max_j E[mu_j] <= 0.

    Estatistica studentizada: T_SPA = max_j t_j, com t_j a estatistica
    t (pooled cluster se `dias` dado; i.i.d. senao) de cada configuracao.

    Bootstrap sob H0 (centrado):
      t*_b,j = t_j - mean(t)  (distribuicao nula por config no bootstrap de
      scores). A versao "re-centrada para os LUCROS" de Hansen (2005) usa
      h_j = t_j - gamma * |t_j| (gamma > 0) — contracao para as configs
      que parecem ganhadoras:
        p_SPA = (1 + #{b: max_j (t*_b,j - gamma * |t_j|) >= T_SPA}) / (B+1)

    Ao contrario do RC (White), o SPA nao super-rejeita quando ha poucos
    trial vencedores pq a contracao `gamma` reduz as configs com t_j alto
    que seriam "sortudas". Lembre-se: sob H0 independente (G=5) o p nao e'
    exactamente uniforme (o bootstrap por cluster com G=5 e' grosseiro,
    resultado do problema de poucos clusters de Cameron-Gelbach-Miller).
    """
    R = np.asarray(R, dtype=float)
    T, S = R.shape
    t, mu = _studentized_stats(R, dias)
    t_hat = float(np.nanmax(t))
    tb = _bootstrap_tscore(R, t, dias=dias, n_boot=n_boot, seed=seed, tipo=tipo)
    # "recentering for the winners" (Hansen 2005): subtrai-se gamma*max(t_j,0)
    # so das configs com t_j > 0 (as que "parecem ganhadoras"). Usar |t_j| no
    # lugar de max(t_j,0) inflava o FP (0.15 em sim iid) — corrigido aqui.
    adj = gamma * np.maximum(t, 0.0)
    stat_b = (tb - adj[None, :]).max(axis=1)
    p = float((1.0 + (stat_b >= t_hat).sum()) / (n_boot + 1.0))
    return {"p_spa": p, "t_max": t_hat, "gamma": float(gamma),
            "n_trials": int(S), "n_boot": int(n_boot), "t_por_config": t}


def romano_wolf_stepm(R, n_boot=2000, seed=0, dias=None, alpha=0.05, tipo="rademacher"):
    """Romano & Wolf (2005) StepM — controla o FWER em multiplos testes.

    Passos:
      1. t_j (estatistica por config).
      2. Ordena por |t_j| decrescente.
      3. Para o teste mais significante: p_j = fracao de b em que
         max_j |t*_b,j| >= |t|. Se p > alpha, rejeita nada (STOP).
      4. Para o proximo: recalcula p usando max sobre o conjunto remanescente
         (menos os ja rejeitados); parar quando p > alpha.
    Devolve p-values ajustados (step-down) e o conjunto rejeitado.
    """
    R = np.asarray(R, dtype=float)
    T, S = R.shape
    t, _ = _studentized_stats(R, dias)
    tb = _bootstrap_tscore(R, t, dias=dias, n_boot=n_boot, seed=seed, tipo=tipo)
    abs_t = np.abs(t)
    order = np.argsort(-abs_t)
    p_adj = np.ones(S, dtype=float)
    at = abs_t[order]
    atb = np.abs(tb[:, order])
    # p_stepdown: para cada config i, usa max sobre o conjunto {i..S-1}
    for k in range(S):
        sub = atb[:, k:]
        max_b = sub.max(axis=1)
        p_k = float((1.0 + (max_b >= at[k]).sum()) / (n_boot + 1.0))
        p_adj[order[k]] = p_k
    # monotonicidade: p_adj deve ser nao-decrescente na ordem
    pm = np.maximum.accumulate(p_adj[order])
    p_adj[order] = pm
    rej = order[p_adj[order] <= alpha]
    return {"p_adj": p_adj, "t": t, "rejected": rej.tolist(),
            "n_rejected": int(len(rej)), "n_trials": int(S),
            "n_boot": int(n_boot), "alpha": float(alpha),
            "t_por_config": t}


def mcs(R, n_boot=2000, seed=0, dias=None, alpha=0.10, tipo="rademacher"):
    """Model Confidence Set (Hansen, Lunde & Nason 2011), T_R da t-max.

    Processo:
      - M = conjunto de todas as configs.
      - t_j = t da performance (media; positivo = melhor). Reporta
        t_max = max_j t_j e t_R = max_j |t_j - tbar|.
      - Bootstrap B: t*_b,j + t_j (centrado) -> p_j = fracao de max* >= t_j.
      - Elimina a config de menor t_j se p < alpha; repete ate todos >= alpha.
    Devolve conjunto sobrevivente (M*) e p-values.
    """
    R = np.asarray(R, dtype=float)
    T, S = R.shape
    t, _ = _studentized_stats(R, dias)
    tb = _bootstrap_tscore(R, t, dias=dias, n_boot=n_boot, seed=seed, tipo=tipo)
    alive = np.ones(S, dtype=bool)
    p_vals = np.zeros(S, dtype=float)
    t_all = t.copy()
    while alive.sum() > 0:
        idx = np.where(alive)[0]
        t_sel = t_all[idx]
        tb_sel = tb[:, idx]
        # t-max bootstrap: max_j (t*_b,j) centrado nos t_sel
        max_b = tb_sel.max(axis=1)
        for j in idx:
            p_vals[j] = float((1.0 + (max_b >= t_all[j]).sum()) / (n_boot + 1.0))
        if p_vals[idx].min() >= alpha:
            break
        # elimina o de menor t
        worst = idx[int(np.argmin(t_sel))]
        alive[worst] = False
    return {"M_star": np.where(alive)[0].tolist(), "p_vals": p_vals,
            "n_survive": int(alive.sum()), "n_trials": int(S),
            "n_boot": int(n_boot), "alpha": float(alpha)}


def by_fdr(pvals, q=0.05):
    """Benjamini & Yekutieli (2001) BY-FDR (dependencia arbitraria).

    Ordena p_(1)<=...<=p_(m); c(m) = sum_{i=1..m} 1/i. Rejeita H_(i) se
        p_(i) <= (i/m) * q / c(m).
    p-value ajustado (step-up): q_(i) = min_{k>=i} (m*c(m)/k) * p_(k),
    truncado em 1. Rejeita-se H_i se q_(i) <= q.
    """
    p = np.asarray(pvals, dtype=float)
    m = p.size
    if m == 0:
        return {"rejected": [], "q_adj": np.array([]), "m": 0, "c_m": 0.0,
                "rejected_count": 0}
    p = np.clip(p, 0.0, 1.0)
    c_m = float(np.sum(1.0 / np.arange(1, m + 1)))
    order = np.argsort(p)
    ps = p[order]
    ratios = (m * c_m / np.arange(1, m + 1, dtype=float)) * ps
    q_sorted = np.minimum.accumulate(ratios[::-1])[::-1]
    q_adj = np.empty(m, dtype=float)
    q_adj[order] = np.minimum(q_sorted, 1.0)
    rej_mask = q_adj <= q
    return {"rejected": np.where(rej_mask)[0].tolist(),
            "q_adj": q_adj, "m": int(m), "c_m": c_m,
            "rejected_count": int(rej_mask.sum())}


# ---------------------------------------------------------------------------
# 8. Validacao Monte Carlo (taxa de falso positivo sob H0)
# ---------------------------------------------------------------------------
def sim_normal(T=252, S=16, rho=0.0, seed=0, mu=None):
    """Matriz (T, S) de retornos normais com correlacao `rho` entre cols.

    H0: mu=0 em todas; H1: mu em `mu` (vetor de S).
    """
    rng = np.random.default_rng(seed)
    # comun factor para gerar correlacao equal
    Z = rng.standard_normal((T, S))
    if rho > 0:
        F = rng.standard_normal((T, 1))
        Z = math.sqrt(1.0 - rho) * Z + math.sqrt(rho) * F
    M = Z
    if mu is not None:
        M = M + np.asarray(mu, dtype=float)[None, :]
    return M


def sim_t_heavy(T=252, S=16, df=5, rho=0.0, seed=0):
    """Retornos t de Student (caudas pesadas) — skew 0, kurt > 3."""
    rng = np.random.default_rng(seed)
    Z = rng.standard_t(df, size=(T, S))
    if rho > 0:
        F = rng.standard_t(df, size=(T, 1))
        Z = math.sqrt(1.0 - rho) * Z + math.sqrt(rho) * F
    return Z


def sim_cluster(n_por_cluster=50, G=5, rho=0.0, seed=0, mu=0.0,
                efeito_cluster=0.0):
    """Retornos por cluster de dia: (G, n_por_cluster).

    `efeito_cluster` adiciona um choque comum (N(0, e^2)) por cluster —
    se grande, o SE cluster explota e o teste perde poder (viés de
    down-clustering se ignorado).
    """
    rng = np.random.default_rng(seed)
    Y = rng.standard_normal((G, n_por_cluster)) + mu
    if efeito_cluster > 0:
        Y = Y + rng.standard_normal((G, 1)) * efeito_cluster
    return Y


def mc_taxa_fp_dsr(n_rep=2000, T=252, S=16, rho=0.0, seed=0, heavy=False):
    """Taxa de falso positivo do DSR sob H0 (deve ser <= ~5%).

    Sob H0 com N=S trials, o DSR ajustado por N e variancia dos SRs
    rejeita (DSR >= 0.95) com a taxa nominal. A configuração "ingênua"
    (SR0=0 sem N) rejeita muito acima de 5% — e' a motivacao do DSR.
    """
    fp_dsr, fp_ing = 0, 0
    for i in range(n_rep):
        M = sim_t_heavy(T, S, seed=seed * 100000 + i) if heavy else sim_normal(T, S, rho=rho, seed=seed * 100000 + i)
        srs = _sharpe_cols(M)
        col = int(np.argmax(srs))
        out = dsr_da_matriz(M, col=col)
        if np.isfinite(out["dsr"]) and out["dsr"] >= 0.95:
            fp_dsr += 1
        if np.isfinite(out["sr"]) and out["sr"] * math.sqrt(T) >= Z_ALPHA05 * 2:
            fp_ing += 1
    return {"n_rep": n_rep, "fp_dsr": fp_dsr / n_rep, "fp_ingenuo": fp_ing / n_rep,
            "T": T, "S": S, "rho": rho, "heavy": heavy}


def mc_taxa_fp_dsr_mult(n_rep=2000, T=252, S=16, rho=0.0, seed=0,
                        heavy=False, alpha=0.05):
    """Taxa de FP do DSR quando se avalia TODAS as S configs e rejeita se
    qualquer uma passar (família de S testes). Deve ser <= 0.05 se o DSR
    deflaciona corretamente.
    """
    fp_any, fp_any_n = 0, 0
    for i in range(n_rep):
        M = sim_t_heavy(T, S, seed=seed * 100000 + i) if heavy else sim_normal(T, S, rho=rho, seed=seed * 100000 + i)
        srs = _sharpe_cols(M)
        out = dsr_da_matriz(M, col=int(np.argmax(srs)))
        if out["dsr"] >= 1.0 - alpha:
            fp_any += 1
        # naive: qualquer t >= 1.96
        if np.any(np.abs(srs) * math.sqrt(T) >= 1.96):
            fp_any_n += 1
    return {"n_rep": n_rep, "fp_dsr_any": fp_any / n_rep, "fp_naive_any": fp_any_n / n_rep,
            "T": T, "S": S, "rho": rho}


def mc_pbo(n_rep=200, T=252, S=16, rho=0.0, seed=0, skill=None):
    """Monte Carlo do PBO/CSCV: media e distribucao do PBO sob H0 e H1.

    `skill`: None -> H0; lista/float -> adiciona skill as colunas.
    """
    pbos = np.zeros(n_rep)
    for i in range(n_rep):
        mu = None
        if skill is not None:
            mu = np.full(S, 0.0)
            mu[0] = skill
        M = sim_normal(T, S, rho=rho, seed=seed * 100000 + i, mu=mu)
        out = pbo_cscv(M)
        pbos[i] = out["pbo"]
    return {"n_rep": n_rep, "pbo_mean": float(pbos.mean()),
            "pbo_sd": float(pbos.std(ddof=1)), "pbo_q05": float(np.quantile(pbos, 0.05)),
            "pbo_q95": float(np.quantile(pbos, 0.95)), "pbos": pbos}


def mc_hac_fp(n_rep=2000, T=500, rho=0.5, seed=0, lags=None):
    """Taxa de FP do HAC-Bartlett versus t i.i.d. sob autocorrelacao AR(1)."""
    fp_hac, fp_iid = 0, 0
    rng = np.random.default_rng(seed)
    for i in range(n_rep):
        e = rng.standard_normal(T)
        x = np.zeros(T)
        for t in range(1, T):
            x[t] = rho * x[t - 1] + e[t]
        out = hac_bartlett(x, lags=lags)
        if abs(out["t"]) >= 1.96 and out["se"] > 0:
            fp_hac += 1
        sd = x.std(ddof=1)
        ti = x.mean() / (sd / math.sqrt(T)) if sd > 0 else 0.0
        if abs(ti) >= 1.96:
            fp_iid += 1
    return {"n_rep": n_rep, "T": T, "rho": rho, "fp_hac": fp_hac / n_rep,
            "fp_iid": fp_iid / n_rep}


def mc_wcb_fp(n_rep=2000, G=5, n_por_cluster=50, seed=0, efeito_cluster=0.0,
              n_boot=999):
    """Taxa de FP do WCB (G=5) sob H0 com heterogeneidade de cluster."""
    fp_wcb, fp_cluster = 0, 0
    from research.harness import util as hu
    for i in range(n_rep):
        Y = sim_cluster(n_por_cluster, G, seed=seed * 100000 + i,
                        efeito_cluster=efeito_cluster)
        flat = Y.reshape(-1)
        dias = np.repeat(np.arange(G), n_por_cluster)
        out = wcb(flat, dias, n_boot=n_boot, seed=seed * 100000 + i)
        if out["p_wild"] <= 0.05:
            fp_wcb += 1
        ct = hu.cluster_t(flat, dias)
        p_t = hu.t_pvalor_bilateral(ct["t"], G - 1)
        if p_t <= 0.05:
            fp_cluster += 1
    return {"n_rep": n_rep, "G": G, "n_por_cluster": n_por_cluster,
            "fp_wcb": fp_wcb / n_rep, "fp_t_cluster": fp_cluster / n_rep,
            "n_boot": n_boot}


def mc_rc_spa_fp(n_rep=500, T=252, S=16, rho=0.0, seed=0, n_boot=999):
    """Taxa de FP do White RC e Hansen SPA sob H0 (S configs)."""
    fp_rc, fp_spa = 0, 0
    for i in range(n_rep):
        M = sim_normal(T, S, rho=rho, seed=seed * 100000 + i)
        o1 = reality_check_white(M, n_boot=n_boot, seed=seed * 100000 + i)
        o2 = hansen_spa(M, n_boot=n_boot, seed=seed * 100000 + i)
        if o1["p_rc"] <= 0.05:
            fp_rc += 1
        if o2["p_spa"] <= 0.05:
            fp_spa += 1
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho,
            "fp_rc": fp_rc / n_rep, "fp_spa": fp_spa / n_rep}


def mc_stepm_fp(n_rep=500, T=252, S=16, rho=0.0, seed=0, n_boot=999,
                alpha=0.05):
    """Taxa de FP do Romano-Wolf StepM (FWER) sob H0: any rejection."""
    fp, fp_naive = 0, 0
    for i in range(n_rep):
        M = sim_normal(T, S, rho=rho, seed=seed * 100000 + i)
        o = romano_wolf_stepm(M, n_boot=n_boot, seed=seed * 100000 + i,
                              alpha=alpha)
        if o["n_rejected"] > 0:
            fp += 1
        # naive: qualquer |t| >= 1.96
        t, _ = _studentized_stats(M, None)
        if np.any(np.abs(t) >= 1.96):
            fp_naive += 1
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho,
            "fp_stepm": fp / n_rep, "fp_naive": fp_naive / n_rep,
            "alpha": alpha}


def mc_by_fdr_fp(n_rep=500, T=252, S=16, rho=0.0, seed=0, q=0.05):
    """Taxa de FP do BY-FDR (falso positivo por teste) sob H0."""
    fp_tot = 0
    n_testes = 0
    for i in range(n_rep):
        M = sim_normal(T, S, rho=rho, seed=seed * 100000 + i)
        t, _ = _studentized_stats(M, None)
        p = 2.0 * (1.0 - norm_cdf(np.abs(t)))
        o = by_fdr(p, q=q)
        fp_tot += o["rejected_count"]
        n_testes += S
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho,
            "fp_por_teste": fp_tot / max(n_testes, 1), "q": q}


def mc_pbo_blocos(n_rep=200, T=252, S=16, rho=0.0, seed=0, s_blocos=5):
    """PBO com S compativel com o desenho (5 dias -> 5 blocos)."""
    pbos = np.zeros(n_rep)
    for i in range(n_rep):
        M = sim_normal(T, S, rho=rho, seed=seed * 100000 + i)
        out = pbo_cscv(M, s_blocos=s_blocos)
        pbos[i] = out["pbo"]
    return {"n_rep": n_rep, "s_blocos": s_blocos,
            "n_particoes": n_particoes_cscv(s_blocos),
            "pbo_mean": float(pbos.mean()),
            "pbo_sd": float(pbos.std(ddof=1))}


def mc_sb_fp(n_rep=500, T=500, rho=0.5, seed=0, n_boot=999):
    """FP do IC SOSB (t via SB) vs i.i.d. sob AR(1) com media 0."""
    fp_sb, fp_iid = 0, 0
    rng = np.random.default_rng(seed)
    for i in range(n_rep):
        e = rng.standard_normal(T)
        x = np.zeros(T)
        for t in range(1, T):
            x[t] = rho * x[t - 1] + e[t]
        o = sb_t_ic(x, n_boot=n_boot, seed=seed * 100000 + i)
        if o["p"] <= 0.05:
            fp_sb += 1
        sd = x.std(ddof=1)
        ti = x.mean() / (sd / math.sqrt(T)) if sd > 0 else 0.0
        if abs(ti) >= 1.96:
            fp_iid += 1
    return {"n_rep": n_rep, "T": T, "rho": rho, "fp_sb": fp_sb / n_rep,
            "fp_iid": fp_iid / n_rep}


# ---------------------------------------------------------------------------
# 9. Comparacao com research.harness.deflacao (validacao cruzada)
# ---------------------------------------------------------------------------
def checa_deflacao_harness(n_rep=50, T=252, S=16, seed=0):
    """Compara nossa PBO/DSR com `research.harness.deflacao`.

    Devolve max abs diff (deve ser ~0). Se o modulo do harness nao estiver
    importavel, devolve aviso.
    """
    try:
        from research.harness import deflacao as hd
    except Exception as exc:  # pragma: no cover
        return {"ok": False, "erro": repr(exc)}
    diffs = []
    for i in range(n_rep):
        M = sim_normal(T, S, seed=seed * 100000 + i)
        a = pbo_cscv(M)
        b = hd.pbo_cscv(M)
        diffs.append(abs(a["pbo"] - b["pbo"]))
        a2 = dsr(M[:, 0], n_trials=S)
        b2 = hd.dsr(M[:, 0], n_trials=S)
        diffs.append(abs(a2["dsr"] - b2["dsr"]))
    return {"ok": True, "n_rep": n_rep, "max_abs_diff": float(np.max(diffs)),
            "mean_abs_diff": float(np.mean(diffs))}


__all__ = [name for name in dir() if not name.startswith("_")]
