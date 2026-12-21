from __future__ import annotations

"""Estudo 3: paredes em L2-L10 e fisica de LVN vs HVN.

Paredes profundas (BID 1..9 / ASK 11..19):
  - evento: aumento subito de fila > p99 do proprio dia, causal, cooldown
    30 s no mesmo lado/nivel.
  - desfecho em 60 s: (a) consumida/atravessada (preco cruzou o nivel),
    (b) rejeitou o preco (tocou e voltou), (c) cancelada antes do toque.
  - deslocamento medio do mid em +15s / +60s por dia.

LVN vs HVN:
  - SessionProfile causal (so o passado ate t, janela 30 min).
  - percentis de volume por preco -> LVN (< p10), HVN (> p90).
  - mede |dP|/dt e |dP|/V quando o preco atravessa LVN vs HVN/POC.
  - controle por bucket de 30 min, dia a dia.

Uso: .venv/bin/python research/estudo_l2_e_vp.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402

DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")
SOD_LO = 35558.1
SOD_HI = 52917.9
COOLDOWN_S = 30.0
HORIZ = (15, 60)


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def prepara(dia):
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    sod = np.array([_sod(t) for t in bts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    return bts[sel], pb[sel], qb[sel], pa[sel], qa[sel], mid[sel]


def paredes(dia):  # noqa: PLR0912
    bts, pb, qb, pa, qa, mid = prepara(dia)
    n = len(bts)
    out = []
    # variacao de fila por nivel (1..9) e lado
    for lado_lbl, q, is_bid in (("bid", qb, True), ("ask", qa, False)):
        dq = np.diff(q, axis=0)          # n-1 x 10
        for lvl in range(1, 10):
            v = dq[:, lvl]
            if len(v) < 50:
                continue
            p99 = float(np.percentile(v, 99))
            if p99 <= 0:
                continue
            cand = np.where(v > p99)[0]
            last_t = -1e18
            for i in cand:
                t = bts[i + 1]
                if t - last_t < COOLDOWN_S:
                    continue
                last_t = t
                p_lvl = pb[i + 1, lvl] if is_bid else pa[i + 1, lvl]
                # desfecho em 60 s
                j = int(np.searchsorted(bts, t + 60))
                j = min(j, n - 1)
                if j <= i + 1:
                    continue
                seg_b = pb[i + 2:j + 1, 0]
                seg_a = pa[i + 2:j + 1, 0]
                if len(seg_b) == 0:
                    continue
                if is_bid:
                    atrav = (seg_a < p_lvl).any() if False else (seg_b < p_lvl).any()
                    tocou = (seg_b <= p_lvl).any()
                else:
                    atrav = (seg_a > p_lvl).any()
                    tocou = (seg_a >= p_lvl).any()
                # cancelada: fila voltou ao normal antes do toque
                if atrav:
                    desf = "atravessada"
                elif tocou:
                    desf = "rejeitou"
                else:
                    desf = "cancelada"
                m15 = int(np.searchsorted(bts, t + 15)); m15 = min(m15, n - 1)
                m60 = j
                out.append({
                    "t": float(t), "lado": lado_lbl, "nivel": lvl,
                    "desf": desf,
                    "d15": float(mid[m15] - mid[i + 1]),
                    "d60": float(mid[m60] - mid[i + 1]),
                })
    return out


def perfil_causal(ts, mid, vol, janela_s=1800.0):
    """SessionProfile causal: para cada tick, volume por preco nos ultimos
    30 min (so passado). Retorna lista de (p_atual, p10, p90, poc).

    Implementacao O(n) amostral: mantem um histograma por bin (5 pts) na
    janela deslizante e recomputa quantis a cada 30 s (em vez de todo tick).
    """
    n = len(ts)
    bins = np.round(mid / 5.0).astype(int)
    bmin = int(bins.min()); bmax = int(bins.max())
    nb = bmax - bmin + 1
    hist = np.zeros(nb)
    out = [None] * n
    i0 = 0
    last_refresh = -1e18
    for i in range(n):
        hist[bins[i] - bmin] += vol[i]
        while i0 < i and ts[i0] < ts[i] - janela_s:
            hist[bins[i0] - bmin] -= vol[i0]
            i0 += 1
        if len(ts) and (ts[i] - last_refresh >= 30.0 or i == n - 1):
            last_refresh = ts[i]
            tot = hist.sum()
            if tot > 0 and (i - i0 + 1) >= 50:
                c = np.cumsum(hist) / tot
                nz = np.nonzero(hist)[0]
                if len(nz) > 0:
                    u = nz + bmin
                    a = hist[nz]
                    def preco_q(qv):
                        k = int(np.searchsorted(c[nz], qv))
                        k = min(k, len(nz) - 1)
                        return float(u[k] * 5.0)
                    p10 = preco_q(0.10); p90 = preco_q(0.90)
                    poc = float(u[int(np.argmax(a))] * 5.0)
                    out[i] = (float(mid[i]), p10, p90, poc)
                    # preencher os proximos ticks com o mesmo perf (refresh 30s)
                    # (tratado no loop: repetir ate novo refresh)
    # propagar o ultimo perfil valido para ticks entre refreshs
    last = None
    for i in range(n):
        if out[i] is not None:
            last = out[i]
        elif last is not None and i > 0:
            out[i] = (float(mid[i]), last[1], last[2], last[3])
    return out


def lvn_hvn(dia):
    d = D.le_dia(dia)
    ts = d["ts"]; mid = (d["bid"] + d["ask"]) / 2.0
    vol = d["vol"]
    sod = np.array([_sod(t) for t in ts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    ts, mid, vol, sod = ts[sel], mid[sel], vol[sel], sod[sel]
    prof = perfil_causal(ts, mid, vol)
    # atravessar nivel: usa preco do tick seguinte (1 passo)
    rows = []
    for i in range(1, len(ts) - 1):
        pr = prof[i]
        if pr is None:
            continue
        p, p10, p90, poc = pr
        # preco cruzou para outro bin?
        b0 = int(round(mid[i - 1] / 5.0)); b1 = int(round(mid[i] / 5.0))
        if b0 == b1:
            continue
        # classificacao do nivel do preco atual
        if p <= p10:
            classe = "LVN"
        elif p >= p90:
            classe = "HVN"
        else:
            continue
        # impacto por janela: |dP| acumulado / volume acumulado nos 30 s
        # (a razao por tick individual e' degenerada: dp=5/vol=2 = 2.5)
        j = int(np.searchsorted(ts, ts[i] + 30))
        j = min(j, len(ts) - 1)
        if j <= i:
            continue
        dp_win = float(abs(mid[j] - mid[i]))
        v_win = float(vol[i:j + 1].sum())
        if v_win <= 0:
            continue
        rows.append({"t": ts[i], "classe": classe,
                     "dp": dp_win,
                     "dt": float(ts[j] - ts[i]),
                     "vol": v_win,
                     "bucket": int(sod[i] // 1800)})
    return rows


def main(argv=None):
    res = {}
    for dia in DIAS:
        pw = paredes(dia)
        if not pw:
            print(f"{dia}: sem paredes")
            continue
        from collections import Counter
        c = Counter(x["desf"] for x in pw)
        tot = len(pw)
        print(f"\n=== {dia}: paredes={tot} ===")
        print("  desfecho: " + " ".join(
            f"{k}={v}({100*v/tot:.0f}%)" for k, v in c.most_common()))
        for k in ("atravessada", "rejeitou", "cancelada"):
            v = [x for x in pw if x["desf"] == k]
            if v:
                print(f"  {k:12s} n={len(v):4d} d15={np.mean([x['d15'] for x in v]):+6.2f} "
                      f"d60={np.mean([x['d60'] for x in v]):+6.2f}")
        lv = lvn_hvn(dia)
        cl = Counter(x["classe"] for x in lv)
        print(f"  LVN/HVN: " + " ".join(f"{k}={v}" for k, v in cl.items()))
        for k in ("LVN", "HVN"):
            v = [x for x in lv if x["classe"] == k]
            if v:
                dp = np.array([x["dp"] for x in v])
                dt_ = np.array([x["dt"] for x in v])
                vv = np.array([x["vol"] for x in v])
                print(f"  {k}: n={len(v)} |dP|/dt med={np.median(dp/np.maximum(dt_,1e-9)):.2f} "
                      f"|dP|/V med={np.median(dp/np.maximum(vv,1e-9)):.4f}")
        res[dia] = {"n_paredes": tot, "desf": dict(c),
                    "lv": dict(cl)}
    with open(os.path.join(RAIZ, "research",
                           "estudo_l2_e_vp_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/estudo_l2_e_vp_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
