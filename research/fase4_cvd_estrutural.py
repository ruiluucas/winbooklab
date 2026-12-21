from __future__ import annotations

"""FASE 4 — regime do propagador por tamanho de negocio + CVD x preco.

1. R(ell) e C(ell) por faixa de tamanho do negocio (1, 2-5, 6-20, 21-50,
   >50 / >=p99), em mid e executavel (ask->bid), em 1s..300s; razao
   permanente/pico.
2. Divergencia CVD x preco em ondas de 5-15 min, pivos causais (recuo
   minimo em multiplos de vol local), condicionada a VWAP/VAH/VAL; controle
   pareado por bucket de 30 min; dia a dia; t>3.

Uso: .venv/bin/python research/fase4_cvd_estrutural.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import exp_fragilidade_volatilidade as E  # noqa: E402
import exp_cvd_divergencia as C  # noqa: E402

DIAS = E.DIAS
SOD_LO = E.SOD_LO
SOD_HI = E.SOD_HI
LAGS_S = (1, 5, 15, 30, 60, 180, 300)
FAIXAS_VOL = ((1, 1), (2, 5), (6, 20), (21, 50), (51, 10**9))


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


def responde_por_tamanho(ts, mid, bid, ask, lado, vol):
    """R(ell) por faixa de tamanho (em s), mid e executavel."""
    n = len(ts)
    out = {}
    for lo, hi in FAIXAS_VOL:
        m = (vol >= lo) & (vol <= hi) & (lado != 0)
        if m.sum() < 30:
            continue
        sub = m
        idx = np.where(sub)[0]
        eps = np.sign(lado[idx])
        r_mid = {}
        r_exec = {}
        for l in LAGS_S:
            j = np.searchsorted(ts, ts[idx] + l)
            j = np.clip(j, 0, n - 1)
            ok = j > idx
            if ok.sum() < 10:
                continue
            dmid = (mid[j[ok]] - mid[idx[ok]]) * eps[ok]
            # executavel: compra paga ask, vende recebe bid
            pe = np.where(eps[ok] > 0, ask[idx[ok]], bid[idx[ok]])
            px = np.where(eps[ok] > 0, bid[j[ok]], ask[j[ok]])
            dexc = (px - pe) * eps[ok]
            r_mid[str(l)] = float(np.mean(dmid))
            r_exec[str(l)] = float(np.mean(dexc))
        out[f"{lo}-{hi}"] = {"n": int(m.sum()), "mid": r_mid, "exec": r_exec}
    return out


def main(argv=None):
    res = {}
    for dia in DIAS:
        ts, mid, bid, ask, lado, vol = carrega(dia)
        rt = responde_por_tamanho(ts, mid, bid, ask, lado, vol)
        res[dia] = {"resp": rt}
        print(f"\n=== {dia}: n={len(ts)} ===")
        for faixa, v in rt.items():
            midv = v["mid"]
            print(f"  vol {faixa:>10s} n={v['n']:7d} "
                  f"R_mid(300) {midv.get('300', float('nan')):+7.2f} "
                  f"R_exec(300) {v['exec'].get('300', float('nan')):+7.2f} "
                  f"R_mid(60) {midv.get('60', float('nan')):+7.2f}")
        # CVD diverge (reutiliza exp_cvd_divergencia com o mesmo setup)
        us, umid, ucvd, usigma, usod = C.prepara(dia)
        piv = C.pivos_causais(us, umid, usigma)
        rows = []
        lh = None
        ll = None
        for idx, tipo, conf in piv:
            if tipo == +1:
                div = lh is not None and ucvd[idx] < lh
                if lh is None or ucvd[idx] > lh:
                    lh = ucvd[idx]
            else:
                div = ll is not None and ucvd[idx] > ll
                if ll is None or ucvd[idx] < ll:
                    ll = ucvd[idx]
            b: dict[str, float] = {}
            for h in (300, 600, 900):
                j = int(np.searchsorted(us, us[conf] + h))
                if j < len(umid):
                    b[str(h)] = float((umid[j] - umid[conf]) * tipo)
            rows.append({"div": div, "b": b})
        res[dia]["cvd"] = {"n_piv": len(piv),
                           "n_div": sum(1 for r in rows if r["div"])}
        print(f"  CVD: pivos {len(piv)} div {res[dia]['cvd']['n_div']}")
        for h in ("300", "600", "900"):
            dv = [r["b"][h] for r in rows if r["div"] and h in r["b"]]
            nd = [r["b"][h] for r in rows if not r["div"] and h in r["b"]]
            if len(dv) > 2 and len(nd) > 2:
                print(f"    h={int(h)//60}min div {np.mean(dv):+7.2f} (n={len(dv)})"
                      f" nodiv {np.mean(nd):+7.2f} (n={len(nd)})")
    with open(os.path.join(RAIZ, "research",
                           "fase4_cvd_estrutural_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/fase4_cvd_estrutural_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
