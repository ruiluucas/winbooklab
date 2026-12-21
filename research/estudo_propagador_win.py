from __future__ import annotations

"""Estudo 2: fisica do propagador (Bouchaud) e efeito de horario no WIN.

Ticks sanitizados (BUY|SELL=0, sem cruzar gap > 3s).
  C(l) = E[eps_{t+l} eps_t]                 autocorrelacao do sinal
  R(l) = E[(P_{t+l} - P_t) eps_t]           funcao de resposta de preco
em ticks (l=1,5,10,25,50,100,250,500,1000,2500,5000) e em tempo
(1,5,15,30,60,180,300,600 s).
Quebra por dia e por janela: 10:00-10:45 (abertura Ibov a vista) vs
12:00-14:30 (meio do dia).

Runs de agressao do mesmo sinal: razao impacto permanente / impacto de pico.

Uso: .venv/bin/python research/estudo_propagador_win.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402

DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")
SOD_LO = 35558.1
SOD_HI = 52917.9
LAGS_TICK = (1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000)
LAGS_S = (1, 5, 15, 30, 60, 180, 300, 600)
JANELAS = {"10:00-10:45": (36000.0, 38700.0),
           "12:00-14:30": (43200.0, 52200.0)}


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def carrega(dia):
    d = D.le_dia(dia)
    ts = d["ts"]; mid = (d["bid"] + d["ask"]) / 2.0
    lado = d["lado"]; vol = d["vol"]
    sod = np.array([_sod(t) for t in ts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    return ts[sel], mid[sel], lado[sel], vol[sel], sod[sel]


def resposta(ts, mid, eps, lags, by_time=False, idx_sub=None):
    """C(l) e R(l) em amostra de subindices (para l em ticks ou segundos).

    eps: sinal +-1 (lado do tick), 0 fora.
    by_time=False: deslocamento de indice l; by_time=True: l em segundos.
    """
    n = len(ts)
    eps = eps.astype(float)
    out_c, out_r = [], []
    if by_time:
        for l in lags:
            j = np.searchsorted(ts, ts + l)
            j = np.clip(j, 0, n - 1)
            valid = (j > np.arange(n)) & (eps != 0) & (eps[j] != 0)
            if valid.sum() < 10:
                out_c.append(float("nan")); out_r.append(float("nan")); continue
            a = eps[valid]; b = eps[j[valid]]
            out_c.append(float(np.mean(a * b)))
            out_r.append(float(np.mean((mid[j[valid]] - mid[valid]) * a)))
    else:
        m = n - lags[-1] if lags else 0
        for l in lags:
            if l >= n:
                out_c.append(float("nan")); out_r.append(float("nan")); continue
            a = eps[:n - l]; b = eps[l:]
            valid = (a != 0) & (b != 0)
            if valid.sum() < 10:
                out_c.append(float("nan")); out_r.append(float("nan")); continue
            out_c.append(float(np.mean(a[valid] * b[valid])))
            out_r.append(float(np.mean((mid[l:][valid] - mid[:n - l][valid]) * a[valid])))
    return out_c, out_r


def runs(ts, mid, eps):
    """Runs de agressao consecutiva do mesmo sinal (proxy de metaordens).

    Para cada run (comprimento >=2), mede impacto de pico (max |mid-mid0|
    durante a run) e impacto permanente (mid no fim da run + 1 lag - mid0).
    Retorna razao permanente/pico por direcao.
    """
    n = len(eps)
    i = 0
    ratios = []
    while i < n:
        if eps[i] == 0:
            i += 1
            continue
        j = i
        while j + 1 < n and eps[j + 1] == eps[i]:
            j += 1
        if j - i + 1 >= 2 and j < n - 1:
            s = eps[i]
            mid0 = mid[i]
            r = (mid[i:j + 1] - mid0) * s
            pico = float(np.max(r))
            perm = float((mid[j + 1] - mid0) * s)
            if pico > 0:
                ratios.append((j - i + 1, perm / pico))
        i = j + 1
    if not ratios:
        return None
    L = np.array([x[0] for x in ratios])
    Q = np.array([x[1] for x in ratios])
    return {"n_runs": len(ratios), "med_len": float(np.median(L)),
            "ratio_med": float(np.median(Q)),
            "ratio_mean": float(np.mean(Q))}


def main(argv=None):
    res = {}
    for dia in DIAS:
        ts, mid, lado, vol, sod = carrega(dia)
        eps = np.where(lado > 0, 1.0, np.where(lado < 0, -1.0, 0.0))
        c_t, r_t = resposta(ts, mid, eps, LAGS_TICK, by_time=False)
        c_s, r_s = resposta(ts, mid, eps, LAGS_S, by_time=True)
        print(f"\n=== {dia} ticks={len(ts)} ===")
        print("  l(ticks): " + " ".join(f"{l}:C{c:+.3f}/R{r:+.2f}"
                                        for l, c, r in zip(LAGS_TICK, c_t, r_t) if np.isfinite(c)))
        print("  l(s)    : " + " ".join(f"{l}:C{c:+.3f}/R{r:+.2f}"
                                        for l, c, r in zip(LAGS_S, c_s, r_s) if np.isfinite(c)))
        # janelas
        jan = {}
        for nome, (a, b) in JANELAS.items():
            sel = (sod >= a) & (sod <= b)
            if sel.sum() < 500:
                jan[nome] = None
                continue
            ct, rt = resposta(ts[sel], mid[sel], eps[sel], LAGS_TICK)
            cs, rs = resposta(ts[sel], mid[sel], eps[sel], LAGS_S, by_time=True)
            jan[nome] = {"c_tick": ct, "r_tick": rt, "c_s": cs, "r_s": rs,
                         "n": int(sel.sum())}
            print(f"  {nome} n={sel.sum()}: R1t={rt[0]:+.2f} R100t={rt[5]:+.2f} "
                  f"R500t={rt[7]:+.2f} | C1t={ct[0]:+.3f} C100t={ct[5]:+.3f}")
        rr = runs(ts, mid, eps)
        print(f"  runs: {rr}")
        res[dia] = {"c_tick": c_t, "r_tick": r_t, "c_s": c_s, "r_s": r_s,
                    "janelas": jan, "runs": rr, "n": int(len(ts))}
    with open(os.path.join(RAIZ, "research",
                           "estudo_propagador_win_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/estudo_propagador_win_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
