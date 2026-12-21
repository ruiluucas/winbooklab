from __future__ import annotations

"""Reconciliacao do mk1 (timeouts 1..30 s sem catch-up) e analise do
`mk1 = -1.39 -> +1.54` reportado.

DEFINICAO usada antes (check_mk0.py):
  para cada expiracao E in {1,2,5,10,30} s, a ordem passiva e' armada em
  t0 ao preco p_ent = bid0 (compra) / ask0 (venda) e SEM catch-up:
    - fill = a fila conservadora esvazia (cruzamento de preco OU consumo
      da fila por volume no proprio preco) dentro de [t0, t0+E);
    - so contam os fills; quem nao preenche sai da amostra;
    - mk1 = (mid[t0+1s] - p_ent) * lado  -> MEDIA sobre TODOS os fills
      do bucket E (inclusive os que preencheram antes de t0+1s).
  Ou seja, o mk1 de E=30s e' a media de (mid[t0+1] - p_ent) sobre quem
  preencheu em [0,30s] — NAO o markout a +1s DEPOIS do fill. E' por isso
  que ele "melhora" com E: os fills tardios (d > 1s) ja' tem mid[t0+1]
  diferente do p_ent, e a amostra cresce.

Correcao: marcar por faixas DISJUNTAS de latencia de fill
  d in [0,1), [1,2), [2,5), [5,10), [10,30]  (s)
e, para cada faixa, medir o markout a partir do preco executado em
  +1s, +5s, +30s, +60s  (t_exec = t_fill, markout = (mid[t_fill+h]-p_ent)*lado).

Fonte: ticks + book (L1), fila conservadora via ultimo preco negociado.
Uso: .venv/bin/python research/reconcilia_mk1.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import exp_timing_execucao as T  # noqa: E402
import sanitizacao as S  # noqa: E402

DIAS = T.DIAS
SOD_LO = T.SOD_LO
SOD_HI = T.SOD_HI
TIMEOUT_S = 30.0
FAIXAS = ((0.0, 1.0), (1.0, 2.0), (2.0, 5.0), (5.0, 10.0), (10.0, 30.0))
HORIZ = (1.0, 5.0, 30.0, 60.0)
CUSTO_PASSIVO = S.CUSTO_PASSIVO


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def simula_dia(dia):
    """Grade neutra de 30 s; ordem passiva em L1; walk da fila ate' 30 s.

    Retorna lista de dicts: {t0, lado, p_ent, t_fill, lat, mid0,
    mk[h]} (h em HORIZ, medido a partir de t_fill).
    """
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    bid = pb[:, 0]
    ask = pa[:, 0]
    ts_tick = d["ts"]
    vol = d["vol"]
    lado_t = d["lado"]
    ult = d["last"]
    sod = np.array([_sod(t) for t in bts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    idx_grade = np.where(sel)[0]
    # grade determinista: primeiro snapshot de cada bucket de 30 s
    seen = set()
    g = []
    for i in idx_grade.astype(int):
        b = int((sod[i] - SOD_LO) // 30.0)
        if b in seen:
            continue
        seen.add(b)
        g.append(int(i))
    out = []
    for k, i in enumerate(g):
        lado = +1 if k % 2 == 0 else -1
        t0 = float(bts[i])
        p_ent = float(bid[i] if lado > 0 else ask[i])
        q_frente = float(qb[i, 0] if lado > 0 else qa[i, 0])
        a_t = int(np.searchsorted(ts_tick, t0))
        e_t = int(np.searchsorted(ts_tick, t0 + TIMEOUT_S))
        q = q_frente
        t_fill = None
        for m in range(a_t, e_t):
            j = int(np.searchsorted(bts, ts_tick[m]))
            j = min(j, len(bts) - 1)
            if lado > 0 and bid[j] < p_ent:
                t_fill = float(ts_tick[m]); break
            if lado < 0 and ask[j] > p_ent:
                t_fill = float(ts_tick[m]); break
            if ult[m] == p_ent:
                if lado > 0 and lado_t[m] < 0:
                    q -= float(vol[m])
                elif lado < 0 and lado_t[m] > 0:
                    q -= float(vol[m])
            if q <= 0:
                t_fill = float(ts_tick[m]); break
        if t_fill is None:
            continue
        lat = t_fill - t0
        mk = {}
        for h in HORIZ:
            j = int(np.searchsorted(bts, t_fill + h))
            j = min(j, len(bts) - 1)
            mk[h] = float((mid[j] - p_ent) * lado)
        out.append({"t0": t0, "lado": lado, "p_ent": p_ent, "lat": lat,
                    "mk": mk, "k": k, "i": i})
    return out, len(g)


def main(argv=None):
    res = {}
    for dia in DIAS:
        fills, n_grade = simula_dia(dia)
        res[dia] = {"n_grade": n_grade, "n_fill": len(fills), "faixas": {}}
        print(f"\n=== {dia}: grade={n_grade} fills_ate_30s={len(fills)} "
              f"({100*len(fills)/max(n_grade,1):.0f}%) ===")
        print(f"  {'faixa':>12s} {'n':>4s} {'%':>5s} "
              + " ".join(f"{'mk'+str(int(h)):>7s}" for h in HORIZ))
        for a, b in FAIXAS:
            v = [x for x in fills if a <= x["lat"] < b]
            if not v:
                continue
            mks = [float(np.mean([x["mk"][h] for x in v])) for h in HORIZ]
            print(f"  [{a:4.0f},{b:4.0f})s {len(v):4d} "
                  f"{100*len(v)/max(n_grade,1):5.1f} "
                  + " ".join(f"{m:+7.2f}" for m in mks))
            res[dia]["faixas"][f"{a:.0f}-{b:.0f}"] = {
                "n": len(v), "pct": 100 * len(v) / max(n_grade, 1),
                "mk": {str(int(h)): mks[idx] for idx, h in enumerate(HORIZ)},
            }
        # reconciliacao: mk1 "acumulado" do E=30 (todos fills [0,30s]) = ?
        all_v = fills
        if all_v:
            ac = float(np.mean([x["mk"][1.0] for x in all_v]))
            print(f"  (mk1 acumulado E=30s, como antes: {ac:+.2f}; "
                  f"mk1 por faixa acima)")
            res[dia]["mk1_acumulado_30s"] = ac

    with open(os.path.join(RAIZ, "research",
                           "reconcilia_mk1_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/reconcilia_mk1_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
