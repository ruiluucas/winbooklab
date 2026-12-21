from __future__ import annotations

"""Baselines B0, B1 e B2 (aprovados pelo Rui, 21/12/2026).

- B0 : sinal aleatorio (1.000 repeticoes). Para cada repeticao sorteia
       sinal +/-1 no conjunto de eventos; a distribuicao empirica do IC
       medio por dia da o p-valor P(|IC_B0| >= |IC_real|) e a faixa de
       nulidade. Alvo e dias sao os mesmos do sinal real.
- B1 : media por hora do bloco de treino (substitui a media movel de 22
       dias, que nao existe com 5 pregoes). Para cada dia de teste, a
       previsao B1 e o retorno medio do sinal real por hora no treino
       (outros 4 dias, com purga/embargo). Compara-se o IC de B1 vs o IC
       do sinal (Spearman por dia, LODO).
- B2 : controle pareado por hora + drift + dia: permuta o sinal real
       DENTRO de (dia, hora) — preserva tamanho de efeito, sazonalidade
       horaria e drift diario, destroi a informacao temporal do sinal.
       200 repeticoes -> p do IC observado vs B2.

Todos usam o mesmo `avalia_nucleo`, LODO e purga do `avaliar`.
"""

import math

import numpy as np

from . import util

N_B0 = 1000
N_B2 = 200


def _hora(bts):
    """Hora (0..23) do instante epoch em Sao Paulo (UTC-3)."""
    t = np.asarray(bts, dtype=float)
    return (((t - 3 * 3600) // 3600).astype(np.int64)) % 24


def _ic_medio_por_dia(s, a, d):
    """IC medio por dia (mesma estatistica de P1)."""
    rot = sorted(set(np.asarray(d).tolist()))
    ics = []
    for k in rot:
        m = np.asarray(d) == k
        ic = util.spearman(np.asarray(s)[m], np.asarray(a)[m])
        if math.isfinite(ic):
            ics.append(ic)
    return float(np.mean(ics)) if ics else float("nan")


def baseline_b0(alvo, dias, *, seed=0, n_rep=N_B0):
    """B0: sinal aleatorio, 1.000 repeticoes, mesma estatistica de P1."""
    a = np.asarray(alvo, dtype=float).ravel()
    d = np.asarray(dias).ravel()
    ok = np.isfinite(a)
    a, d = a[ok], d[ok]
    rng = np.random.default_rng(seed)
    stats = []
    for _ in range(n_rep):
        s = rng.choice(np.array([-1.0, 1.0]), size=len(a))
        stats.append(_ic_medio_por_dia(s, a, d))
    st = np.asarray([x for x in stats if math.isfinite(x)], dtype=float)
    return {"n_rep": int(len(st)),
            "ic_medio": float(st.mean()) if len(st) else float("nan"),
            "ic_sd": float(st.std(ddof=1)) if len(st) > 1 else 0.0,
            "p95": float(np.quantile(st, 0.95)) if len(st) else float("nan"),
            "p05": float(np.quantile(st, 0.05)) if len(st) else float("nan"),
            "stats": st}


def p_vs_b0(ic_obs, b0):
    """p bilateral = fracao de |stats_B0| >= |ic_obs|."""
    if not b0 or len(b0.get("stats", [])) == 0 or not math.isfinite(ic_obs):
        return float("nan")
    return float((np.abs(b0["stats"]) >= abs(ic_obs)).mean())


def baseline_b1(sinal, alvo, dias, t0, *, seed=0):
    """B1: media do retorno por hora no bloco de treino (LODO 5 folds)."""
    _ = seed
    s = np.asarray(sinal, dtype=float).ravel()
    a = np.asarray(alvo, dtype=float).ravel()
    d = np.asarray(dias).ravel()
    tt = np.asarray(t0, dtype=float).ravel()
    ok = np.isfinite(a) & np.isfinite(s)
    s, a, d, tt = s[ok], a[ok], d[ok], tt[ok]
    h = _hora(tt)
    rot = sorted(set(d.tolist()))
    ics_dia, por_dia = [], {}
    for k in rot:
        te = d == k
        tr = d != k
        if not (te.any() and tr.any()):
            continue
        tmin, tmax = float(tt[te].min()), float(tt[te].max())
        tr = tr & util.mascara_treino_limpa(tt, d, k, tmin, tmax)
        if not tr.any():
            continue
        th, rh = h[tr], (s * a)[tr]
        med = {int(hh): float(rh[th == hh].mean()) for hh in np.unique(th)}
        glob = float(rh.mean())
        pred = np.array([med.get(int(hh), glob) for hh in h[te]], dtype=float)
        ic = util.spearman(pred, a[te]) if te.sum() >= 3 else float("nan")
        ics_dia.append(ic)
        por_dia[str(k)] = float(ic) if math.isfinite(ic) else float("nan")
    ics = np.asarray([x for x in ics_dia if math.isfinite(x)], dtype=float)
    return {"ic_medio": float(ics.mean()) if len(ics) else float("nan"),
            "ic_sd": float(ics.std(ddof=1)) if len(ics) > 1 else 0.0,
            "por_dia": por_dia}


def baseline_b2(sinal, alvo, dias, t0, *, seed=0, n_rep=N_B2):
    """B2: permutacao do sinal dentro de (dia, hora) — pareado hora+drift+dia."""
    s = np.asarray(sinal, dtype=float).ravel()
    a = np.asarray(alvo, dtype=float).ravel()
    d = np.asarray(dias).ravel()
    tt = np.asarray(t0, dtype=float).ravel()
    ok = np.isfinite(a) & np.isfinite(s)
    s, a, d, tt = s[ok], a[ok], d[ok], tt[ok]
    h = _hora(tt)
    ic_obs = _ic_medio_por_dia(s, a, d)
    rng = np.random.default_rng(seed)
    cel = [(d == k) & (h == hh) for k in sorted(set(d.tolist()))
           for hh in sorted(set(h.tolist()))]
    stats = []
    for _ in range(n_rep):
        sp = s.copy()
        for m in cel:
            idx = np.where(m)[0]
            if len(idx) > 1:
                sp[idx] = sp[idx][rng.permutation(len(idx))]
        stats.append(_ic_medio_por_dia(sp, a, d))
    st = np.asarray([x for x in stats if math.isfinite(x)], dtype=float)
    p = (float((np.abs(st) >= abs(ic_obs)).mean())
         if len(st) and math.isfinite(ic_obs) else float("nan"))
    return {"ic_obs": float(ic_obs), "n_rep": int(len(st)),
            "ic_medio": float(st.mean()) if len(st) else float("nan"),
            "p_valor": p}


def baselines(sinal, alvo, dias, t0, *, seed=0, n_b0=N_B0, n_b2=N_B2):
    """Roda B0, B1, B2 e devolve o veredito comparativo (P1 vs baselines)."""
    b0 = baseline_b0(alvo, dias, seed=seed, n_rep=n_b0)
    b1 = baseline_b1(sinal, alvo, dias, t0, seed=seed)
    b2 = baseline_b2(sinal, alvo, dias, t0, seed=seed, n_rep=n_b2)
    ic_obs = b2["ic_obs"]
    return {"b0": {k: v for k, v in b0.items() if k != "stats"},
            "b1": b1, "b2": b2, "ic_obs": ic_obs,
            "p_vs_b0": p_vs_b0(ic_obs, b0),
            "bate_b1": bool(math.isfinite(ic_obs) and math.isfinite(b1["ic_medio"])
                            and ic_obs > b1["ic_medio"]),
            "bate_b2": bool(math.isfinite(b2["p_valor"]) and b2["p_valor"] < 0.05)}
