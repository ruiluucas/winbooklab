from __future__ import annotations

"""P5: divergencia estrutural CVD x preco em ondas de 5-15 min.

Pivo ESTRITAMENTE CAUSAL: extremo confirmado apenas depois de um recuo
minimo delta medido por volatilidade local (sem usar extremo futuro).
CVD acumulado desde o ultimo pivo (BUY|SELL simultaneos = lado 0).
Divergencia: no pivo de alta, preco faz maximo mas CVD nao confirma
(CVD_pivo < CVD do pivo anterior) ou CVD alto sem novo preco; analogo na
baixa.

Retorno no mid em 3/5/10 min apos o pivo (causal, a partir do instante do
pivo), com controle pareado por bucket de 30 min.

Uso: .venv/bin/python research/exp_cvd_divergencia.py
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
HORIZ = (180, 300, 600)     # 3, 5, 10 min
DELTA_MIN_PTS = 120.0       # recuo minimo para confirmar pivo (onda 5-15 min)
MIN_SEP_S = 180.0           # separacao minima entre pivos consecutivos
JAN_VOL = 300.0             # janela da vol local (s)


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def prepara(dia):
    d = D.le_dia(dia)
    ts = d["ts"]
    mid = (d["bid"] + d["ask"]) / 2.0
    vol = d["vol"]
    lado = d["lado"]
    sod = np.array([_sod(t) for t in ts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    ts, mid, vol, lado, sod = ts[sel], mid[sel], vol[sel], lado[sel], sod[sel]
    # CVD incremental: soma volume assinado (lado 0 = neutro)
    dcvd = np.where(lado > 0, vol, np.where(lado < 0, -vol, 0.0))
    cvd = np.cumsum(dcvd)
    # vol local (desvio dos retornos em janela de 300 s)
    dm = np.diff(mid, prepend=mid[0])
    sigma = np.zeros(len(mid))
    for i in range(len(mid)):
        j = np.searchsorted(ts, ts[i] - JAN_VOL)
        seg = dm[j:i + 1]
        sigma[i] = seg.std() if len(seg) > 5 else 0.0
    return ts, mid, cvd, sigma, sod


def pivos_causais(ts, mid, sigma, delta_pts=DELTA_MIN_PTS,
                  min_sep_s=MIN_SEP_S):
    """Pivos confirmados por recuo delta (causal, sem extremo futuro).

    Retorna lista de (idx_pivo, tipo, idx_conf) onde tipo=+1 maximo, -1
    minimo. O pivo e' confirmado em idx_conf > idx_pivo; o instante de
    decisao e' idx_conf (sem look-ahead). Exige separacao minima
    `min_sep_s` entre pivos (ondas de 5-15 min, nao ruido de 30 s).
    """
    out = []
    ext_i = 0
    ext_v = mid[0]
    trend = 0
    t_last = -1e18
    for i in range(1, len(mid)):
        need = max(delta_pts, sigma[i])
        if trend >= 0:
            if mid[i] > ext_v:
                ext_v = mid[i]
                ext_i = i
            elif ext_v - mid[i] >= need:
                if ts[i] - t_last >= min_sep_s:
                    out.append((ext_i, +1, i))
                    t_last = ts[i]
                trend = -1
                ext_v = mid[i]
                ext_i = i
        else:
            if mid[i] < ext_v:
                ext_v = mid[i]
                ext_i = i
            elif mid[i] - ext_v >= need:
                if ts[i] - t_last >= min_sep_s:
                    out.append((ext_i, -1, i))
                    t_last = ts[i]
                trend = +1
                ext_v = mid[i]
                ext_i = i
    return out


def main(argv=None):
    res = {}
    for dia in DIAS:
        ts, mid, cvd, sigma, sod = prepara(dia)
        piv = pivos_causais(ts, mid, sigma)
        if len(piv) < 5:
            print(f"{dia}: poucos pivos ({len(piv)})")
            continue
        # classificar divergencia: no pivo de alta, CVD no pivo < CVD do pivo
        # de alta anterior -> nao confirmou (divergencia)
        rows = []
        last_high_cvd = None
        last_low_cvd = None
        for idx, tipo, conf in piv:
            if tipo == +1:
                div = (last_high_cvd is not None and cvd[idx] < last_high_cvd)
                if last_high_cvd is None or cvd[idx] > last_high_cvd:
                    last_high_cvd = cvd[idx]
            else:
                div = (last_low_cvd is not None and cvd[idx] > last_low_cvd)
                if last_low_cvd is None or cvd[idx] < last_low_cvd:
                    last_low_cvd = cvd[idx]
            buckets = {}
            for h in HORIZ:
                j = int(np.searchsorted(ts, ts[conf] + h))
                if j >= len(mid):
                    continue
                buckets[h] = float((mid[j] - mid[conf]) * tipo)
            rows.append({"t_conf": float(ts[conf]), "tipo": tipo,
                         "div": div, "ret": dict(buckets),
                         "bucket30": int((ts[conf] - ts[0]) // 1800)})
        res[dia] = {"n_pivos": len(piv), "rows": rows}
        print(f"\n=== {dia}: {len(piv)} pivos ===")
        for h in HORIZ:
            dv = [r["ret"][h] for r in rows if r["div"] and h in r["ret"]]
            nd = [r["ret"][h] for r in rows if (not r["div"]) and h in r["ret"]]
            def s(a):
                a = np.asarray(a, dtype=float)
                return (f"n={len(a)} mean={a.mean():+.2f} se={a.std(ddof=1)/np.sqrt(len(a)):.2f}"
                        if len(a) > 1 else f"n={len(a)}")
            print(f"  +{h//60}min  div: {s(dv)} | nodiv: {s(nd)}")
    with open(os.path.join(RAIZ, "research",
                           "exp_cvd_divergencia_2026-12-20.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/exp_cvd_divergencia_2026-12-20.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
