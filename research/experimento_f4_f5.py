from __future__ import annotations

"""Frentes 4 e 5 do experimento fora-da-caixa.

F4 cicatriz de vacuo: tiro |dmid|>=40 pts em <=5 s define faixa [p0,p1]
atravessada; espera o preco sair (cooldown 15 s); quando reentra na faixa
ate 10 min, segue a direcao da reentrada.

F5 mola comprimida: RV60 < p30 (treino) e beta_CKS > p70 (treino);
entra na direcao do 1o deslocamento >= 10 pts em 10 s.

Saida: research/exp_fora_caixa_f45_2026-12-21.json

Uso: .venv/bin/python research/experimento_f4_f5.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
from experimento_fora_da_caixa import (  # noqa: E402
    CD, DIAS, HORIZ, controle, resumo, sel_cd, trade_pnl,
)


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def carrega(dia):
    from experimento_fora_da_caixa import Dia
    return Dia(dia)


def f4(dias):  # noqa: PLR0912
    """Cicatriz de vacuo: tiro >= 40 pts em <=5 s; reentrada na faixa."""
    out = {}
    for td in DIAS:
        d = dias[td]
        n = d.n
        # identificar tiros: |dmid| em 5 s (indice +25 ~ 5s a 10 snaps/s)
        k5 = 25
        tiros = []
        for i in range(0, n - k5 - 1):
            dm = d.mid[i + k5] - d.mid[i]
            if abs(dm) >= 40.0:
                tiros.append((i, i + k5, float(d.mid[i]), float(d.mid[i + k5]),
                              +1 if dm > 0 else -1))
        # vacuo = faixa [min(p0,p1), max(p0,p1)]
        sel = []
        for i0, i1, p0, p1, sgn in tiros:
            lo, hi = min(p0, p1), max(p0, p1)
            # procurar reentrada: preco atravessa lo/hi de volta dentro de 10 min
            t_lim = d.bts[i1] + 600.0
            t_saida = d.bts[i1] + 15.0
            for j in range(i1 + 1, n):
                if d.bts[j] > t_lim:
                    break
                if d.bts[j] < t_saida:
                    continue
                if lo <= d.mid[j] <= hi:
                    # reentrou; ja saiu? simplifica: confirma que ultrapassou
                    sel.append((j, sgn))
                    break
        # cooldown 30 s
        picks, last = [], -1e9
        for j, s in sel:
            if d.bts[j] - last >= CD:
                picks.append((j, s)); last = d.bts[j]
        row = {"n_tiros": len(tiros), "n_reentrada": len(picks)}
        for h in HORIZ:
            br, la, lb, ids = [], [], [], []
            for j, s in picks:
                t = trade_pnl(d, j, s, h)
                if t:
                    br.append(t[0]); la.append(t[1]); lb.append(t[2]); ids.append(j)
            row[f"h{int(h)}"] = {"bruto": resumo(br), "liq_A": resumo(la),
                                 "liq_B": resumo(lb), "ctrl_bruto": controle(d, ids, h)}
        out[td] = row
        print(f"F4 {td} tiros={len(tiros)} picks={len(picks)}", flush=True)
    return out


def f5(dias):
    """Mola comprimida: RV60 < p30 e beta_CKS > p70 (treino), direcao 1o
    deslocamento >= 10 pts em 10 s."""
    out = {}
    # pre-computar RV60 e beta_CKS por snapshot
    feats = {}
    for td in DIAS:
        d = dias[td]
        n = d.n
        rv = np.zeros(n)
        for i in range(n - 10):
            rv[i] = np.sqrt(np.sum(np.diff(d.mid[i:i + 11]) ** 2))
        # beta_CKS: corr local dmid x mudanca de fila L1-L5 (simplificado
        # como corr entre dmid e (dqb-dqa)) na janela de 60 snaps
        beta = np.zeros(n)
        for i in range(60, n):
            dm = np.diff(d.mid[i - 60:i])
            dq = (np.diff(d.qb[i - 60:i, :5].sum(axis=1)) -
                  np.diff(d.qa[i - 60:i, :5].sum(axis=1)))
            if np.std(dm) > 0 and np.std(dq) > 0:
                beta[i] = np.corrcoef(dm, dq)[0, 1]
        feats[td] = {"rv": rv, "beta": beta}
    for td in DIAS:
        d = dias[td]
        tr = [feats[x] for x in DIAS if x != td]
        rv_p30 = float(np.percentile(np.concatenate([t["rv"] for t in tr]), 30))
        b_p70 = float(np.percentile(np.concatenate([t["beta"] for t in tr]), 70))
        rv, beta = feats[td]["rv"], feats[td]["beta"]
        cand = np.where((rv < rv_p30) & (beta > b_p70))[0]
        sel = sel_cd(d, cand, 30.0)
        row = {"rv_p30": rv_p30, "beta_p70": b_p70, "n": len(sel)}
        for h in HORIZ:
            br, la, lb, ids = [], [], [], []
            for i in sel:
                # causal: confirma o deslocamento em i+100 (10 s) e entra
                # NESSE instante (nao em i) — sem look-ahead
                j = min(i + 100, d.n - 1)
                mv = d.mid[j] - d.mid[i]
                if abs(mv) < 10 or j >= d.n - 1:
                    continue
                lado = 1 if mv > 0 else -1
                t = trade_pnl(d, j, lado, h)
                if t:
                    br.append(t[0]); la.append(t[1]); lb.append(t[2]); ids.append(j)
            row[f"h{int(h)}"] = {"bruto": resumo(br), "liq_A": resumo(la),
                                 "liq_B": resumo(lb), "ctrl_bruto": controle(d, ids, h)}
        out[td] = row
        print(f"F5 {td} n={len(sel)} rv_p30={rv_p30:.1f}", flush=True)
    return out


def main(argv=None):
    dias = {}
    for dd in DIAS:
        dias[dd] = carrega(dd)
        print(f"carregado {dd}: {dias[dd].n} snaps", flush=True)
    out = {"f4": f4(dias), "f5": f5(dias)}
    with open(os.path.join(RAIZ, "research",
                           "exp_fora_caixa_f45_2026-12-21.json"), "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("\n-> research/exp_fora_caixa_f45_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
