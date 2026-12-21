from __future__ import annotations

"""Checagem 1 — Fase 4 com regua correta (spread ja embutido -> 2,56).

Revela:
  - n bruto vs n nao-sobreposto (cooldown 300 s, 1 posicao por vez)
  - R_mid 0->100 ms (curto) vs 100 ms->300 s (longo)
  - R_exec entrando em t_tick + 100 ms (latencia MT5)
  - C(1), C(10) de autocorrelacao de sinal por faixa de tamanho

Uso: .venv/bin/python research/checa_fase4_spread.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import sanitizacao as S  # noqa: E402
import exp_fragilidade_volatilidade as E  # noqa: E402

DIAS = E.DIAS
SOD_LO = E.SOD_LO
SOD_HI = E.SOD_HI
FAIXAS = ((1, 1), (2, 5), (6, 20), (21, 50), (51, 10**9))
COOLDOWN_S = 300.0
LAT_MS = 100.0
CUSTO_PASSIVO = S.CUSTO_PASSIVO


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def carrega(dia):
    d = D.le_dia(dia)
    ts = d["ts"]; mid = (d["bid"] + d["ask"]) / 2.0
    lado = d["lado"]; vol = d["vol"]
    bid = d["bid"]; ask = d["ask"]
    sod = np.array([_sod(t) for t in ts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    return ts[sel], mid[sel], bid[sel], ask[sel], lado[sel], vol[sel]


def autocorr(b, c=1):
    b = np.asarray(b, dtype=float)
    if len(b) < 20:
        return float("nan")
    b = b - b.mean()
    v = np.dot(b, b)
    if v <= 0:
        return float("nan")
    return float(np.dot(b[:-c], b[c:]) / v)


def main(argv=None):
    res = {}
    for dia in DIAS:
        ts, mid, bid, ask, lado, vol = carrega(dia)
        n = len(ts)
        res[dia] = {}
        print(f"\n=== {dia} ===")
        for lo, hi in FAIXAS:
            m = (vol >= lo) & (vol <= hi) & (lado != 0)
            idx = np.where(m)[0]
            if len(idx) < 100:
                continue
            eps = np.sign(lado[idx])
            # C(1) e C(10) por faixa (em ticks)
            c1 = autocorr(eps, 1)
            c10 = autocorr(eps, 10)
            # n nao-sobreposto (cooldown 300 s)
            last = -1e18
            keep = []
            for k, i in enumerate(idx):
                if ts[i] - last >= COOLDOWN_S:
                    keep.append(k)
                    last = ts[i]
            kk = np.array(keep, dtype=int)
            # R_mid curto 0->100 ms e longo 100 ms->300 s
            i_ = idx[kk]; e_ = eps[kk]
            j100 = np.searchsorted(ts, ts[i_] + 0.1); j100 = np.clip(j100, 0, n - 1)
            j300 = np.searchsorted(ts, ts[i_] + 0.1 + 300.0); j300 = np.clip(j300, 0, n - 1)
            okc = j100 > i_; okl = j300 > j100
            r_curto = float(np.mean((mid[j100[okc]] - mid[i_[okc]]) * e_[okc])) if okc.sum() else float("nan")
            r_longo = float(np.mean((mid[j300[okl]] - mid[j100[okl]]) * e_[okl])) if okl.sum() else float("nan")
            # R_exec entrando em t_tick + 100 ms
            ie = np.searchsorted(ts, ts[i_] + 0.1); ie = np.clip(ie, 0, n - 1)
            jf = np.searchsorted(ts, ts[ie] + 300.0); jf = np.clip(jf, 0, n - 1)
            pe = np.where(e_ > 0, ask[ie], bid[ie])
            px = np.where(e_ > 0, bid[jf], ask[jf])
            r_exec = float(np.mean((px - pe) * e_))
            res[dia][f"{lo}-{hi}"] = {
                "n_bruto": int(len(idx)), "n_ns": len(kk),
                "C1": c1, "C10": c10,
                "R_mid_100ms": r_curto, "R_mid_100ms_300s": r_longo,
                "R_exec_100ms_300s": r_exec,
                "liq_vs_256": r_exec - CUSTO_PASSIVO,
            }
            print(f"  vol {lo}-{hi if hi < 10**8 else 'inf'}: "
                  f"n={len(idx):7d} ns={len(kk):5d} C1={c1:+.3f} C10={c10:+.3f} "
                  f"Rmid[0-100ms]={r_curto:+6.2f} Rmid[100ms-300s]={r_longo:+6.2f} "
                  f"Rexec(100ms->300s)={r_exec:+6.2f} liq256={r_exec-CUSTO_PASSIVO:+6.2f}")
    # resumo >50
    print("\n=== RESUMO >50 ct (ns, 100ms->300s) ===")
    for dia in DIAS:
        v = res[dia].get("51-1000000000")
        if v:
            print(f"  {dia}: n_ns={v['n_ns']:4d} Rexec={v['R_exec_100ms_300s']:+6.2f} "
                  f"liq256={v['liq_vs_256']:+6.2f}")
    with open(os.path.join(RAIZ, "research",
                           "checa_fase4_spread_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/checa_fase4_spread_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
