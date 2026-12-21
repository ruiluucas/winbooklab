from __future__ import annotations

"""P4 — deflacao: DSR (Deflated Sharpe Ratio), MinBTL e PBO/CSCV.

Referencias:
  - Bailey & Lopez de Prado (2014), "The Deflated Sharpe Ratio".
  - Bailey, Borwein, Lopez de Prado & Zhu (2017), "The Probability of
    Backtest Overfitting" (CSCV: S=16, 12.870 particoes C(16,8)).
  - Bailey & Lopez de Prado (2012), "The Sharpe Ratio Efficient Frontier"
    (MinBTL = Minimum Backtest Length).

DSR (pre-registro: DSR < 0,95 rejeita):
  DSR = Phi( (SR_hat - SR0) * sqrt(T-1) /
             sqrt(1 - g3*SR_hat + (g4-1)/4 * SR_hat^2) )
  SR0 = E[max_{n=1..N} SR_n] = (1-gamma)*Phi^{-1}(1-1/N) +
        gamma*Phi^{-1}(1-1/(N*e))  (Sh[~] de N trials independentes)
  onde SR_hat e o Sharpe nao anualizado (por observacao), T o n de
  observacoes, g3 a assimetria e g4 a curtose (nao-excesso) dos retornos.
  O N global (todos os agentes) e o TOTAL de trials.

MinBTL: numero minimo de anos (T em obs/horas) para o DSR/N de trials
nao ser ruido; reportado para o N global e para N=1 (limite).

PBO/CSCV (S=16): exige uma matriz M (T x S) de retornos por configuracao.
  Particiona T em S blocos contiguos, combina C(S, S/2) = 12.870 folds:
  no treino escolhe-se a config com maior Sharpe; no teste mede-se o
  rank relativo; PBO = fracao de folds com rank de teste <= S/2
  (logit <= 0). Devolve PBO, o n de particoes efetivamente percorridas
  (tem de ser 12.870) e a curva de Sharpe IS vs OOS.

Quando nao ha matriz de trials (S<16 configuracoes), PBO devolve
`PBO=None` e `aviso='CSCV exige S=16 configuracoes (matriz T x 16)'`.
"""

import itertools
import math

import numpy as np

from . import util

_C_FACT = math.factorial


def n_particoes_cscv(s=util.CSCV_S):
    """C(s, s/2): 12.870 para s=16."""
    k = s // 2
    return _C_FACT(s) // (_C_FACT(k) ** 2) if s % 2 == 0 else None


def sh_esperado_max(n_trials):
    """E[max SR] de `n_trials` Sharps iid std normal (Sh[~], Bailey-LdP)."""
    n = max(int(n_trials), 1)
    if n == 1:
        return 0.0
    z1 = _norm_ppf(1.0 - 1.0 / n)
    z2 = _norm_ppf(1.0 - 1.0 / (n * math.e))
    return (1.0 - util.E1) * z1 + util.E1 * z2


def _norm_ppf(p):
    """Phi^{-1}(p) por bissecao sobre normal_cdf (stdlib)."""
    p = min(max(float(p), 1e-12), 1.0 - 1e-12)
    lo, hi = -10.0, 10.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if float(util.normal_cdf(mid)) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    return 0.5 * (lo + hi)


def sharpe(resid):
    """Sharpe nao anualizado (media/desvio ddof=1) de uma serie de retornos."""
    r = np.asarray(resid, dtype=float)
    r = r[np.isfinite(r)]
    if len(r) < 2:
        return float("nan")
    sd = float(r.std(ddof=1))
    if sd == 0.0:
        return 0.0
    return float(r.mean() / sd)


def _skew_kurt(r):
    r = np.asarray(r, dtype=float)
    r = r[np.isfinite(r)]
    m = r.mean()
    sd = r.std(ddof=0)
    if sd == 0.0:
        return 0.0, 3.0
    z = (r - m) / sd
    g3 = float((z ** 3).mean())
    g4 = float((z ** 4).mean())   # curtose (nao-excesso = g4 - 3)
    return g3, g4


def n_eff_por_correlacao(matriz, n_trials=None):
    """N efetivo de trials via correlacao entre eles (Bailey-LdP, 2014 §3).

    `matriz`: (T x K) retornos por trial (colunas). Se a correlacao media
    entre trials for rho, N_eff = N / (1 + (N-1)*rho_max_aprox) ou, na
    forma classica, o numero de trials "independentes equivalentes" pelo
    autovalor dominante: N_eff = (sum lambda)^2 / sum lambda^2 da matriz
    de correlacao (participacao efetiva). Devolve dict com N, N_eff, rho
    medio e maximo; se a matriz nao serve (K<2), devolve N_eff = N.
    """
    M = np.asarray(matriz, dtype=float)
    if M.ndim != 2 or M.shape[1] < 2:
        n = int(n_trials) if n_trials is not None else (M.shape[1] if M.ndim == 2 else 1)
        return {"n_trials": n, "n_eff": float(n), "rho_medio": None, "rho_max": None}
    C = np.corrcoef(M.T)
    C = np.nan_to_num(C, nan=0.0)
    k = C.shape[0]
    iu = np.triu_indices(k, 1)
    rho = C[iu]
    lam = np.linalg.eigvalsh(C)
    lam = np.clip(lam, 0.0, None)
    n_eff = float((lam.sum() ** 2) / max((lam ** 2).sum(), 1e-12))
    return {"n_trials": k, "n_eff": n_eff,
            "rho_medio": float(rho.mean()) if len(rho) else None,
            "rho_max": float(rho.max()) if len(rho) else None}


def dsr(ret, n_trials=1, retorno_anual=None, n_eff=None):
    """Deflated Sharpe Ratio (probabilidade).

    `ret` e a serie de retornos (por observacao) da MELHOR configuracao;
    `n_trials` o N global (todos os agentes). Devolve dict com
    dsr (0..1), sr (Sharpe por obs), t_sr, sr0, n_trials, n_obs, skew, kurt.
    """
    r = np.asarray(ret, dtype=float)
    r = r[np.isfinite(r)]
    T = len(r)
    if T < 3:
        return {"dsr": float("nan"), "sr": float("nan"), "t_sr": 0.0,
                "sr0": sh_esperado_max(n_trials), "n_trials": int(n_trials),
                "n_obs": T, "skew": float("nan"), "kurt": float("nan")}
    sr = sharpe(r)
    g3, g4 = _skew_kurt(r)
    # ESCALA: `sr` e' Sharpe por observacao (media/sd, ddof=1); o SR0 de
    # `sh_esperado_max` esta em unidades de Sharpe de trials iid com
    # variancia 1 (por observacao) — mesma base temporal do `sr` quando T e'
    # o numero de observacoes INDEPENDENTES. Se as obs sao sobrepostas
    # (n=65k com h=15 s), a unidade de independencia e' o pregao/episodio:
    # o chamador deve passar `ret` por episodio independente (ou `n_eff`).
    n_used = int(n_eff) if n_eff is not None else int(n_trials)
    sr0 = sh_esperado_max(n_used)
    den = math.sqrt(max(1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr * sr, 1e-12))
    z = (sr - sr0) * math.sqrt(T - 1.0) / den
    dsr_val = float(util.normal_cdf(z))
    return {"dsr": dsr_val, "sr": sr, "t_sr": sr * math.sqrt(T),
            "sr0": sr0, "n_trials": int(n_trials), "n_eff": n_used,
            "n_obs": T, "skew": g3, "kurt": g4, "retorno_anual": retorno_anual}


def min_btl(n_trials=1, sr_hat=None, skew=0.0, kurt=3.0, obs_por_ano=252):
    """MinBTL: anos minimos para um Sharpe observado nao ser so selecao.

    Bailey & Lopez de Prado (2012): E[max_SR_N] ~ (1-gamma)Z(1-1/N) +
    gamma Z(1-1/N e). Para o N global devolve o numero minimo de anos
    (T/252) em que SR_hat = sqrt(var * ...) ; aqui reporta o limiar de
    ruido e o T minimo para o IC observado: T_min = (1 + ...)*(z_a/SR)^2.
    Devolve dict com sr0 (esperado max sob H0), anos_limite (T=1 ano),
    t_necessario e anos_min_para_sr (se sr_hat dado).
    """
    sr0 = sh_esperado_max(n_trials)
    t_min = None
    if sr_hat is not None and math.isfinite(sr_hat) and sr_hat > 0:
        var = 1.0 - skew * sr_hat + (kurt - 1.0) / 4.0 * sr_hat * sr_hat
        z_a = 1.6448536269514722   # one-sided 5%
        # T_min tal que (sr_hat - sr0) * sqrt(T-1) / sqrt(var) >= z_a
        need = max(z_a / max(sr_hat - sr0, 1e-12), 0.0)
        t_min = float(var * need ** 2 + 1.0)
        if sr_hat <= sr0:
            t_min = None
            nota = "sr_hat <= Sh[~]: nenhum T supera o ruido de selecao N"
        else:
            nota = "T_min = var*((z_a/(sr_hat-Sh[~]))^2)+1; anos = T_min/obs_por_ano"
    else:
        nota = "informe sr_hat para T_min"
    return {"sr0": sr0, "n_trials": int(n_trials),
            "anos_min": (float(t_min) / obs_por_ano) if t_min is not None else None,
            "t_min_obs": t_min, "obs_por_ano": int(obs_por_ano),
            "nota": nota}


def pbo_cscv(M, seed=0):
    """PBO / CSCV com S=16 (12.870 particoes), sem reposicao de blocos.

    `M`: array (T, S) de retornos por configuracao (S configuracoes;
    cada coluna uma estrategia, linhas o tempo em ordem cronologica).
    Devolve PBO (fracao de folds com rank OOS <= S/2), n_particoes,
    shutdown. O particionamento e o combinatorio C(S, S/2) sobre a
    escolha dos S/2 blocos de treino; cada bloco e contiguo no tempo.
    """
    M = np.asarray(M, dtype=float)
    if M.ndim != 2:
        raise ValueError("M deve ser (T, S)")
    T, S = M.shape
    if S != util.CSCV_S or S % 2 != 0:
        raise ValueError(f"CSCV exige S={util.CSCV_S} configuracoes, recebeu {S}")
    if T < S:
        raise ValueError(f"CSCV exige T >= S (T={T}, S={S})")
    # blocos contiguos de tamanho ~T/S; parte o excesso no fim
    bordas = np.linspace(0, T, S + 1).astype(int)
    blocos = [np.arange(bordas[i], bordas[i + 1]) for i in range(S)]
    part = n_particoes_cscv(S)
    # Sharpe por bloco (por configuracao): matriz (S_blocos, S_configs)
    sh_b = np.zeros((S, S), dtype=float)
    for i in range(S):
        sub = M[blocos[i]]
        for j in range(S):
            sh_b[i, j] = float(np.nanmean(sub[:, j]) / max(np.nanstd(sub[:, j], ddof=1), 1e-12))
    # todas as combinacoes de S/2 blocos de treino (C(S, S/2) = 12.870)
    k = S // 2
    ranks = np.zeros(part, dtype=float)
    n_is = np.zeros(part, dtype=float)
    n_oos = np.zeros(part, dtype=float)
    for idx, treino in enumerate(itertools.combinations(range(S), k)):
        m_in = np.zeros(S, dtype=bool)
        m_in[list(treino)] = True
        is_sh = sh_b[m_in].mean(axis=0)
        oos_sh = sh_b[~m_in].mean(axis=0)
        best = int(np.argmax(is_sh))
        # rank OOS (1 = melhor) da config escolhida no treino
        rank_oos = int((oos_sh > oos_sh[best]).sum()) + 1
        ranks[idx] = rank_oos
        n_is[idx] = is_sh[best]
        n_oos[idx] = oos_sh[best]
    # PBO = fracao de folds onde o melhor IS fica na metade inferior OOS
    pbo = float((ranks > k).mean())
    return {"pbo": pbo, "n_particoes": int(part), "n_blocos": int(S),
            "n_configs": int(S), "T": int(T),
            "sharpe_is_medio": float(n_is.mean()),
            "sharpe_oos_medio": float(n_oos.mean()),
            "curva_is": n_is, "curva_oos": n_oos, "ranks": ranks}


def pbo_avaliacao(trials_ret, n_trials_global=None):
    """PBO sobre um dicionario {id: serie_de_retornos} com S=16 configs.

    Se `trials_ret` tiver exatamente 16 series de mesmo T, monta M e
    chama `pbo_cscv`. Caso contrario devolve PBO=None com aviso.
    """
    if trials_ret is None:
        return {"pbo": None, "aviso": "sem matriz de trials (S=16 necessario)"}
    chaves = list(trials_ret)
    if len(chaves) != util.CSCV_S:
        return {"pbo": None, "n_configs": len(chaves),
                "aviso": f"CSCV exige S={util.CSCV_S} configuracoes; ha {len(chaves)}"}
    T = min(len(trials_ret[c]) for c in chaves)
    M = np.column_stack([np.asarray(trials_ret[c], dtype=float)[:T] for c in chaves])
    out = pbo_cscv(M)
    out["n_trials_global"] = int(n_trials_global) if n_trials_global else None
    return out
