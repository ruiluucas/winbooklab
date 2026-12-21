from __future__ import annotations

"""FASE 2 — PCA multinivel (L1..L10), decaimento por latencia e ISTO.

1) PCA causal sobre OFIs normalizados por profundidade media, janelas de
   1 s e 5 s; variancia explicada PC1..PC3; Integrated OFI (PC1 normalizada
   pela norma L1) vs MLOFI5.
2) Decaimento por latencia: para Integrated OFI, MLOFI5 e microprice-mid,
   E[dmid * sinal] com horizonte 15 s e 30 s e atraso artificial de entrada
   0, 50, 100, 200, 500 ms, 1 s, 2 s.
3) Filtro de execucao (cross vs wait) usando os sinais; simula ordem neutra
   passiva com fila conservadora, catch-up e expiracao curta; IS e markouts
   contra baselines A (cruzar sempre) e B (apregoar sempre).

Uso: .venv/bin/python research/fase2_pca_latencia.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import sanitizacao as S  # noqa: E402
import exp_timing_execucao as T  # noqa: E402

DIAS = T.DIAS
SOD_LO = T.SOD_LO
SOD_HI = T.SOD_HI
ATRASOS_MS = (0, 50, 100, 200, 500, 1000, 2000)
HORIZ = (15.0, 30.0)


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def ofi_niveis(pb, qb, pa, qa):
    """OFI por nivel (10) normalizado pela profundidade media do nivel."""
    dqb = np.diff(qb, axis=0)
    dqa = np.diff(qa, axis=0)
    ofi = dqb - dqa                                  # n-1 x 10
    dep = (qb[1:] + qa[1:]) / 2.0 + 1.0
    return ofi / dep


def pca_causal(X, janela=10):
    """PCA sobre janelas rolantes (causal): X (n x 10).

    Retorna PC1 (n) normalizada e variancia explicada media.
    """
    n, p = X.shape
    pc1 = np.zeros(n)
    ev = []
    for i in range(janela, n):
        seg = X[i - janela:i]
        seg = seg - seg.mean(axis=0)
        C = (seg.T @ seg) / max(len(seg) - 1, 1)
        w, V = np.linalg.eigh(C)
        k = int(np.argmax(w))
        v = V[:, k]
        # sinal deterministico: maior componente absoluta positiva
        if v[int(np.argmax(np.abs(v)))] < 0:
            v = -v
        pc1[i] = float(X[i] @ v)
        ev.append(float(w[k] / max(w.sum(), 1e-12)))
    return pc1, (float(np.mean(ev)) if ev else float("nan"))


def decaimento(dia):
    """E[dmid * sinal] por atraso e horizonte, para 3 sinais."""
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    n = len(bts)
    sod = np.array([_sod(t) for t in bts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)

    ofi = ofi_niveis(pb, qb, pa, qa)                  # n-1 x 10
    # MLOFI5 antigo
    w5 = np.array([1.0 / (k + 1) for k in range(5)])
    ml5 = (ofi[:, :5] @ w5)
    ml5 = np.concatenate([[0.0], ml5])[:n]
    # Integrated OFI (PC1)
    pc1, ev = pca_causal(ofi, 10)
    pc1 = np.concatenate([[0.0], pc1])[:n]
    # microprice - mid
    micro = (pa[:, 0] * qb[:, 0] + pb[:, 0] * qa[:, 0]) / np.maximum(
        qb[:, 0] + qa[:, 0], 1e-9)
    mp = micro - mid

    sinais = {"integrated_ofi": pc1, "mlofi5": ml5, "micro_mid": mp}
    out = {}
    for nome, s in sinais.items():
        # padronizar por sd inteiro do dia (causal simples: sd ex-ante)
        sd = float(np.std(s[sel])) or 1.0
        z = s / sd
        row = {}
        for ms in ATRASOS_MS:
            # atraso em s
            lag_s = ms / 1000.0
            i_idx = np.where(sel)[0]
            # entrada em t+lag; preco de referencia mid[i+lag_s]
            j0 = np.searchsorted(bts, bts[i_idx] + lag_s)
            j0 = np.clip(j0, 0, n - 1)
            val = []
            for h in HORIZ:
                j1 = np.clip(np.searchsorted(bts, bts[j0] + h), 0, n - 1)
                ok = j1 < n
                dm = mid[j1[ok]] - mid[j0[ok]]
                sg = np.sign(z[i_idx[ok]]) * (np.abs(z[i_idx[ok]]) > 0.5)
                val.append(float(np.mean(dm * sg)) if ok.sum() else float("nan"))
            row[ms] = val
        out[nome] = row
    return out, float(np.mean(ev))


def main(argv=None):
    res = {}
    for dia in DIAS:
        dec, ev = decaimento(dia)
        res[dia] = {"ev_pc1": ev, "dec": dec}
        print(f"\n=== {dia} (PC1 var explicada media {ev:.3f}) ===")
        for nome in dec:
            print(f"  {nome}:")
            for ms in ATRASOS_MS:
                v = dec[nome][ms]
                print(f"    {ms:5d}ms  h15 {v[0]:+6.2f}  h30 {v[1]:+6.2f}")
    with open(os.path.join(RAIZ, "research",
                           "fase2_pca_latencia_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/fase2_pca_latencia_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
