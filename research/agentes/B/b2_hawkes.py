from __future__ import annotations

"""B2 — Hawkes bivariado (compra/venda agressoras), com inibicao.

Discretizacao em bins de 1 s. Contagem N_c[k]/N_s[k] = numero de agressoes
(ticks com lado +1/-1 em d.lado()) no bin k.

Intensidade condicional (kernel exponencial, bins inteiros):
    lam_c[k] = mu_c + a_cc * sum_{j<k} N_c[j] e^{-b(k-j)}
                     + a_cs * sum_{j<k} N_s[j] e^{-b(k-j)}
    lam_s[k] = mu_s + a_sc * sum_{j<k} N_c[j] e^{-b(k-j)}
                     + a_ss * sum_{j<k} N_s[j] e^{-b(k-j)}
com a<0 permitido (inibicao).

Poisson por bin: LL = sum_k [N_k log lam_k - lam_k]. Estimacao por
coordenadas com busca em grade (sem dependencias novas).

Preditor pre-registrado (B2): desequilibrio da intensidade condicional
    d[k] = (lam_c[k] - lam_s[k]) / (lam_c[k] + lam_s[k])
alvo dmid em h. IC/portoes pela regua unica (`harness.avaliar`).
Causal: lam[k] so usa bins < k.
"""

import math

import numpy as np


def _rec(y, b):
    """h[k] = sum_{j<k} y[j] e^{-b(k-j)} em O(n)."""
    e = math.exp(-b)
    n = len(y)
    h = np.empty(n)
    acc = 0.0
    for k in range(n):
        h[k] = acc
        acc = e * (acc + y[k])
    return h


def _lam(params, hc, hs):
    mu_c, mu_s, a_cc, a_cs, a_sc, a_ss, _ = params
    return (mu_c + a_cc * hc + a_cs * hs,
            mu_s + a_sc * hc + a_ss * hs)


def loglik(params, Nc, Ns, hc, hs, eps=1e-6):
    mu_c, mu_s = float(params[0]), float(params[1])
    if mu_c <= 0 or mu_s <= 0:
        return -1e30
    lc, ls = _lam(params, hc, hs)
    lc = np.maximum(lc, eps)
    ls = np.maximum(ls, eps)
    return float(np.sum(Nc * np.log(lc) - lc) + np.sum(Ns * np.log(ls) - ls))


def _coord_busca(params, Nc, Ns, j, grid, hc, hs):
    best, best_ll = params.copy(), loglik(params, Nc, Ns, hc, hs)
    for v in grid:
        cand = params.copy()
        cand[j] = v
        if cand[0] <= 0 or cand[1] <= 0 or cand[2] + cand[5] >= 0.98:
            continue
        ll = loglik(cand, Nc, Ns, hc, hs)
        if ll > best_ll:
            best, best_ll = cand, ll
    return best, best_ll


def ajusta(Nc, Ns, max_iter=30):
    """Coordenadas com grade adaptativa (mu, a_cc, a_cs, a_sc, a_ss, b)."""
    cmean = max(float(Nc.mean()), 1e-3)
    smean = max(float(Ns.mean()), 1e-3)
    a_scale = 1.0 / max(float(len(Nc)), 1.0) * 10.0   # ordem de 1/n**0.5
    best = np.array([cmean, smean, 0.0, 0.0, 0.0, 0.0, 0.1], dtype=float)
    best_ll = -1e30
    for b in (0.02, 0.05, 0.1, 0.2, 0.5):
        hc = _rec(Nc, b)
        hs = _rec(Ns, b)
        cand = best.copy()
        cand[6] = b
        ll = loglik(cand, Nc, Ns, hc, hs)
        if ll > best_ll:
            best, best_ll = cand, ll
    for it in range(max_iter):
        b = float(best[6])
        hc = _rec(Nc, b)
        hs = _rec(Ns, b)
        improved = False
        # mu
        for j, base in ((0, cmean), (1, smean)):
            grid = best[j] * np.exp(np.linspace(-0.5, 0.5, 21))
            cand, ll = _coord_busca(best, Nc, Ns, j, grid, hc, hs)
            if ll > best_ll + 1e-6:
                best, best_ll, improved = cand, ll, True
        # a's
        for j in (2, 3, 4, 5):
            span = a_scale * (0.5 ** it) * 10.0
            grid = np.linspace(best[j] - span, best[j] + span, 41)
            cand, ll = _coord_busca(best, Nc, Ns, j, grid, hc, hs)
            if ll > best_ll + 1e-6:
                best, best_ll, improved = cand, ll, True
        # b
        grid = best[6] * np.exp(np.linspace(-0.3, 0.3, 15))
        cand, ll = _coord_busca(best, Nc, Ns, 6, grid, hc, hs)
        if ll > best_ll + 1e-6:
            best, best_ll, improved = cand, ll, True
        if not improved:
            break
    b = float(np.clip(best[6], 1e-4, 5.0))
    hc = _rec(Nc, b)
    hs = _rec(Ns, b)
    best_ll = loglik(best, Nc, Ns, hc, hs)
    return best, best_ll


def ajusta_dia(d, h_bin=1.0, max_iter=25):
    """Ajusta o Hawkes bivariado por dia; devolve lambda e o mid causal."""
    lado = d.lado().astype(float)
    t0 = float(d.ts[0])
    sec = np.floor((d.ts - t0) / h_bin).astype(int)
    nb = int(sec.max()) + 1
    Nc = np.bincount(sec, weights=(lado > 0).astype(float), minlength=nb)
    Ns = np.bincount(sec, weights=(lado < 0).astype(float), minlength=nb)
    pars, ll = ajusta(Nc, Ns, max_iter=max_iter)
    b = float(np.clip(pars[6], 1e-4, 5.0))
    hc = _rec(Nc, b)
    hs = _rec(Ns, b)
    lc, ls = _lam(pars, hc, hs)
    lc = np.maximum(lc, 1e-9)
    ls = np.maximum(ls, 1e-9)
    return {"pars": pars, "ll": float(ll), "lc": lc, "ls": ls, "Nc": Nc, "Ns": Ns,
            "nb": int(nb), "b": b, "t0": t0, "h_bin": h_bin}


def deseq(lc, ls):
    s = lc + ls
    return np.where(s > 0, (lc - ls) / s, 0.0)
