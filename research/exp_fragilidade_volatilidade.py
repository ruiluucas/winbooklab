from __future__ import annotations

"""Prioridade 2: fragilidade do book -> volatilidade realizada (1/3/5 min).

Barreiras: barras de volume (500 contratos), sem cruzar gaps > GAP_ALERTA_S,
descarta a barra imediatamente apos lacuna. Janela comum aos 5 dias (09:52:38
a 14:41:57) para nao repetir o artefato de sessao.

Features causais por barra (usando o book ao FIM da barra):
  - beta_kalman: Kalman 1D em dP = beta*MLOFI5 (calibrado: q=var*0.01)
  - depth_l15, depth_l610, slope_l15, slope_l610 (lado do agressor vs oposto)
  - vpin (bucket fixo de volume)
Alvos: RV (realized vol = sqrt(sum dmid^2)) e amplitude (high-low) em
1/3/5 min.

Benchmark HAR-RV: RV_t ~ RV_{t-1} + RV_{t-5..t-1} + RV_{t-22..t-1}, LODO
(treina em 4 dias, testa no omitido). MSE e QLIKE dia a dia.

Uso: .venv/bin/python research/exp_fragilidade_volatilidade.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402
import diagnostico_mlofi_custo as M  # noqa: E402

DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")
VOL_BARRA = 500.0
# janela comum aos 5 dias em segundos do dia (09:52:38 -> 14:41:57)
SOD_LO = 35558.1
SOD_HI = 52917.9
HORIZ = (60, 180, 300)  # 1, 3, 5 min


def _sod(ts):
    """segundos do dia (America/Sao_Paulo, UTC-3) de um epoch."""
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def barras(ts, vol, mid, gaps_l):
    """Barras de volume de `VOL_BARRA` dentro da janela comum.

    Retorna lista de dicts {t0, t1, mid0, mid1, hi, lo, vol, n} e descarta
    barra que comeca depois de lacuna.
    """
    out = []
    acc = 0.0
    t0 = None
    t1 = None
    hi = -1e18
    lo = 1e18
    mid0 = None
    n = 0
    for i in range(len(ts)):
        s = _sod(ts[i])
        if s < SOD_LO or s > SOD_HI:
            continue
        if t0 is None:
            t0 = ts[i]
            mid0 = mid[i]
        elif ts[i] - t1 > S.GAP_ALERTA_S:
            acc = 0.0
            n = 0
            t0 = ts[i]
            t1 = ts[i]
            mid0 = mid[i]
            hi = -1e18
            lo = 1e18
        acc += vol[i]
        n += 1
        t1 = ts[i]
        hi = max(hi, mid[i])
        lo = min(lo, mid[i])
        if acc >= VOL_BARRA:
            out.append({"t0": t0, "t1": t1, "mid0": mid0, "mid1": mid[i],
                        "hi": hi, "lo": lo, "vol": acc, "n": n})
            acc = 0.0
            n = 0
            t0 = None
            hi = -1e18
            lo = 1e18
    return out


def features_por_barra(dia):
    """Monta as features causais e o indexa para os alvos futuros."""
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid_b = (pa[:, 0] + pb[:, 0]) / 2.0
    ts_tick = d["ts"]
    vol_t = d["vol"]
    mid_t = (d["bid"] + d["ask"]) / 2.0
    gaps_l = S.gaps(ts_tick.tolist())

    bars = barras(ts_tick, vol_t, mid_t, gaps_l)
    if len(bars) < 30:
        return None

    # features do book: usar o snapshot mais proximo do fim de cada barra
    idx_b = np.searchsorted(bts, np.array([b["t1"] for b in bars]))
    idx_b = np.clip(idx_b, 0, len(bts) - 1)

    # MLOFI5 e z causal (ja calibrado em diagnostico_mlofi_custo)
    ml5 = M.mlofi5_normalizado(pb, qb, pa, qa)
    ml5 = np.concatenate([[0.0], ml5])[:len(bts)]
    z = M.zscore_causal_nz(ml5, 300)
    # Kalman no beta (do diagnostico anterior): dP = beta * ml5
    dP = np.diff(mid_b)
    n_ = min(len(dP), len(ml5) - 1)
    dP = dP[:n_]
    ml5n = ml5[1:n_ + 1]
    r_b = float(np.var(dP)) or 1.0
    bet, _ = D.kalman_1d(dP, ml5n, q=r_b * 0.01, r=r_b)

    # profundidades L1-5 e L6-10 (cada lado) e inclinacao cumulativa
    qb_l15 = qb[:, :5].sum(axis=1)
    qa_l15 = qa[:, :5].sum(axis=1)
    qb_l610 = qb[:, 5:].sum(axis=1)
    qa_l610 = qa[:, 5:].sum(axis=1)
    dep15 = qb_l15 + qa_l15
    dep610 = qb_l610 + qa_l610
    # inclinacao L1-5: distancia em ticks do L1 ao L5 vs profundidade
    # (preco cai / sobe monotonicamente no lado)
    tick = 5.0
    slope_b15 = np.zeros(len(bts))
    slope_a15 = np.zeros(len(bts))
    for i in range(len(bts)):
        pb1, pb5 = pb[i, 0], pb[i, 4]
        pa1, pa5 = pa[i, 0], pa[i, 4]
        if pb1 > 0 and pb5 > 0:
            gapb = max(1.0, (pb1 - pb5) / tick)
            slope_b15[i] = qb_l15[i] / gapb
        if pa1 > 0 and pa5 > 0:
            gapa = max(1.0, (pa5 - pa1) / tick)
            slope_a15[i] = qa_l15[i] / gapa

    # agressor da barra: lado do ultimo tick (usar o volume compra-venda)
    # reconstruir lado por tick e somar por barra
    lado_t = d["lado"]

    def soma_barra(t0, t1):
        a = np.searchsorted(ts_tick, t0)
        e = np.searchsorted(ts_tick, t1, side="right")
        if e <= a:
            return 0.0
        seg = lado_t[a:e]
        return float((seg > 0).sum() - (seg < 0).sum())

    # VPIN: buckets fixos de volume (usar os mesmos 500 contratos)
    vpin = []
    accv = 0.0
    imb = 0.0
    for b in bars:
        i = int(np.searchsorted(bts, b["t1"]))
        i = min(i, len(bts) - 1)
        lad = soma_barra(b["t0"], b["t1"])
        imb += abs(lad)
        accv += b["vol"]
        vpin.append(imb / accv if accv > 0 else 0.0)

    feats = []
    for k, b in enumerate(bars):
        i = idx_b[k]
        feats.append({
            "t0": b["t0"], "t1": b["t1"],
            "mid0": b["mid0"], "mid1": b["mid1"],
            "hi": b["hi"], "lo": b["lo"],
            "rv_bar": float(abs(b["mid1"] - b["mid0"])),
            "amp": b["hi"] - b["lo"],
            "beta": float(bet[min(i, len(bet) - 1)]),
            "z": float(z[i]) if np.isfinite(z[i]) else 0.0,
            "dep15": float(dep15[i]), "dep610": float(dep610[i]),
            "slope_b15": float(slope_b15[i]), "slope_a15": float(slope_a15[i]),
            "vpin": float(vpin[k]),
            "lado": soma_barra(b["t0"], b["t1"]),
        })
    return feats


def alvos(feats, h_s):
    """RV e amplitude dos proximos h_s segundos (de t1 da barra atual a t1
    da primeira barra que alcanca t1+h). Valida gap dentro da janela."""
    n = len(feats)
    rv = np.full(n, np.nan)
    amp = np.full(n, np.nan)
    t1 = np.array([f["t1"] for f in feats])
    for k in range(n):
        j = int(np.searchsorted(t1, t1[k] + h_s))
        if j >= n:
            continue
        # janela [t1[k], t1[j]] nao pode cruzar lacuna
        if any((t1[m + 1] - t1[m]) > S.GAP_ALERTA_S for m in range(k, j)):
            continue
        # RV = soma dos |dmid|^2 das barras k+1..j
        s = 0.0
        for m in range(k + 1, j + 1):
            s += (feats[m]["mid1"] - feats[m]["mid0"]) ** 2
        rv[k] = np.sqrt(s)
        amp[k] = max(f["hi"] for f in feats[k + 1:j + 1]) - \
            min(f["lo"] for f in feats[k + 1:j + 1])
    return rv, amp


# --------------------------------------------------------------------------
# HAR-RV e comparacao LODO
# --------------------------------------------------------------------------
def har_design(rv, k, use_feat, feat):
    """Design matrix HAR: [1, RV_{t-1}, RV_{t-5..t-1}, RV_{t-22..t-1}, feat]."""
    n = len(rv)
    rows = []
    for i in range(22, n):
        y = rv[i]
        if not np.isfinite(y):
            continue
        x1 = rv[i - 1]
        seg5 = rv[i - 5:i]
        seg22 = rv[i - 22:i]
        if not (np.isfinite(x1) and np.all(np.isfinite(seg5)) and
                np.all(np.isfinite(seg22))):
            continue
        r5 = float(np.mean(seg5))
        r22 = float(np.mean(seg22))
        row = [1.0, x1, r5, r22]
        if use_feat:
            f = feat[i]
            if not np.isfinite(f):
                continue
            row.append(f)
        rows.append((i, row, y))
    return rows


def qlike(y, yhat):
    y = np.maximum(y, 1e-12)
    yhat = np.maximum(yhat, 1e-12)
    return float(np.mean(np.log(yhat) + y / yhat))


def mse(y, yhat):
    return float(np.mean((y - yhat) ** 2))


def lodo(por_dia, feat_name, h_s):
    """LODO: treina em 4 dias, testa no dia omitido. Retorna MSE/QLIKE por dia."""
    out = {}
    for test_day in DIAS:
        rv_list = {d: np.array(por_dia[d]["rv"]) for d in DIAS}
        feat_list = {d: np.array([f[feat_name] for f in por_dia[d]["feats"]])
                     for d in DIAS}
        # montar design por dia
        tr = []
        te = None
        for d in DIAS:
            rows = har_design(rv_list[d], 0, True, feat_list[d])
            if d == test_day:
                te = rows
            else:
                tr.extend(rows)
        if te is None or len(tr) < 10:
            out[test_day] = None
            continue
        X = np.array([r[1] for r in tr])
        y = np.array([r[2] for r in tr])
        Xt = np.array([r[1] for r in te])
        yt = np.array([r[2] for r in te])
        # baseline: sem feature
        Xb = X[:, :-1]
        Xtb = Xt[:, :-1]
        try:
            bb, *_ = np.linalg.lstsq(Xb, y, rcond=None)
            bf, *_ = np.linalg.lstsq(X, y, rcond=None)
        except Exception:
            out[test_day] = None
            continue
        yh_b = np.maximum(Xtb @ bb, 1e-12)
        yh_f = np.maximum(Xt @ bf, 1e-12)
        yt_ = np.maximum(yt, 1e-12)
        out[test_day] = {
            "n_test": len(yt),
            "mse_base": mse(yt_, yh_b), "mse_feat": mse(yt_, yh_f),
            "qlike_base": qlike(yt_, yh_b), "qlike_feat": qlike(yt_, yh_f),
            "coef_feat": float(bf[-1]),
        }
    return out


def main(argv=None):
    por_dia = {}
    for dia in DIAS:
        f = features_por_barra(dia)
        if f is None:
            print(f"{dia}: poucas barras")
            continue
        rv, amp = alvos(f, 60)  # placeholder; recalcular por h abaixo
        por_dia[dia] = {"feats": f}
        print(f"{dia}: {len(f)} barras", flush=True)

    # por horizonte
    res = {}
    for h in HORIZ:
        res[h] = {}
        for dia in DIAS:
            if dia not in por_dia:
                continue
            f = por_dia[dia]["feats"]
            rv, amp = alvos(f, h)
            por_dia[dia]["rv"] = rv.tolist()
            por_dia[dia]["amp"] = amp.tolist()
        for feat in ("beta", "dep15", "dep610", "slope_b15", "slope_a15",
                     "vpin"):
            res[h][feat] = lodo(por_dia, feat, h)
            print(f"\n=== h={h}s feat={feat} ===")
            for d in DIAS:
                r = res[h][feat].get(d)
                if not r:
                    continue
                dm = (r["mse_feat"] / r["mse_base"] - 1) * 100
                dq = (r["qlike_feat"] / r["qlike_base"] - 1) * 100
                print(f"  {d} n={r['n_test']:4d} MSE {r['mse_base']:.4f}->"
                      f"{r['mse_feat']:.4f} ({dm:+.1f}%) QLIKE "
                      f"{r['qlike_base']:.4f}->{r['qlike_feat']:.4f} ({dq:+.1f}%) "
                      f"coef={r['coef_feat']:+.4f}")
    import json as _json
    with open(os.path.join(RAIZ, "research",
                           "exp_fragilidade_volatilidade_2026-12-20.json"),
              "w") as fh:
        _json.dump(res, fh, default=float, indent=1)
    print("\n-> exp_fragilidade_volatilidade_2026-12-20.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
