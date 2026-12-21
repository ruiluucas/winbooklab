from __future__ import annotations

"""Auditoria de vazamento de janela em P2 (fragilidade -> RV) + HAR disjunto.

DEFEITO CONFIRMADO no exp_fragilidade_volatilidade.py:
  alvos() define rv[k] = soma das barras k+1..j (janela (t1[k], t1[k]+h]).
  har_design() usa RV_{t-1} = rv[i-1], cuja janela e' (t1[i-1], t1[i-1]+h],
  que comeca ANTES de t1[i] e contem a barra i. Medido: 99,5% das barras da
  janela de rv[i] estao dentro da janela de rv[i-1]. O R2 OOS 0,9956 e' isso.

CORRECAO:
  Amostragem NAO SOBREPOSTA: observacoes a cada passo >= H segundos
  (escolhe o primeiro indice com t1[i] >= t1[prev] + H). Cada janela futura
  (t1[i], t1[i]+H] e' disjunta da anterior; o historico usa apenas rv de
  janelas ja fechadas antes de t1[i].

  Design: y_i = RV_fut (t1[i], t1[i]+H]; regressores = RV das 3 janelas
  anteriores NAO sobrepostas (r_{i-1}, r_{i-2}, r_{i-3}) e a feature causal
  no instante t1[i] (beta, dep15, slope, vpin).

LODO 4->1, MSE e R2 OOS por dia. Placebo com feature embaralhada.

Uso: .venv/bin/python research/audita_p2_vazamento.py [--h 60 180 300]
"""
import argparse
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402
import exp_fragilidade_volatilidade as E  # noqa: E402

DIAS = E.DIAS
HORIZ = (60, 180, 300)


def amostra_disjunta(t1, h):
    """Indices i com janelas futuras (t1[i], t1[i]+h] disjuntas.

    Escolhe o proximo i tal que t1[i] >= t1[prev] + h (pelo relogio, nao
    por indice: as barras tem duracao irregular).
    """
    out = []
    last = -1e18
    for i in range(len(t1)):
        if t1[i] >= last + h:
            out.append(i)
            last = t1[i]
    return out


def constroi(dia, h):
    """Observacoes disjuntas: janela futura + lags nao sobrepostos + feat."""
    f = E.features_por_barra(dia)
    if f is None:
        return None
    t1 = np.array([x["t1"] for x in f])
    rv, amp = E.alvos(f, h)
    idx = amostra_disjunta(t1, h)
    # manter so indices com rv valido e com >=3 lags validos anteriores
    ks = [k for k in idx if np.isfinite(rv[k])]
    rows = []
    for pos in range(3, len(ks)):
        k = ks[pos]
        seg = [rv[ks[pos - d]] for d in (1, 2, 3)]
        if not all(np.isfinite(x) for x in seg):
            continue
        rows.append({
            "i": k,
            "y": float(rv[k]),
            "y_amp": float(amp[k]),
            "lags": [float(x) for x in seg],
            # feature no instante t1[k] (causal: usa o snapshot <= t1[k])
            "beta": f[k]["beta"],
            "dep15": f[k]["dep15"],
            "dep610": f[k]["dep610"],
            "slope_b15": f[k]["slope_b15"],
            "slope_a15": f[k]["slope_a15"],
            "vpin": f[k]["vpin"],
        })
    return rows


def lodo_disjunto(por_dia, feat_name, use_amp=False):
    """LODO com observacoes nao sobrepostas (blocos de 3 lags)."""
    out = {}
    for test_day in DIAS:
        tr = []
        te = []
        for d in DIAS:
            rows = por_dia.get(d)
            if not rows:
                continue
            for r in rows:
                row = [1.0] + r["lags"] + [r[feat_name]]
                y = r["y_amp"] if use_amp else r["y"]
                if d == test_day:
                    te.append((row, y))
                else:
                    tr.append((row, y))
        if not te or len(tr) < 10:
            out[test_day] = None
            continue
        X = np.array([r[0] for r in tr])
        y = np.array([r[1] for r in tr])
        Xt = np.array([r[0] for r in te])
        yt = np.array([r[1] for r in te])
        Xb = X[:, :-1]
        Xtb = Xt[:, :-1]
        bb, *_ = np.linalg.lstsq(Xb, y, rcond=None)
        bf, *_ = np.linalg.lstsq(X, y, rcond=None)
        yb = Xtb @ bb
        yf = Xt @ bf
        ss = np.var(yt)
        out[test_day] = {
            "n": len(yt),
            "r2_base": float(1 - np.mean((yt - yb) ** 2) / ss) if ss > 0 else None,
            "r2_feat": float(1 - np.mean((yt - yf) ** 2) / ss) if ss > 0 else None,
            "mse_base": float(np.mean((yt - yb) ** 2)),
            "mse_feat": float(np.mean((yt - yf) ** 2)),
            "coef_feat": float(bf[-1]),
            "delta_pct": float((np.mean((yt - yf) ** 2) /
                                np.mean((yt - yb) ** 2) - 1) * 100),
        }
    return out


def main(argv=None):  # noqa: PLR0912
    ap = argparse.ArgumentParser()
    ap.add_argument("--h", nargs="*", type=int, default=list(HORIZ))
    args = ap.parse_args(argv)

    print("=== AUDITORIA: sobreposicao das janelas (h=60, 2026-12-08) ===")
    f = E.features_por_barra("2026-12-08")
    t1 = np.array([x["t1"] for x in f])
    rv, _ = E.alvos(f, 60)
    k = 1000
    ja = int(np.searchsorted(t1, t1[k] + 60))
    jb = int(np.searchsorted(t1, t1[k - 1] + 60))
    inter = max(0, min(ja, jb) - max(k + 1, k - 1 + 1) + 1)
    print(f"  janela rv[{k}]  : barras {k+1}..{ja}")
    print(f"  janela rv[{k-1}]: barras {k}..{jb}")
    print(f"  sobreposicao: {inter} de {ja-(k+1)+1} barras "
          f"({100*inter/(ja-k):.1f}%)  -> vazamento")

    res = {}
    for h in args.h:
        por_dia = {}
        for d in DIAS:
            por_dia[d] = constroi(d, h)
        print(f"\n=== h={h}s — amostra DISJUNTA ===")
        for d in DIAS:
            rows = por_dia[d]
            print(f"  {d}: n_obs={len(rows) if rows else 0} "
                  f"(amostragem nao sobreposta)")
        api = {}
        for feat in ("beta", "dep15", "dep610", "slope_b15", "slope_a15",
                     "vpin"):
            out = lodo_disjunto(por_dia, feat)
            api[feat] = out
            print(f"\n  -- {feat} --")
            print(f"  {'dia':12s} {'n':>5s} {'R2base':>7s} {'R2feat':>7s} "
                  f"{'dMSE%':>7s} {'coef':>8s}")
            for d in DIAS:
                r = out.get(d)
                if not r:
                    continue
                print(f"  {d:12s} {r['n']:5d} {r['r2_base']:7.4f} "
                      f"{r['r2_feat']:7.4f} {r['delta_pct']:+7.2f} "
                      f"{r['coef_feat']:+8.4f}")
        # placebo com beta embaralhado
        rng = np.random.default_rng(11)
        for d in DIAS:
            if por_dia[d]:
                vals = [r["beta"] for r in por_dia[d]]
                rng.shuffle(vals)
                for r, v in zip(por_dia[d], vals):
                    r["beta_shuf"] = v
        out = lodo_disjunto(por_dia, "beta_shuf")
        print("\n  -- placebo beta embaralhado --")
        for d in DIAS:
            r = out.get(d)
            if r:
                print(f"  {d:12s} dMSE% {r['delta_pct']:+7.2f}")
        res[str(h)] = api

    # amplitude
    print("\n=== h=60 amplitude (High-Low), amostra disjunta ===")
    por_dia = {d: constroi(d, 60) for d in DIAS}
    out = lodo_disjunto(por_dia, "beta", use_amp=True)
    for d in DIAS:
        r = out.get(d)
        if r:
            print(f"  {d} dMSE% {r['delta_pct']:+7.2f} coef {r['coef_feat']:+.4f}")

    with open(os.path.join(RAIZ, "research",
                           "audita_p2_vazamento_2026-12-20.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/audita_p2_vazamento_2026-12-20.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
