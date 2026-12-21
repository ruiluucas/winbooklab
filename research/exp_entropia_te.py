from __future__ import annotations

"""Agente 7 - Entropia de permutacao + Transfer Entropy (5 pregoes, LODO 5 folds).

(a) Permutation Entropy (PE, ordem m=3) e Sample Entropy (SampEn, ordem m=2)
    moveis sobre o dmid e sobre os sinais de agressao/fluxo, com janela W=120 s
    em grade de 1 s. Testa continuacao direcional em 30/60/180 s apenas nos
    bolsoes de BAIXA entropia (PE < p20 do treino LODO): lado = sinal do
    fluxo agressor dos 30 s anteriores; tambem reporta ret30 e os sentidos
    contrarios, o quintil medio e um placebo de sinal.

(b) Transfer Entropy discreta (TE de estados quantizados por quantis,
    k=3 classes, q=1 amostra por segundo) entre fluxo agressor (tick),
    OFI L1, OFI L2-L5 e OFI L6-L10, lags 1/5/15/30/60 s, nas duas direcoes
    para mapear lead-lag >15 s. Nula por permutacao (shuffle da serie-alvo,
    semente 42); TE_reportada = TE - media(nula). Dominancia por par/lag e
    calculada nos 5 dias separados.

REGRA: custo unico em sanitizacao.py (CUSTO_ATIVO=7.56, CUSTO_PASSIVO=2.56);
1 posicao/vez (+100 ms, cooldown 30 s); janelas nao cruzam gap > 3 s (o
trade_pnl de experimento_fora_da_caixa ja aplica os filtros); horizonte >= 30 s.

Uso: env -u PYTHONPATH .venv/bin/python research/exp_entropia_te.py
Saida: research/exp_entropia_te.json
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import cache_loader as C  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402
import sanitizacao as S  # noqa: E402
from experimento_fora_da_caixa import (  # noqa: E402
    Dia,
    controle,
    resumo,
    sel_cd,
    trade_pnl,
)

DIAS = C.DIAS
HORIZ = (30.0, 60.0, 180.0)
M_PE = 3                 # ordem da permutation entropy
W_PE = 120               # janela da PE (s = pontos da grade de 1 s)
M_SE = 2                 # ordem da sample entropy
R_SE = 0.2               # tolerancia (em sigma) da sample entropy
P20 = 20.0               # percentil de baixa entropia (treino LODO)
LAGS_TE = (1, 5, 15, 30, 60)
K_TE = 3                 # classes por quantil para a TE
N_NULA = 20
SEMENTE = 42
CD = 30.0
FLUXO_W = 30.0           # janela (s) do fluxo agressor que define o lado
NOMES_TE = ("agr", "ofi1", "ofi25", "ofi610", "dmid")
NOMES_PE = ("dmid", "agr", "ofi1")


# ---------------------------------------------------------------------------
# series de 1 s
# ---------------------------------------------------------------------------
def _bucket(ts, t_ini, t_fim, vals):
    """Soma de vals por bucket [t_ini, t_fim) (grade 1 s)."""
    cs = np.concatenate([[0.0], np.cumsum(vals)])
    a = np.searchsorted(ts, t_ini)
    b = np.searchsorted(ts, t_fim)
    a = np.clip(a, 0, len(vals))
    b = np.clip(b, 0, len(vals))
    return cs[b] - cs[a]


def _serie_grade(d, grid):
    """Sinais agregados por bucket de 1 s: agr(tick), ofi1, ofi25, ofi610, dmid."""
    n = d.n
    l = d.lado()
    sv = np.where(l > 0, d.vol, np.where(l < 0, -d.vol, 0.0))
    g_end = np.concatenate([grid[1:], [grid[-1] + 1.0]])
    agr = _bucket(d.ts, grid, g_end, sv)
    ofi = []
    for k in (1, 5, 10):
        x = np.zeros(n)
        x[1:] = D.ofi_nivel(d.pb, d.qb, d.pa, d.qa, k)
        ofi.append(_bucket(d.bts, grid, g_end, x))
    o1, o5, o10 = ofi
    j = np.clip(np.searchsorted(d.bts, grid), 0, n - 1)
    jn = np.clip(np.searchsorted(d.bts, g_end), 0, n - 1)
    dmid = d.mid[jn] - d.mid[j]
    return {"agr": agr, "ofi1": o1, "ofi25": o5 - o1, "ofi610": o10 - o5,
            "dmid": dmid}


def _b_idx(d, grid):
    """Indice da grade (1 s) de cada snapshot."""
    return np.clip(((d.bts - float(grid[0])) // 1.0).astype(np.int32),
                   0, len(grid) - 1)


# ---------------------------------------------------------------------------
# Permutation Entropy (vetorizada, sem loop por janela)
# ---------------------------------------------------------------------------
def codes_ord(x, m):
    """Codigos de padroes ordinais; code[k] cobre x[k..k+m-1] (desempate por idx)."""
    x = np.asarray(x, dtype=np.float64)
    from numpy.lib.stride_tricks import sliding_window_view
    sub = sliding_window_view(x, m)
    idx = np.arange(m)
    a = sub[:, :, None]
    b = sub[:, None, :]
    lt = (a < b) | ((a == b) & (idx[None, :, None] < idx[None, None, :]))
    r = lt.sum(axis=2)
    ww = m ** np.arange(m - 1, -1, -1)
    return (r * ww).sum(axis=1)


def pe_roll(x, m, W):
    """PE causal em cada indice k (janela termina em k), normalizada por log m."""
    codes = codes_ord(x, m)
    H = m ** m
    oh = np.zeros((len(codes), H), dtype=np.float32)
    oh[np.arange(len(codes)), codes] = 1.0
    c = np.cumsum(oh, axis=0)
    c = np.vstack([np.zeros((1, H), dtype=np.float32), c])
    out = np.full(len(x), np.nan)
    k = np.arange(W - 1, len(codes))
    cnt = c[k + 1] - c[k + 1 - W]
    p = cnt / W
    with np.errstate(divide="ignore", invalid="ignore"):
        out[k] = -np.nansum(np.where(p > 0, p * np.log(p), 0.0), axis=1) / np.log(m)
    return out


# ---------------------------------------------------------------------------
# Sample Entropy (vetorizada por janela; m=2, W=120 s, r=0.2 sigma local)
# ---------------------------------------------------------------------------
def sampen_roll(x, W, m=M_SE, r=R_SE):
    """SampEn causal: A/B em cada janela W (indices k-W+1..k), m=2.

    Para m=2 os templates sao pares (x[i],x[i+1]) comparados por Chebyshev
    <= r*sigma da janela, onde sigma = desvio dos x na janela; A = match de
    triplos (m+1). Vetorizado em blocos de 128 janelas (sem loop por janela).
    """
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    out = np.full(n, np.nan)
    if n < W + 4:
        return out
    c1 = np.concatenate([[0.0], np.cumsum(x)])
    c2 = np.concatenate([[0.0], np.cumsum(x * x)])
    k = np.arange(W - 1, n)
    s = c1[k + 1] - c1[k + 1 - W]
    s2 = c2[k + 1] - c2[k + 1 - W]
    sd = np.sqrt(np.maximum(s2 / W - (s / W) ** 2, 0.0))
    thr = r * sd
    rel = np.arange(W)[None, :]
    for a in range(0, len(k), 128):
        kb = k[a:a + 128]
        v = x[(kb[:, None] - W + 1) + rel]
        t = thr[a:a + 128][:, None]
        dv = np.abs(np.diff(v, axis=1))
        Bc = (np.maximum(dv[:, :-1], dv[:, 1:]) <= t).sum(axis=1)
        Ac = (np.maximum(np.maximum(dv[:, :-2], dv[:, 1:-1]), dv[:, 2:])
              <= t).sum(axis=1)
        ok = (Ac > 0) & (Bc > 0)
        out[kb] = np.where(ok, -np.log(np.where(Ac > 0, Ac, 1)
                                       / np.where(Bc > 0, Bc, 1)), np.nan)
    return out


# ---------------------------------------------------------------------------
# Transfer Entropy discreta (estados quantizados, lag em amostras = s)
# ---------------------------------------------------------------------------
def quant_state(x, k=K_TE):
    """Discretiza x em k classes pelo sinal aplicado ao quantil.

    A binagem por quantis colapsa quando a serie tem massa no zero (dmid anda
    so 17-52% dos segundos): em 11/12 e 14/12 o bin central ficava vazio e o
    TE degenerava. Por isso usamos k=3 classes com sinal definido: x<0, x==0,
    x>0 quando ha zeros (ou tercis), o que mantem as 3 classes populadas.
    """
    x = np.asarray(x, dtype=np.float64)
    zer = int((x == 0).sum())
    if k == 3 and zer > 0.05 * len(x):
        return np.where(x < 0, 0, np.where(x > 0, 2, 1)).astype(np.int64)
    qs = np.percentile(x, np.linspace(0, 100, k + 1)[1:-1])
    return np.searchsorted(qs, x, side="right").astype(np.int64)


def _te_counts(xd, yd, lag, k):
    """Contagens (xp, yp, yf) para o alvo em t+1: xp=x[t+1-lag], yp=y[t], yf=y[t+1].

    Convencao: lag em amostras (1 = 1 s) da origem x ate o alvo y(t+1).
    Vetor: xp=xd[:N], yp=yd[lag-1:N+lag-1], yf=yd[lag:N+lag-1], N = n-lag.
    """
    n = min(len(xd), len(yd))
    if n <= lag + 2:
        return None
    N = n - lag
    xp = xd[:N]
    yp = yd[lag - 1:lag - 1 + N]
    yf = yd[lag:lag + N]
    c = np.bincount((xp * k + yp) * k + yf, minlength=k ** 3).reshape(k, k, k)
    return c.astype(np.float64)


def te_val(xd, yd, lag, k=K_TE):
    """TE(x->y) = sum p(x,y,z) log[p(x,z)p(y)/(p(y,z)p(x))]."""
    c = _te_counts(xd, yd, lag, k)
    if c is None:
        return float("nan")
    return te_counts(c, k)


def te_counts(c, k=K_TE):
    """TE a partir de contagens (k,k,k); p(x,y,z) log[p(x,z)p(y)/(p(y,z)p(x))]."""
    N = c.sum()
    if N <= 0:
        return float("nan")
    c_xz = c.sum(axis=1)
    c_yz = c.sum(axis=0)
    c_y = c.sum(axis=(0, 1))
    c_x = c.sum(axis=(1, 2))
    nz = c > 0
    num = c_xz[:, None, :] * c_y[None, None, :]
    den = c_yz[None, :, :] * c_x[:, None, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        v = np.where(nz, (c / N) * np.log(np.where(nz, num / den, 1.0)), 0.0)
    return float(v.sum())


def te_bias(n, k=K_TE, m=1):
    """Bias aproximado do estimador plug-in (Bernardo/Roulston): (|X|-1)(|Y|-1)(|Z|-1)/(2N)."""
    return float((k ** m - 1) ** 2 * (k - 1) / (2.0 * n))


def te_nula(xd, yd, lag, k=K_TE, n_nul=N_NULA, seed=SEMENTE):
    """Nula por permutacao i.i.d. da serie-alvo: preserva a marginal e a
    frequencia de estados (o que faz a nula de shuffle temporal ser VIESADA
    para baixo, pois p(x,z)!=p(x)p(z) infla a TE mesmo sem acoplamento).
    Aqui os valores de yd sao permutados por inteiro (independencia total)."""
    rng = np.random.default_rng(seed + lag)
    vals = []
    ys = yd.copy()
    for _ in range(n_nul):
        rng.shuffle(ys)
        v = te_val(xd, ys, lag, k)
        if np.isfinite(v):
            vals.append(v)
    m = float(np.mean(vals)) if vals else 0.0
    sd = float(np.std(vals)) if len(vals) > 1 else 0.0
    return {"media": m, "sd": sd, "n_nula": len(vals)}


def te_nula_blocos(xd, yd, lag, k=K_TE, n_nul=N_NULA, seed=SEMENTE, bloco=60):
    """Nula por permutacao de BLOCOS de 60 s (preserva autocorrelacao curta).

    Para um sistema fracamente acoplado, o shuffle i.i.d. e' conservador demais
    (destroi a autocorrelacao de y e faz TE real parecer grande). O shuffle de
    blocos preserva a dinamica marginal de y e isola acoplamento x->y.
    """
    rng = np.random.default_rng(seed + 100 + lag)
    ys = yd.copy()
    B = max(1, bloco)
    nbl = len(ys) // B
    vals = []
    for _ in range(n_nul):
        perm = rng.permutation(nbl)
        parts = [ys[i * B:(i + 1) * B] for i in perm]
        parts.append(ys[nbl * B:])
        y2 = np.concatenate(parts)
        v = te_val(xd, y2, lag, k)
        if np.isfinite(v):
            vals.append(v)
    m = float(np.mean(vals)) if vals else 0.0
    sd = float(np.std(vals)) if len(vals) > 1 else 0.0
    return {"media": m, "sd": sd, "n_nula": len(vals)}


# ---------------------------------------------------------------------------
# Avaliacao (convencao do experimento_fora_da_caixa)
# ---------------------------------------------------------------------------
def _st(a):
    a = np.asarray(a, dtype=float)
    if len(a) < 3:
        return None
    sd = a.std(ddof=1)
    return None if sd == 0 else float(a.mean() / (sd / np.sqrt(len(a))))


def _fresumo(vals):
    v = [x for x in vals if x is not None]
    if len(v) < 3:
        return {"n": len(v), "med": None, "mean": None, "acerto": None, "t": None}
    a = np.asarray(v, dtype=float)
    return {"n": int(len(a)), "med": float(np.median(a)),
            "mean": float(a.mean()), "acerto": float((a > 0).mean()),
            "t": _st(a)}


def _fcontrole(dia, idxs, h, seed=SEMENTE):
    rng = np.random.default_rng(seed + int(h))
    out = []
    for i in idxs:
        lado = 1 if rng.random() < 0.5 else -1
        t = trade_pnl(dia, int(i), lado, h)
        if t:
            out.append(t[0])
    return _fresumo(out)


def bloco_frente(dia, sel, h, lado_fn):
    """n/acerto/bruto/liq_A/liq_B + controle pareado + alpha (bruto-ctrl)."""
    br, la, lb, ids = [], [], [], []
    for i in sel:
        lado = lado_fn(int(i))
        if lado == 0:
            continue
        t = trade_pnl(dia, i, lado, h)
        if t:
            br.append(t[0])
            la.append(t[1])
            lb.append(t[2])
            ids.append(int(i))
    r_br = _fresumo(br)
    r_ct = _fcontrole(dia, ids, h)
    ctrl = r_ct["mean"]
    return {"n": r_br["n"], "bruto": r_br, "liq_A": _fresumo(la),
            "liq_B": _fresumo(lb), "ctrl_bruto": r_ct,
            "alpha": (None if (ctrl is None or r_br["mean"] is None)
                      else float(r_br["mean"] - ctrl))}


# ---------------------------------------------------------------------------
# LODO: limiar p20 da PE poolada dos 4 dias de treino
# ---------------------------------------------------------------------------
def limiar_lodo(por_dia, dd_teste, pct=P20):
    tr = [v[np.isfinite(v)] for dd, v in por_dia.items() if dd != dd_teste]
    tr = [a for a in tr if len(a) > 0]
    if not tr:
        return float("nan")
    return float(np.percentile(np.concatenate(tr), pct))


def _lado_fluxo(agr_snap, i):
    """Sinal do fluxo agressor (soma de vol assinada) nos 30 s antes de i."""
    return int(np.sign(agr_snap[i]))


def _flow_snap(c, bts):
    """Soma de volume assinado em [t-30 s, t] por snapshot (causal, por tempo)."""
    l = c.lado()
    sv = np.where(l > 0, c.vol, np.where(l < 0, -c.vol, 0.0))
    cs = np.concatenate([[0.0], np.cumsum(sv)])
    j_end = np.searchsorted(c.ts, bts)
    j_start = np.searchsorted(c.ts, bts - FLUXO_W)
    return cs[np.clip(j_end, 0, len(sv))] - cs[np.clip(j_start, 0, len(sv))]


def prepara_dia(dia):
    """Dia do cache + grade de 1 s + series + PE/SampEn no grid e mapeado."""
    d = Dia(dia)                      # mesma convencao do exp_fora_da_caixa
    c = C.carrega(dia)                # para ts/vol/lado (mesma janela)
    grid = np.arange(float(c.bts[0]), float(c.bts[-1]), 1.0)
    sg = _serie_grade(c, grid)
    bidx = _b_idx(c, grid)
    feats = {}
    for nm in NOMES_PE:
        x = sg[nm]
        pe = pe_roll(x, M_PE, W_PE)
        se = sampen_roll(x, W_PE, M_SE, R_SE)
        feats[nm] = {"pe": pe, "se": se, "pe_snap": pe[bidx], "se_snap": se[bidx]}
    return {"dia": dia, "d": d, "c": c, "grid": grid, "sg": sg,
            "bidx": bidx, "feats": feats}


# ---------------------------------------------------------------------------
# (a) continuacao direcional em bolsoes de baixa entropia
# ---------------------------------------------------------------------------
def frente_pe(dias, dd):
    """Avalia blocos PE/SE < p20 LODO (sugestoes de lado: fluxo, ret30, contra)."""
    ctx = dias[dd]
    d = ctx["d"]
    n = d.n
    bidx = ctx["bidx"]
    sg = ctx["sg"]
    feats = ctx["feats"]
    out = {}
    for nm in NOMES_PE:
        pe_s = feats[nm]["pe_snap"]
        se_s = feats[nm]["se_snap"]
        ok = np.isfinite(pe_s)
        thr = limiar_lodo({k: dias[k]["feats"][nm]["pe_snap"] for k in dias}, dd)
        thr_hi = limiar_lodo({k: dias[k]["feats"][nm]["pe_snap"] for k in dias}, dd, 80.0)
        thr_se = limiar_lodo({k: dias[k]["feats"][nm]["se_snap"] for k in dias}, dd)
        low = ok & (pe_s < thr)
        low_se = np.isfinite(se_s) & (se_s < thr_se)
        mid = ok & (pe_s >= thr) & (pe_s < thr_hi)
        # fluxo agressor por snapshot (soma nos 30 s anteriores, por tempo)
        fl_snap = _flow_snap(ctx["c"], d.bts)
        ret30 = d.mid - d.mid[np.clip(np.searchsorted(d.bts, d.bts - 30.0), 0, n - 1)]
        direcoes = {
            "fluxo": lambda i: int(np.sign(fl_snap[i])),
            "fluxo_contra": lambda i: int(np.sign(-fl_snap[i])),
            "ret30": lambda i: int(np.sign(ret30[i])),
            "ret30_contra": lambda i: int(np.sign(-ret30[i])),
        }
        row = {"thr_p20": thr, "thr_p80": thr_hi, "thr_se": thr_se,
               "n_low": int(low.sum()), "n_mid": int(mid.sum()),
               "n_low_se": int(low_se.sum()), "direcoes": {}}
        for dname, dfn in direcoes.items():
            sel_low = sel_cd(d, np.where(low & np.isfinite(pe_s))[0], CD)
            sel_mid = sel_cd(d, np.where(mid)[0], CD)
            sel_se = sel_cd(d, np.where(low_se)[0], CD)
            drow = {}
            for h in HORIZ:
                drow[f"h{int(h)}"] = {
                    "bolso_p20": bloco_frente(d, sel_low, h, dfn),
                    "quintil_medio": bloco_frente(d, sel_mid, h, dfn),
                    "bolso_se_low": bloco_frente(d, sel_se, h, dfn),
                }
            row["direcoes"][dname] = {"n_sel_low": len(sel_low),
                                       "n_sel_mid": len(sel_mid),
                                       "h": drow}
        out[nm] = row
        print(f"  PE {dd} {nm}: thr={thr:.3f} n_low={int(low.sum())}", flush=True)
    return out


# ---------------------------------------------------------------------------
# (b) Transfer Entropy: matriz de 5 sinais x lags x direcoes
# ---------------------------------------------------------------------------
def frente_te(dias, dd):
    ctx = dias[dd]
    sg = ctx["sg"]
    estados = {nm: quant_state(sg[nm], K_TE) for nm in NOMES_TE}
    out = {"k": K_TE, "n_grid": int(len(sg["agr"])), "pares": {}}
    for a in NOMES_TE:
        for b in NOMES_TE:
            if a == b:
                continue
            par = f"{a}->{b}"
            row = {}
            for lag in LAGS_TE:
                real = te_val(estados[a], estados[b], lag, K_TE)
                nul = te_nula(estados[a], estados[b], lag, K_TE)
                nulb = te_nula_blocos(estados[a], estados[b], lag, K_TE)
                sd = nul["sd"]
                z = (None if (not np.isfinite(real) or sd <= 0)
                     else float((real - nul["media"]) / sd))
                row[f"lag{lag}"] = {
                    "te": real, "nula_media": nul["media"], "nula_sd": sd,
                    "nula_blocos_media": nulb["media"],
                    "nula_blocos_sd": nulb["sd"],
                    "te_corr": None if not np.isfinite(real) else float(real - nul["media"]),
                    "te_corr_blocos": (None if not np.isfinite(real)
                                       else float(real - nulb["media"])),
                    "z": z}
            out["pares"][par] = row
    # lead-lag: para cada par nao-dmid, TE(a->dmid) - TE(dmid->a) por lag
    ll = {}
    for a in NOMES_TE:
        if a == "dmid":
            continue
        fwd = out["pares"][f"{a}->dmid"]
        rev = out["pares"][f"dmid->{a}"]
        ll[a] = {}
        for lag in LAGS_TE:
            lk = f"lag{lag}"
            tf, tr = fwd[lk]["te"], rev[lk]["te"]
            cf, cr = fwd[lk]["te_corr"], rev[lk]["te_corr"]
            ll[a][lk] = {
                "te_fwd": tf, "te_rev": tr,
                "diff_fwd_rev": (None if not (np.isfinite(tf) and np.isfinite(tr))
                                 else float(tf - tr)),
                "corr_fwd": cf, "corr_rev": cr,
                "diff_corr": (None if not (cf is not None and cr is not None)
                              else float(cf - cr)),
                "z_fwd": fwd[lk]["z"], "z_rev": rev[lk]["z"]}
    out["lead_lag_vs_dmid"] = ll
    print(f"  TE {dd} ok", flush=True)
    return out


# ---------------------------------------------------------------------------
# agregados multi-dia
# ---------------------------------------------------------------------------
def agrega_pe(out):
    """Mediana diaria do bruto/liq_A/liq_B/alpha por sinal, lado e horizonte."""
    ag = {}
    for nm in NOMES_PE:
        ag[nm] = {}
        for dname in ("fluxo", "fluxo_contra", "ret30", "ret30_contra"):
            ag[nm][dname] = {}
            for h in HORIZ:
                hk = f"h{int(h)}"
                cel = {"bruto": [], "liq_A": [], "liq_B": [], "alpha": [],
                       "acerto": [], "n": []}
                for dd in DIAS:
                    r = (out["por_dia"][dd]["pe"][nm]["direcoes"][dname]["h"][hk]
                         ["bolso_p20"])
                    if r["bruto"]["mean"] is None:
                        continue
                    for key, src in (("bruto", r["bruto"]["mean"]),
                                     ("liq_A", r["liq_A"]["mean"]),
                                     ("liq_B", r["liq_B"]["mean"]),
                                     ("acerto", r["bruto"]["acerto"])):
                        cel[key].append(src)
                    cel["n"].append(r["n"])
                    if r["alpha"] is not None:
                        cel["alpha"].append(r["alpha"])
                if not cel["bruto"]:
                    ag[nm][dname][hk] = {"n_dias": 0}
                    continue
                ag[nm][dname][hk] = {
                    "n_dias": len(cel["bruto"]), "n_tot": int(sum(cel["n"])),
                    "bruto_med_dia": float(np.median(cel["bruto"])),
                    "liq_A_med_dia": float(np.median(cel["liq_A"])),
                    "liq_B_med_dia": float(np.median(cel["liq_B"])),
                    "alpha_med_dia": (float(np.median(cel["alpha"]))
                                      if cel["alpha"] else None),
                    "acerto_med_dia": float(np.median(cel["acerto"])),
                    "dias_pos_bruto": int(sum(1 for x in cel["bruto"] if x > 0)),
                    "dias_pos_liqA": int(sum(1 for x in cel["liq_A"] if x > 0)),
                }
    return ag


def agrega_te(out):
    """TE_corr mediano dos 5 dias por par e lag; sinal dos dias (maj)."""
    sy = {}
    for a in NOMES_TE:
        for b in NOMES_TE:
            if a == b:
                continue
            par = f"{a}->{b}"
            sy[par] = {}
            for lag in LAGS_TE:
                lk = f"lag{lag}"
                vals, cb, zs = [], [], []
                for dd in DIAS:
                    r = out["por_dia"][dd]["te"]["pares"][par][lk]
                    if r["te_corr"] is not None:
                        vals.append(r["te_corr"])
                    if r["te_corr_blocos"] is not None:
                        cb.append(r["te_corr_blocos"])
                    if r["z"] is not None:
                        zs.append(r["z"])
                sy[par][lk] = {
                    "n_dias": len(vals),
                    "corr_med_dia": (None if not vals else float(np.median(vals))),
                    "corr_blocos_med_dia": (None if not cb else float(np.median(cb))),
                    "z_med_dia": (None if not zs else float(np.median(zs))),
                    "dias_pos": int(sum(1 for x in vals if x > 0)),
                    "dias_pos_blocos": int(sum(1 for x in cb if x > 0)),
                }
    return sy


# ---------------------------------------------------------------------------
def main(argv=None):  # noqa: PLR0915
    dias = {}
    for dd in DIAS:
        dias[dd] = prepara_dia(dd)
        c = dias[dd]["c"]
        print(f"carregado {dd}: snaps={c.n} ticks={len(c.ts)} grid={len(dias[dd]['grid'])}",
              flush=True)

    out = {"meta": {
        "dias": list(DIAS), "horiz": list(HORIZ), "m_pe": M_PE, "w_pe": W_PE,
        "m_se": M_SE, "r_se": R_SE, "p20": P20, "lags_te": list(LAGS_TE),
        "k_te": K_TE, "n_nula": N_NULA, "semente": SEMENTE, "cd": CD,
        "fluxo_w": FLUXO_W, "custo_a": S.CUSTO_ATIVO, "custo_b": S.CUSTO_PASSIVO,
        "gap_s": S.GAP_ALERTA_S}, "por_dia": {}}

    for dd in DIAS:
        print(f"\n=== {dd} ===", flush=True)
        out["por_dia"][dd] = {"pe": frente_pe(dias, dd),
                              "te": frente_te(dias, dd)}

    out["pe_agregado"] = agrega_pe(out)
    out["te_agregado_corr"] = agrega_te(out)

    arq = os.path.join(RAIZ, "research", "exp_entropia_te.json")
    with open(arq, "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print(f"\n-> {arq}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
