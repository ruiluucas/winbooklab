from __future__ import annotations

"""ML tabular regularizado em barras continuas de 30 s e 60 s (WINZ26, 5 pregoes).

Tarefa (Agente 10):
  - Barras continuas de tempo (30 s, 60 s) que NAO cruzam lacuna >
    GAP_ALERTA_S (3,0 s) nem a fronteira de sessao: barra [t0, t1] valida se
    tem dados, nenhuma lacuna > GAP dentro e fronteira sem lacuna.
  - Features CAUSAIS no fechamento da barra (ultimo snapshot <= t1):
      beta_CKS (slope causal do OFI L1 sobre dP, janela 120 barras), acf1 do
      retorno da barra (janela 60), OFI CKS L1..L5 normalizado pela
      profundidade, PC2 (perfil de volume dos 10 niveis ASK+BID), RV_60s,
      spread medio da barra, delta_mid da barra, hora_do_dia (sin/cos) e
      proporcoes de volume P_{A,i}, P_{B,i} nos 10 niveis.
  - Benchmarks: Logistic L1 (proximal, sem sklearn) e Ridge logit (L2) sobre
    as mesmas features. LightGBM raso NAO disponivel no .venv (sem lightgbm
    nem sklearn) -> substituido por um GBDT raso equivalente (depth=3,
    100 arvores, lr=0.05) em numpy puro, declarado no relatorio.
  - Alvo: retorno em 60/180/300 s do fechamento da barra (AUC sobre sign(y);
    PnL sobre o retorno).
  - LODO 5 folds com embargo igual ao horizonte: treino = 4 dias, teste = 1
    dia, e cada barra de teste e' comparada com o treino deslocado (nenhuma
    barra de treino com fim >= inicio do teste - h). Datas sao disjuntas, o
    embargo e' verificado explicitamente por tempo.
  - Metrica: AUC OOS com IC bootstrap 95%% (semente 42), top 10 features
    (|coef| medio do L1), PnL liquido A/B do decil extremo (top 10%% |score|,
    lado = sign(score)) vs controle pareado (moeda justa, semente 42).
  - Custo: research/sanitizacao.py (CUSTO_ATIVO=7.56, CUSTO_PASSIVO=2.56).

Uso: env -u PYTHONPATH .venv/bin/python research/exp_ml_barras_continuas.py
Saida: research/exp_ml_barras_continuas.json
"""
import json
import os
import sys
import time

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import cache_loader as C  # noqa: E402
import sanitizacao as S  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402

DIAS = C.DIAS
PASSOS = (30.0, 60.0)
HORIZONTES = (60.0, 180.0, 300.0)
GAP = S.GAP_ALERTA_S
CUSTO_A, CUSTO_B = S.CUSTO_ATIVO, S.CUSTO_PASSIVO
SEED = 42
FEAT_NAMES = (
    ["beta_CKS", "acf1", "ofi_l1", "ofi_l2", "ofi_l3", "ofi_l4", "ofi_l5",
     "pc2", "rv_60s", "spread", "dmid", "hora_sin", "hora_cos"]
    + [f"pa_{k}" for k in range(10)]
    + [f"pb_{k}" for k in range(10)]
)


# --------------------------------------------------------------------------
# Barras continuas
# --------------------------------------------------------------------------
def _barra_valida(d, t0, t1):
    """Barra [t0, t1] sem lacuna > GAP dentro e na fronteira."""
    if t1 <= t0 or t0 < d.bts[0] or t1 > d.bts[-1]:
        return False
    a = int(np.searchsorted(d.bts, t0, side="left"))
    b = int(np.searchsorted(d.bts, t1, side="left"))
    if b <= a + 1 or b >= len(d.bts):
        return False
    seg = d.bts[a:b]
    if len(seg) < 3 or seg[-1] - seg[0] < 0.5 * (t1 - t0):
        return False
    if (np.diff(seg) > GAP).any():
        return False
    if a > 0 and seg[0] - d.bts[a - 1] > GAP:
        return False
    if d.bts[b] - seg[-1] > GAP:
        return False
    return True


def barras(d, passo):
    """Barras continuas de `passo` s: tuplas (t0, t1, i0, i1)."""
    out = []
    t = float(np.ceil(d.bts[0] / passo) * passo)
    while t + passo <= d.bts[-1]:
        if _barra_valida(d, t, t + passo):
            i0 = int(np.searchsorted(d.bts, t, side="left"))
            i1 = int(np.searchsorted(d.bts, t + passo, side="left")) - 1
            out.append((t, t + passo, i0, i1))
        t += passo
    return out


def _ofi_seg(pb, qb, pa, qa, i, j, k):
    """OFI CKS L1..Lk somado nas transicoes i..j (inclusive)."""
    s = D.ofi_nivel(pb[i:j + 1], qb[i:j + 1], pa[i:j + 1], qa[i:j + 1], k)
    return float(np.sum(s))


def _features_barra(d, bs):
    """Matriz (n, nfeat) de features causais no fechamento de cada barra."""
    n = len(bs)
    pb, qb, pa, qa = d.pb, d.qb, d.pa, d.qa
    mid = d.mid
    nf = len(FEAT_NAMES)
    X = np.full((n, nf), np.nan, dtype=np.float64)
    i0a = np.array([b[2] for b in bs], dtype=int)
    i1a = np.array([b[3] for b in bs], dtype=int)
    r_bar = np.diff(mid[i1a], prepend=mid[i0a[0]]) if n else np.array([])
    for k in range(n):
        i, j = int(i1a[k]), int(i0a[k])
        if i < 1:
            continue
        prof5 = (qb[j:i + 1, :5].sum() + qa[j:i + 1, :5].sum()) / 2.0
        pden = float(prof5.mean()) if prof5.size else 0.0
        pden = pden if pden > 0 else 1.0
        X[k, 2] = _ofi_seg(pb, qb, pa, qa, j, i, 1) / pden
        for lev in range(2, 6):
            X[k, 1 + lev] = _ofi_seg(pb, qb, pa, qa, j, i, lev) / pden
        w0 = max(0, k - 120)
        if k - w0 >= 8:
            dp = mid[i1a[w0:k + 1]] - mid[i0a[w0:k + 1]]
            of = X[w0:k + 1, 2]
            ok = np.isfinite(of) & np.isfinite(dp)
            if ok.sum() >= 8 and np.std(of[ok]) > 0:
                X[k, 0] = float(np.cov(of[ok], dp[ok])[0, 1] / np.var(of[ok]))
        w0 = max(0, k - 60)
        if k - w0 >= 8:
            X[k, 1] = D.acf1(r_bar[w0:k])
        prof_a, prof_b = qa[i, :10], qb[i, :10]
        tot = prof_a.sum() + prof_b.sum()
        if tot > 0:
            conc = np.concatenate([prof_a, prof_b]) / tot
            X[k, 7] = float(np.sum(conc * (np.arange(20) / 20.0 - 0.5)))
        w0 = max(0, k - 6)
        if k - w0 >= 3:
            X[k, 8] = float(np.std(r_bar[w0:k]) * np.sqrt(len(r_bar[w0:k])))
        sp = pa[j:i + 1, 0] - pb[j:i + 1, 0]
        X[k, 9] = float(np.mean(sp))
        X[k, 10] = float(mid[i] - mid[max(0, j - 1)])
        sod = C._sod(d.bts[i])
        X[k, 11] = np.sin(2 * np.pi * sod / 86400.0)
        X[k, 12] = np.cos(2 * np.pi * sod / 86400.0)
        if tot > 0:
            X[k, 13:23] = prof_a / tot
            X[k, 23:33] = prof_b / tot
    return X


def _sem_gap(d, ta, tb):
    a = int(np.searchsorted(d.bts, ta, side="left"))
    b = int(np.searchsorted(d.bts, tb, side="left"))
    if b >= len(d.bts) or b <= a:
        return False
    seg = d.bts[a:b + 1]
    return not (np.diff(seg) > GAP).any()


def _alvo(d, bs, h):
    """Retorno forward mid->mid em h s do fechamento; NaN se sem destino.

    A janela [t_close, t_close+h] nao pode cruzar lacuna > GAP.
    """
    n = len(bs)
    y = np.full(n, np.nan)
    t_close = np.array([b[1] for b in bs], dtype=float)
    i1 = np.array([b[3] for b in bs], dtype=int)
    for k in range(n):
        t = t_close[k]
        j = int(np.searchsorted(d.bts, t + h, side="left"))
        if j < len(d.bts) and _sem_gap(d, t, t + h):
            y[k] = float(d.mid[j] - d.mid[i1[k]])
    return y


# --------------------------------------------------------------------------
# Modelos em numpy puro (sem sklearn/lightgbm no .venv)
# --------------------------------------------------------------------------
def padroniza(Xtr, Xte):
    mu = np.nanmean(Xtr, axis=0)
    sd = np.nanstd(Xtr, axis=0)
    mu = np.where(np.isfinite(mu), mu, 0.0)
    sd = np.where(sd > 1e-12, sd, 1.0)
    a = np.where(np.isfinite(Xtr), Xtr, mu)
    b = np.where(np.isfinite(Xte), Xte, mu)
    return (a - mu) / sd, (b - mu) / sd


def _sig(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def logit_l1(X, y, l1=0.001, iters=120):
    """Logistic L1 (proximal/ISTA, passo 4/p, gradiente medio)."""
    n, p = X.shape
    w = np.zeros(p)
    b = 0.0
    for _ in range(iters):
        pr = _sig(X @ w + b)
        g = X.T @ (pr - y) / n
        gb = float((pr - y).mean())
        w = w - 4.0 * (g + 1e-4 * w) / max(p, 1)
        w = np.sign(w) * np.maximum(np.abs(w) - l1, 0.0)
        b -= 0.05 * gb
    return w, b


def ridge_logit(X, y, lam=1.0, iters=120):
    n, p = X.shape
    w = np.zeros(p)
    b = 0.0
    for _ in range(iters):
        pr = _sig(X @ w + b)
        g = X.T @ (pr - y) / n + lam * w / n
        gb = float((pr - y).mean())
        w -= 4.0 * g / max(p, 1)
        b -= 0.05 * gb
    return w, b


def _gini(y):
    return len(y) * y.var()


def _best_split(X, y, min_leaf, qs):
    """Melhor corte (j, th) por variancia em quantis; vetorizado por feature."""
    n = len(y)
    tot = y.sum()
    tot2 = (y * y).sum()
    base = tot2 - tot * tot / n
    best = None
    for j in range(X.shape[1]):
        col = X[:, j]
        qs_ = np.unique(np.quantile(col, np.linspace(0.05, 0.95, qs)))
        for th in qs_:
            m = col <= th
            nl = int(m.sum())
            nr = n - nl
            if nl < min_leaf or nr < min_leaf:
                continue
            sl = float(y[m].sum())
            sl2 = float((y[m] * y[m]).sum())
            g = base - (sl2 - sl * sl / nl) - ((tot2 - sl2) - (tot - sl) ** 2 / nr)
            if best is None or g > best[0]:
                best = (g, j, float(th), m)
    return best


def _stump_fit(X, y, depth, min_leaf=50, qs=8):
    """Arvore rasa por corte em quantis; minimiza variancia (MSE)."""
    if depth == 0 or len(y) < 2 * min_leaf or float(y.std()) == 0:
        return {"leaf": float(y.mean())}
    best = _best_split(X, y, min_leaf, qs)
    if best is None:
        return {"leaf": float(y.mean())}
    _, j, th, m = best
    return {"j": j, "th": th, "l": _stump_fit(X[m], y[m], depth - 1, min_leaf, qs),
            "r": _stump_fit(X[~m], y[~m], depth - 1, min_leaf, qs)}


def _tree_pred(no, X):
    if "leaf" in no:
        return np.full(len(X), no["leaf"])
    m = X[:, no["j"]] <= no["th"]
    out = np.empty(len(X))
    if m.any():
        out[m] = _tree_pred(no["l"], X[m])
    if (~m).any():
        out[~m] = _tree_pred(no["r"], X[~m])
    return out


def _tree_newton(no, X, resid):
    """Reajusta cada folha ao residuo (media do gradiente z = (y-pr)/h)."""
    if "leaf" in no:
        return {"leaf": float(resid.mean()) if len(resid) else 0.0}
    m = X[:, no["j"]] <= no["th"]
    out = {"j": no["j"], "th": no["th"]}
    out["l"] = _tree_newton(no["l"], X[m], resid[m]) if m.any() else no["l"]
    out["r"] = _tree_newton(no["r"], X[~m], resid[~m]) if (~m).any() else no["r"]
    return out


def gbdt_raso(X, y, depth=3, n_est=100, lr=0.05, min_leaf=50):
    """Gradient boosting logit raso (substituto do LightGBM raso).

    Target de regressao = gradiente NEGATIVO z = (y - pr) / (pr*(1-pr)),
    arvore raso por quantis, encolhimento lr. E' a variante raso do
    boosting logit, nao o LightGBM nativo.
    """
    f0 = float(np.clip(y.mean(), 1e-4, 1 - 1e-4))
    F = np.full(len(y), np.log(f0 / (1 - f0)))
    trees = []
    for _ in range(n_est):
        pr = _sig(F)
        h = np.maximum(pr * (1 - pr), 1e-6)
        z = (y - pr) / h
        t = _stump_fit(X, z, depth, min_leaf=min_leaf, qs=8)
        t = _tree_newton(t, X, z)
        trees.append(t)
        F += lr * _tree_pred(t, X)
    return f0, trees, lr


def gbdt_pred(model, X):
    f0, trees, lr = model
    F = np.full(len(X), np.log(f0 / (1 - f0)))
    for t in trees:
        F += lr * _tree_pred(t, X)
    return _sig(F)


def auc(y, s):
    y = np.asarray(y, dtype=float)
    s = np.asarray(s, dtype=float)
    if len(y) < 10 or len(np.unique(y)) < 2:
        return float("nan")
    o = np.argsort(s)
    r = np.empty(len(s))
    r[o] = np.arange(1, len(s) + 1)
    n1 = float(y.sum())
    n0 = float(len(y) - n1)
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def boot_ic_auc(y, s, n=200, seed=SEED):
    rng = np.random.default_rng(seed)
    a = []
    m = len(y)
    for _ in range(n):
        idx = rng.integers(0, m, m)
        v = auc(y[idx], s[idx])
        if np.isfinite(v):
            a.append(v)
    if len(a) < 5:
        return None, None
    a = np.asarray(a)
    return float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))


# --------------------------------------------------------------------------
# PnL do decil extremo vs controle pareado
# --------------------------------------------------------------------------
def pnl_bloco(d, bs, sc, h, seed=SEED):
    """PnL liquido A/B do decil extremo |score| e controle pareado."""
    sc = np.asarray(sc, dtype=float)
    ok = np.isfinite(sc)
    if ok.sum() < 10:
        return {"n_decil": 0}
    thr = float(np.percentile(np.abs(sc[ok]), 90))
    sel = np.where(ok & (np.abs(sc) >= thr))[0]
    t_close = np.array([b[1] for b in bs])
    rng = np.random.default_rng(seed)
    br, la, lb, ctr = [], [], [], []
    for k in sel:
        lado = 1 if sc[k] >= 0 else -1
        t = t_close[k]
        j0 = int(np.searchsorted(d.bts, t + 0.1, side="left"))
        if j0 >= len(d.bts):
            continue
        p_ask, p_bid = float(d.pa[j0, 0]), float(d.pb[j0, 0])
        ent = p_ask if lado > 0 else p_bid
        jh = int(np.searchsorted(d.bts, t + 0.1 + h, side="left"))
        if jh >= len(d.bts) or not _sem_gap(d, t + 0.1, t + 0.1 + h):
            continue
        mkh = float(d.mid[jh])
        bruto = (mkh - ent) * lado
        br.append(bruto)
        la.append(bruto - CUSTO_A)
        lb.append(bruto - CUSTO_B)
        lc = 1 if rng.random() < 0.5 else -1
        en_c = p_ask if lc > 0 else p_bid
        ctr.append((mkh - en_c) * lc)
    out = {"n_decil": int(len(br)), "thr": thr,
           "bruto": float(np.mean(br)) if br else None,
           "liq_A": float(np.mean(la)) if la else None,
           "liq_B": float(np.mean(lb)) if lb else None,
           "sd_bruto": float(np.std(br, ddof=1)) if len(br) > 1 else None,
           "acerto": float(np.mean(np.asarray(br) > 0)) if br else None,
           "ctrl_bruto": float(np.mean(ctr)) if ctr else None,
           "ctrl_liq_A": float(np.mean(ctr) - CUSTO_A) if ctr else None,
           "ctrl_liq_B": float(np.mean(ctr) - CUSTO_B) if ctr else None,
           "n_ctrl": int(len(ctr))}
    if out["sd_bruto"] and out["n_decil"]:
        out["se_bruto"] = out["sd_bruto"] / np.sqrt(out["n_decil"])
    return out


def _top_feat(coefs):
    c = np.asarray(coefs)
    idx = np.argsort(np.abs(c))[::-1][:10]
    return [{"feat": FEAT_NAMES[i], "coef": float(c[i])} for i in idx]


# --------------------------------------------------------------------------
# LODO 5 folds (4->1) com embargo igual ao horizonte
# --------------------------------------------------------------------------
def _dados(passo, h, cache_dia):
    """(d, bs, X, y) por dia, reaproveitando o cache de features."""
    out = {}
    for dia in DIAS:
        d, bs, X = cache_dia[dia][passo]
        y = _alvo(d, bs, h)
        out[dia] = (d, bs, X, y)
    return out


def _purga(tr_t, te_t0, te_t1, h):
    """Indices de treino cuja janela [t, t+h] nao invade o bloco de teste.

    Embargo do horizonte: descarta treino com fim de alvo >= te_t0 - h e
    inicio <= te_t1 + h (a barra de treino e o alvo dela nao podem tocar o
    periodo de teste LODO).
    """
    t = np.asarray(tr_t, dtype=float)
    return np.where((t + h <= te_t0) | (t >= te_t1 + h))[0]


def fold_lodo(passo, h, cache_dia):  # noqa: PLR0915
    """LODO 5 folds para (passo, h)."""
    t0 = time.time()
    data = _dados(passo, h, cache_dia)
    fold = {}
    coefs_l1, coefs_rd = [], []
    for td in DIAS:
        d, bs, X, y = data[td]
        print(f"  {td}: {len(bs)} barras", flush=True)
        te_t0 = float(bs[0][0]) if bs else 0.0
        te_t1 = float(bs[-1][1]) if bs else 0.0
        tr_X, tr_y, tr_t = [], [], []
        for od in DIAS:
            if od == td:
                continue
            _, _, Xo, yo = data[od]
            tr_X.append(Xo)
            tr_y.append(yo)
            tr_t.append(np.array([b[1] for b in data[od][1]], dtype=float))
        Xtr = np.vstack(tr_X)
        ytr = np.concatenate(tr_y)
        tt = np.concatenate(tr_t)
        ok = np.isfinite(ytr) & np.all(np.isfinite(Xtr), axis=1)
        ok = ok & np.isin(np.arange(len(ok)), _purga(tt, te_t0, te_t1, h))
        if ok.sum() < 500:
            fold[td] = {"n": int(ok.sum()), "erro": "poucos dados"}
            continue
        Xtr, ytr = Xtr[ok], (ytr[ok] > 0).astype(float)
        Xs, Xte = padroniza(Xtr, X)
        wl, bl = logit_l1(Xs, ytr, l1=0.001)
        wr, br = ridge_logit(Xs, ytr, lam=1.0)
        coefs_l1.append(wl)
        coefs_rd.append(wr)
        sc_l = Xte @ wl + bl
        sc_r = Xte @ wr + br
        okt = np.isfinite(y) & np.all(np.isfinite(X), axis=1)
        yb = (y[okt] > 0).astype(float)
        res = {"n": int(okt.sum()), "n_train": int(len(ytr)),
               "decil_l1": pnl_bloco(d, bs, sc_l, h, seed=SEED),
               "decil_ridge": pnl_bloco(d, bs, sc_r, h, seed=SEED),
               "decil_direc": pnl_bloco(d, bs, X[:, 2], h, seed=SEED)}
        for nome, sc in (("l1", sc_l), ("ridge", sc_r)):
            a = auc(yb, sc[okt])
            lo, hi = boot_ic_auc(yb, sc[okt])
            res[f"auc_{nome}"] = a
            res[f"ic_{nome}"] = [lo, hi]
        if h == 60.0 and passo == 60.0:
            model = gbdt_raso(Xs, ytr, depth=3, n_est=100, lr=0.05)
            sc_g = gbdt_pred(model, Xte)
            res["auc_gbdt"] = auc(yb, sc_g[okt])
            lo, hi = boot_ic_auc(yb, sc_g[okt])
            res["ic_gbdt"] = [lo, hi]
            res["decil_gbdt"] = pnl_bloco(d, bs, sc_g, h, seed=SEED)
        fold[td] = res
    return {"por_dia": fold,
            "agregado": _agrega(fold),
            "top10_l1": _top_feat(np.mean(coefs_l1, axis=0)) if coefs_l1 else [],
            "top10_ridge": _top_feat(np.mean(coefs_rd, axis=0)) if coefs_rd else [],
            "seg": round(time.time() - t0, 1)}


def _agrega(fold):
    """Media entre os 5 folds (AUC e PnL por modelo)."""
    out = {}
    for mod in ("l1", "ridge", "direc"):
        if mod == "direc":
            dk = "decil_direc"
            aucs = []
        else:
            dk = f"decil_{mod}"
            aucs = [r.get(f"auc_{mod}") for r in fold.values()
                    if r.get(f"auc_{mod}") is not None]
        if not aucs and mod != "direc":
            continue
        vals = [r.get(dk, {}) for r in fold.values()]
        n = sum(v.get("n_decil", 0) for v in vals)
        agg = {"auc_media": float(np.mean(aucs)) if aucs else None,
               "n_total": int(n)}
        for campo in ("liq_A", "liq_B", "bruto", "ctrl_liq_A", "ctrl_liq_B",
                      "acerto"):
            a = [v.get(campo) for v in vals if v.get(campo) is not None]
            agg[campo] = float(np.mean(a)) if a else None
        nn = [v.get("n_decil", 0) for v in vals if v.get("n_decil")]
        if nn:
            agg["pnl_pond"] = {
                c: float(sum((v.get(c) or 0) * v.get("n_decil", 0)
                             for v in vals) / sum(nn))
                for c in ("liq_A", "liq_B", "bruto", "ctrl_liq_B")}
        out[mod] = agg
    if "gbdt" in fold.get(DIAS[0], {}) or any("decil_gbdt" in r for r in fold.values()):
        g = [r for r in fold.values() if "decil_gbdt" in r]
        aucs = [r.get("auc_gbdt") for r in g if r.get("auc_gbdt") is not None]
        agg = {"auc_media": float(np.mean(aucs)) if aucs else None}
        for c in ("liq_A", "liq_B", "bruto", "ctrl_liq_B"):
            a = [r["decil_gbdt"].get(c) for r in g
                 if r["decil_gbdt"].get(c) is not None]
            agg[c] = float(np.mean(a)) if a else None
        out["gbdt"] = agg
    return out


def _cache_dias():
    """Carrega cada dia uma vez: {dia: {passo: (d, bs, X)}}."""
    cache = {}
    for dia in DIAS:
        d = C.carrega(dia)
        cache[dia] = {}
        for passo in PASSOS:
            bs = barras(d, passo)
            cache[dia][passo] = (d, bs, _features_barra(d, bs))
        print(f"  cache {dia}: " + " ".join(
            f"{int(p)}s={len(cache[dia][p][1])}" for p in PASSOS), flush=True)
    return cache


def main(argv=None):  # noqa: PLR0915
    out = {"config": {"passos": PASSOS, "horizontes": HORIZONTES,
                      "custos": {"ativo": CUSTO_A, "passivo": CUSTO_B},
                      "features": FEAT_NAMES, "seed": SEED,
                      "biblioteca": "numpy puro (sem sklearn/lightgbm no .venv)"},
           "resultados": {}}
    cache = _cache_dias()
    for passo in PASSOS:
        for h in HORIZONTES:
            chave = f"p{int(passo)}_h{int(h)}"
            print(f"[{chave}] rodando LODO...", flush=True)
            out["resultados"][chave] = fold_lodo(passo, h, cache)
    with open(os.path.join(RAIZ, "research", "exp_ml_barras_continuas.json"),
              "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("-> research/exp_ml_barras_continuas.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
