from __future__ import annotations

"""Teste de CONTINUACAO de runs (seguir pressao persistente, nao dar fade).

Run = sequencia consecutiva de ticks com o mesmo lado (agressao), len >= 2.
Entrada: imediatamente apos o fim do run, no lado do run (compra se run de
compra), executada a mercado (ask) ou no mid. Horizonte 5/15/30/60/180/300s.
Cooldown 30 s entre entradas; controle pareado por horario (bucket 30 min).

Quebra por:
  - percentil de volume do run (p50-p90, p90-p95, >= p95)
  - COMPRA vs VENDA
  - janela 10:00-10:45 vs 12:00-14:30
Compara retorno bruto executavel contra CUSTO_ATIVO = 7,56 e CUSTO_PASSIVO
= 2,56.

Uso: .venv/bin/python research/estudo_runs_continuacao.py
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
HORIZ = (5.0, 15.0, 30.0, 60.0, 180.0, 300.0)
COOLDOWN_S = 30.0
JANELAS = {"10:00-10:45": (36000.0, 38700.0),
           "12:00-14:30": (43200.0, 52200.0)}


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def carrega(dia):
    d = D.le_dia(dia)
    ts = d["ts"]
    mid = (d["bid"] + d["ask"]) / 2.0
    bid = d["bid"]; ask = d["ask"]
    lado = d["lado"]; vol = d["vol"]
    sod = np.array([_sod(t) for t in ts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    return ts[sel], mid[sel], bid[sel], ask[sel], lado[sel], vol[sel], sod[sel]


def runs(ts, lado, vol):  # noqa: PLR0912
    """Lista de runs (idx_fim, lado, vol_run, len)."""
    n = len(lado)
    out = []
    i = 0
    while i < n:
        if lado[i] == 0:
            i += 1
            continue
        j = i
        while j + 1 < n and lado[j + 1] == lado[i]:
            j += 1
        if j - i + 1 >= 2:
            out.append((int(j), int(lado[i]), float(vol[i:j + 1].sum()),
                        int(j - i + 1)))
        i = j + 1
    return out


def main(argv=None):
    res = {}
    for dia in DIAS:
        ts, mid, bid, ask, lado, vol, sod = carrega(dia)
        rr = runs(ts, lado, vol)
        if not rr:
            continue
        vol_runs = np.array([r[2] for r in rr])
        p50, p90, p95 = np.percentile(vol_runs, [50, 90, 95])
        # entradas com cooldown
        entries = []
        last = -1e18
        for j, ld, vv, ln in rr:  # noqa: PLR0912
            if j + 1 >= len(ts):
                continue
            t = ts[j + 1]
            if t - last < COOLDOWN_S:
                continue
            last = t
            # retorno executavel: compra no ask, venda no bid
            pe = ask[j + 1] if ld > 0 else bid[j + 1]
            rets = {}
            for h in HORIZ:
                k = int(np.searchsorted(ts, t + h))
                k = min(k, len(ts) - 1)
                px = bid[k] if ld > 0 else ask[k]
                rets[h] = float((px - pe) * ld)
            entries.append({"t": t, "lado": ld, "vrun": vv,
                            "bucket": int((t // 1800) % 48), "ret": rets})
        res[dia] = {"n_runs": len(rr), "n_entries": len(entries),
                    "p50": float(p50), "p90": float(p90), "p95": float(p95),
                    "entries": entries}
        print(f"\n=== {dia}: runs={len(rr)} entradas={len(entries)} "
              f"vol p50={p50:.0f} p90={p90:.0f} p95={p95:.0f} ===")
        for nome, sel_ in (("p50-p90", lambda v, _p=(p50, p90, p95): _p[0] <= v <= _p[1]),
                           ("p90-p95", lambda v, _p=(p50, p90, p95): _p[1] < v <= _p[2]),
                           (">=p95", lambda v, _p=(p50, p90, p95): v > _p[2])):
            v = [e for e in entries if sel_(e["vrun"])]
            if not v:
                continue
            m = [float(np.mean([e["ret"][h] for e in v])) for h in HORIZ]
            print(f"  {nome:8s} n={len(v):4d} " +
                  " ".join(f"{h:.0f}s:{x:+6.2f}" for h, x in zip(HORIZ, m)))
        for ld, lbl in ((+1, "COMPRA"), (-1, "VENDA")):
            v = [e for e in entries if e["lado"] == ld]
            if not v:
                continue
            m = [float(np.mean([e["ret"][h] for e in v])) for h in HORIZ]
            print(f"  {lbl:8s} n={len(v):4d} " +
                  " ".join(f"{h:.0f}s:{x:+6.2f}" for h, x in zip(HORIZ, m)))
        for wn, (a, b) in JANELAS.items():
            v = [e for e in entries if a <= e["t"] <= b]
            if not v:
                continue
            m = [float(np.mean([e["ret"][h] for e in v])) for h in HORIZ]
            print(f"  {wn:12s} n={len(v):4d} " +
                  " ".join(f"{h:.0f}s:{x:+6.2f}" for h, x in zip(HORIZ, m)))

    with open(os.path.join(RAIZ, "research",
                           "estudo_runs_continuacao_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/estudo_runs_continuacao_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
