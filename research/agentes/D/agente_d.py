"""Agente D — Regimes e nao-equilibrio (hipoteses D1 e D2).

D1 — irreversibilidade temporal (assimetria temporal) como filtro de
     condicionamento do MESMO sinal base (ofi_l1 de A1, pre-registrado).
     Wavelets de Haar (temporais) -> fluxo de escala (Fisher 2002):
         F_fwd = T^{-1} sum_ji |d_j d_{j-1}|,  F_bwd = T^{-1} sum_ji |d_j e_{j-1}|
     S = F_fwd / (F_fwd + F_bwd) = 0.5 => reversivel (iid);
         S > 0.5 => avanca (persistencia); S < 0.5 => retrocede (reversao).
     Janela causal de WAVELETS_S segundos, so' barras completas dentro do
     dia (gap <= GAP_ALERTA_S).
D2 — deteccao sequencial de mudanca (CUSUM e BOCPD) como regime.
     CUSUM bilateral sobre log|dmid| por footprint (delta pre-registrado
     = 0.5 sd separado, h = 4, k=2 calibracao tipo Page) sobre o fluxo
     de preco por snapshot; BOCPD normal com hazard H_HAZARD.

Uso (a partir da raiz):
    env -u PYTHONPATH .venv/bin/python research/agentes/D/agente_d.py \
        --executar   # roda os trials e grava research/trials/D.csv
    env -u PYTHONPATH .venv/bin/python research/agentes/D/agente_d.py \
        --medir      # so' diagnostico de regimes (nao grava ledger)
"""

from __future__ import annotations

import argparse
import math
import os
import sys

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if os.path.join(_RAIZ, "research") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research"))

import cache_loader as C  # noqa: E402
import diagnostico_sensores_literatura as DL  # noqa: E402
from harness import avaliar as H  # noqa: E402
from harness import baselines as HB  # noqa: E402
from harness import util  # noqa: E402

# ---------------------------------------------------------------------------
# Constantes pre-registradas
# ---------------------------------------------------------------------------
WAVELETS_S = 30.0      # janela causal de irreversibilidade (s)
BARRA_S = 0.1          # passo do snapshot (~0.1 s; grade de janelas)
DIAS_AMOSTRA = list(C.DIAS)

H_HAZARD = 1.0 / 120.0  # hazard BOCPD (1 / 2 min de barras de 1 s)
H_CUSUM = 4.0           # limiar de alarme CUSUM (tipo Page, em sd)
K_CUSUM = 0.5           # folga (half-drift) CUSUM
DELTA_CUSUM = 0.5       # separacao minima em sd

HORIZONTES_FILTRO = (15,)   # horizonte do sinal base B2 (pre-registrado)
HORIZONTES_BASE = (5, 15, 30, 60)
CUSTO_BASE = 2.5

# D1: achados do particionamento causal (janela 30 s). Veja `relatorio.md`.
# D2: leitura da distribuicao de changepoints.


# ---------------------------------------------------------------------------
# Serie base: sinal A1 (OFI L1 normalizado, causal) + alvo em h
# ---------------------------------------------------------------------------
def ofi_l1_series(d):
    """OFI L1 normalizado (mesma definicao de A1: `ofi_l1` + prof antecedente).

    Retorna (ofi_norm, idx) com idx[i] = snapshot de origem = i (mesmo tamanho
    n do snapshot); o valor em i usa so' dados <= i (ofi do snapshot i-1 -> i).
    """
    pb, qb, pa, qa = d.pb, d.qb, d.pa, d.qa
    ofi = DL.ofi_l1(pb[:-1, 0], qb[:-1, 0], pa[:-1, 0], qa[:-1, 0],
                    pb[1:, 0], qb[1:, 0], pa[1:, 0], qa[1:, 0])
    prof = (qb[:, :5].sum(axis=1) + qa[:, :5].sum(axis=1)) / 2.0
    prof_ant = np.roll(prof, 1)
    prof_ant[0] = prof[0]
    on = np.zeros(d.n)
    ok = prof_ant[:len(ofi)] > 0
    on[:len(ofi)] = np.where(ok, ofi / prof_ant[:len(ofi)], 0.0)
    on[-1] = 0.0
    return on


def alvo_futuro(d, h):
    """Sirva: alvo BRUTO em h segundos (mid[t+h] - mid[t]) por snapshot."""
    j = np.searchsorted(d.bts, d.bts + h)
    j = np.minimum(j, d.n - 1)
    a = d.mid[j] - d.mid
    a[j >= d.n - 1] = np.nan
    return a


# ---------------------------------------------------------------------------
# D1 — irreversibilidade (wavelets de Haar, fluxo de escala)
# ---------------------------------------------------------------------------
def fluxo_fisher(x, T=16):
    """Assimetria temporal (irreversibilidade) de uma janela de mid.

    Prova de falha do Haar cru (Fisher 2002) no mid do WIN: com d_j e
    e_j de nivel, |d_j d_{j-1}| e |d_j e_{j-1}| ficam em escalas
    diferentes (e_j carrega o nivel ~1,7e5) -> razao fixa (~1e-5), nao
    mede direcao; a versao normalizada carrega vies de 0,67 em ruido puro.
    O produto de sinais em grade 0,1 s e' 83% zeros (ticks de 5 pts) e o
    produto com zeros carrega vies (0,33 mesmo em iid).

    Definicao usada (antisimetrica sob reversao, nao enviesada em iid):
        so' incrementos nao nulos da janela; A = mean(s_k s_{k+1}),
        s_k = sign(dx_k). Em iid: E[A]=0. A>0 tendencia, A<0 reversao.
    Retorna A em [-1, 1].
    """
    x = np.asarray(x, dtype=float)
    if len(x) < 4:
        return float("nan")
    dx = np.diff(x)
    s = np.sign(dx)
    s = s[s != 0]
    if len(s) < 3:
        return float("nan")
    return float(np.mean(s[:-1] * s[1:]))


def _fluxo_fisher_haar(x, T=16):
    """Haar cru (mantido so' para auditoria; NAO usar como sinal)."""
    x = np.asarray(x, dtype=float)
    x = x - x.mean()
    n = len(x)
    if n < 2 * T:
        return float("nan"), float("nan")
    J = int(math.log2(n))
    ds, es = [], []
    a = x.copy()
    for _ in range(J):
        m = len(a) // 2
        if m < 1:
            break
        d = a[:2 * m:2] - a[1:2 * m:2]
        e = (a[:2 * m:2] + a[1:2 * m:2]) / 2.0
        ds.append(d)
        es.append(e)
        a = e
    if len(ds) != len(es):
        return float("nan"), float("nan")
    fwd = 0.0
    bwd = 0.0
    for j in range(1, len(ds)):
        dj, dprev, eprev = ds[j], ds[j - 1], es[j - 1]
        mm = min(len(dj), len(dprev), len(eprev))
        fwd += float(np.abs(dj[:mm] * dprev[:mm]).sum())
        bwd += float(np.abs(dj[:mm] * eprev[:mm]).sum())
    denom = T
    return fwd / denom, bwd / denom


def irreversibilidade_janela(d, w_s=WAVELETS_S, barra_s=1.0):
    """A_t (causal) por snapshot: assimetria temporal na janela [t-w, t].

    Grid regular `barra_s` (1 s; em 0,1 s o mid fica 83% parado por causa
    do tick de 5 pts). Incrementos NAO NULOS consecutivos: a_k = s_k s_{k+1}
    com s_k = sign(dm_k); A_t = media de a na janela das ultimas w_s
    segundos, com pontos <= t. Em iid E[A]=0; A>0 tendencia; A<0 reversao.
    """
    n = d.n
    t0 = d.bts[0]
    grid_t = np.arange(t0, d.bts[-1] + 1e-9, barra_s)
    idx = np.searchsorted(d.bts, grid_t, side="right") - 1
    idx = np.clip(idx, 0, n - 1)
    g = d.mid[idx]
    mv = np.diff(g)
    # posicoes dos incrementos nao nulos, e produto de sinais consecutivos
    nzi = np.where(mv != 0)[0]
    s = np.sign(mv[nzi])
    if len(s) < 3:
        return np.zeros(n)
    prod = s[:-1] * s[1:]
    t_prod = grid_t[nzi[1:]]            # instante do incremento que fecha o par
    W = float(w_s)
    # media movel por janela de tempo (dois ponteiros; O(n))
    csum = np.concatenate([[0.0], np.cumsum(prod)])
    jl = np.searchsorted(t_prod, t_prod - W, side="left")
    ir = np.arange(len(prod)) + 1
    cnt = ir - jl
    acc = csum[ir] - csum[jl]
    a_at = np.where(cnt > 0, acc / np.maximum(cnt, 1), 0.0)
    # A_t = ultimo par cujo instante <= t (causal, forward fill)
    k = np.searchsorted(t_prod, d.bts, side="right") - 1
    out = np.where(k >= 0, a_at[np.clip(k, 0, len(a_at) - 1)], 0.0)
    return out


def quantil_treino(x, mask_treino, q=0.5):
    """Quantil de x no treino (LODO)."""
    v = x[mask_treino & np.isfinite(x)]
    return float(np.quantile(v, q)) if len(v) else float("nan")


# ---------------------------------------------------------------------------
# D2 — CUSUM bilateral (log|dmid| por footprint) e BOCPD normal
# ---------------------------------------------------------------------------
def cusum_serie(d):
    """CUSUM bilateral sobre log|dmid| (serie de 1 s), causal por snapshot.

    Retorna (alarme_serie_por_snapshot, n_alarmes, n_barras).
    """
    mid = d.mid
    dm = np.abs(np.diff(mid))
    dm = np.concatenate([[0.0], dm])
    # agrega por segundo (log do |dmid| acumulado do segundo)
    t0 = d.bts[0]
    seg = np.floor(d.bts - t0).astype(np.int64)
    nseg = int(seg.max()) + 1
    x = np.zeros(nseg)
    cnt = np.zeros(nseg)
    np.add.at(x, seg, np.log1p(dm * 100.0))
    np.add.at(cnt, seg, 1.0)
    x = x / np.maximum(cnt, 1.0)
    x = x - x.mean()
    sd = x.std()
    if sd <= 0:
        return np.zeros(d.n, dtype=bool), 0, nseg
    z = x / sd
    k, h = K_CUSUM, H_CUSUM
    s_pos = 0.0
    s_neg = 0.0
    alarme_seg = np.zeros(nseg, dtype=bool)
    n_al = 0
    for i in range(nseg):
        s_pos = max(0.0, s_pos + z[i] - k)
        s_neg = max(0.0, s_neg - z[i] - k)
        if s_pos >= h or s_neg >= h:
            alarme_seg[i] = True
            n_al += 1
            s_pos = 0.0
            s_neg = 0.0
    # propaga para os snapshots (o alarme vale para o restante do segundo)
    alarme = alarme_seg[seg]
    return alarme, n_al, nseg


def bocpd_normal(x, hazard=H_HAZARD, max_len=None):
    """BOCPD com run-length (Normal-Gamma simplificado).

    x: (T,) serie padronizada. Retorna p_changepoint (T,) = P(r_t = 0 | x_{1:t})
    causal: e' a massa normalizada no run length 0 apos ver x_t.
    """
    x = np.asarray(x, dtype=float)
    T = len(x)
    if T == 0:
        return np.zeros(0)
    if max_len is None:
        max_len = min(T, 200)
    mu0, k0 = 0.0, 1.0          # prior N(0, k0^-1)
    mu = np.zeros(max_len)      # media posterior por run length
    k = np.full(max_len, k0)    # precisao (n_obs + prior)
    rl = np.zeros(max_len)      # P(r_t = i)
    rl[0] = 1.0
    pcp = np.zeros(T)
    log2pi = math.log(2.0 * math.pi)
    for t in range(T):
        xt = x[t]
        # preditivo por run length: N(mu, 1 + 1/k)
        var = 1.0 + 1.0 / k
        ll = -0.5 * ((xt - mu) ** 2 / var + np.log(var) + log2pi)
        # credibilidade: rl * preditivo
        with np.errstate(divide="ignore"):
            logp = np.where(rl > 1e-300, np.log(rl) + ll, -np.inf)
        mx = logp.max()
        if not math.isfinite(mx):
            # sem credibilidade: prior puro no run 0
            rl[:] = 0.0
            rl[0] = 1.0
            mu[:] = 0.0
            k[:] = k0
            pcp[t] = hazard
            continue
        post = np.exp(logp - mx)
        post /= post.sum()
        # recurso de crescimento + transicao (hazard): massa no run 0 depois
        # de ver x_t e' hazard * sum(post) = hazard (normalizado com rl_new)
        rl_new = np.empty(max_len)
        rl_new[0] = hazard * 1.0                      # sum(post) = 1
        rl_new[1:] = (1.0 - hazard) * post[:-1]
        s = rl_new.sum()
        pcp[t] = rl_new[0] / s
        rl_new /= s
        # posteriores de mu, k: run 0 reinicia; run i+1 = run i + obs
        mu_new = np.empty(max_len)
        k_new = np.empty(max_len)
        mu_new[0] = (k0 * mu0 + xt) / (k0 + 1.0)
        k_new[0] = k0 + 1.0
        mu_new[1:] = (k[:-1] * mu[:-1] + xt) / (k[:-1] + 1.0)
        k_new[1:] = k[:-1] + 1.0
        rl, mu, k = rl_new, mu_new, k_new
    return pcp


def qualifica_bocpd(d):
    """Roda BOCPD sobre a serie de log|dmid| de 1 s (postos padronizados)."""
    mid = d.mid
    dm = np.abs(np.diff(mid))
    dm = np.concatenate([[0.0], dm])
    t0 = d.bts[0]
    seg = np.floor(d.bts - t0).astype(np.int64)
    nseg = int(seg.max()) + 1
    x = np.zeros(nseg)
    cnt = np.zeros(nseg)
    np.add.at(x, seg, np.log1p(dm * 100.0))
    np.add.at(cnt, seg, 1.0)
    x = x / np.maximum(cnt, 1.0)
    # padroniza
    x = (x - x.mean()) / max(x.std(), 1e-12)
    pcp = bocpd_normal(x, hazard=H_HAZARD)
    frac = float((pcp > 0.5).mean()) if len(pcp) else float("nan")
    return {"frac_alarme": frac, "n_barras": int(nseg), "pcp": pcp}


# ---------------------------------------------------------------------------
# Montagem dos arrays dos 5 dias
# ---------------------------------------------------------------------------
def monta_dia(dia, h=15):
    d = C.carrega(dia)
    ofi = ofi_l1_series(d)
    s_irrev = irreversibilidade_janela(d)
    alvo = alvo_futuro(d, h)
    return {"dia": dia, "d": d, "ofi": ofi, "irrev": s_irrev, "alvo": alvo,
            "bts": d.bts, "mid": d.mid, "n": d.n}


def monta_tudo(h=15, sub=1, seed=0):
    """Concatena os 5 dias. `sub` > 1 amostra regular snapshots."""
    sinal, alvo, dias, t0, irrev = [], [], [], [], []
    for dia in DIAS_AMOSTRA:
        md = monta_dia(dia, h=h)
        n = md["n"]
        idx = np.arange(0, n, sub) if sub > 1 else np.arange(n)
        sinal.append(md["ofi"][idx])
        alvo.append(md["alvo"][idx])
        dias.append(np.full(len(idx), dia))
        t0.append(md["bts"][idx])
        irrev.append(md["irrev"][idx])
    return (np.concatenate(sinal), np.concatenate(alvo),
            np.concatenate(dias), np.concatenate(t0),
            np.concatenate(irrev))


def pre_h_full(h, sub=1):
    """Pre-computa sinais para um h (so' diagnostico)."""
    return monta_tudo(h=h, sub=sub)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--executar", action="store_true")
    ap.add_argument("--medir", action="store_true")
    ap.add_argument("--h", type=int, default=15)
    args = ap.parse_args(argv)
    if not (args.executar or args.medir):
        ap.print_help()
        return 0
    print("agente D: use --medir (diagnostico) ou --executar (trials).")
    if args.medir:
        for dia in DIAS_AMOSTRA:
            d = C.carrega(dia)
            ir = irreversibilidade_janela(d)
            pcp = qualifica_bocpd(d)
            al, n_al, ns = cusum_serie(d)
            print(f"{dia} n={d.n} irrev med={np.nanmedian(ir):.3f} "
                  f"bocpd_frac={pcp['frac_alarme']:.3f} cusum_alarmes={n_al}/{ns}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
