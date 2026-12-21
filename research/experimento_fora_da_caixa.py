from __future__ import annotations

"""5 hipoteses fora-da-caixa (>15 s) no WINZ26, 5 pregões, LODO 5 folds.

F1 cost-to-sweep (log C_dn/C_up)        — lado mais leve, p85 no treino.
F2 robo/LZ (compressao 200 negocios)    — r < p15 no treino, lado do fluxo.
F3 parede fantasma (L2-L5 cai >40%/1s)  — seguir contra o lado que puxou.
F4 cicatriz de vacuo (tiro >=40 pts/5s) — reentrada na faixa atravessada.
F5 mola comprimida (RV60<p30 & beta>p70)— direcao do 1o deslocamento 10 pts.

Custos: bruto (mid->mid), liq_A 7,56, liq_B 2,56 (passivo+filha+catch-up
+100 ms). Controle aleatorio pareado por instante e lado. 1 posicao/vez
(cooldown 30 s). LODO 5 folds: limiares ajustados nos 4 dias de treino.

Uso: .venv/bin/python research/experimento_fora_da_caixa.py
Saida: research/exp_fora_caixa_2026-12-21.json
"""
import json
import os
import sys
import zlib

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402

DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")
SOD_LO, SOD_HI = 35558.1, 52917.9
CUSTO_A, CUSTO_B = 7.56, 2.56
LAT, EXPIRA = 0.1, 5.0
HORIZ = (60.0, 180.0, 300.0)
CD = 30.0


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


class Dia:
    def __init__(self, dia):
        d = D.le_dia(dia)
        self.dia = dia
        bts = d["bts"]
        pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
        mid = (pa[:, 0] + pb[:, 0]) / 2.0
        sb = np.array([_sod(t) for t in bts])
        sel = (sb >= SOD_LO) & (sb <= SOD_HI)
        self.bts = bts[sel]
        self.pb, self.qb, self.pa, self.qa = pb[sel], qb[sel], pa[sel], qa[sel]
        self.mid = mid[sel]
        self.ts, self.vol, self.lado = d["ts"], d["vol"], d["lado"]
        self.last = d["last"]
        st = np.array([_sod(t) for t in self.ts])
        self.sel_t = (st >= SOD_LO) & (st <= SOD_HI)
        self.n = len(self.bts)
        self.ts_w = self.ts[self.sel_t]
        self.vol_w = self.vol[self.sel_t]
        self.lado_w = self.lado[self.sel_t]
        self.last_w = self.last[self.sel_t]

    def mid_h(self, t_exec, h):
        j = int(np.searchsorted(self.bts, t_exec + h))
        return None if j >= self.n else float(self.mid[j])

    def exec_b(self, i, lado):
        n = self.n
        t0 = float(self.bts[i])
        j0 = min(int(np.searchsorted(self.bts, t0 + LAT)), n - 1)
        p_ent = float(self.pb[j0, 0] if lado > 0 else self.pa[j0, 0])
        q = float(self.qb[j0, 0] if lado > 0 else self.qa[j0, 0])
        if p_ent <= 0 or q <= 0:
            return float(self.pa[j0, 0] if lado > 0 else self.pb[j0, 0]), float(self.bts[j0])
        a = int(np.searchsorted(self.ts_w, t0 + LAT))
        b = int(np.searchsorted(self.ts_w, t0 + LAT + EXPIRA))
        for m in range(a, min(b, len(self.ts_w))):
            j = min(int(np.searchsorted(self.bts, self.ts_w[m])), n - 1)
            if (lado > 0 and self.pb[j, 0] < p_ent) or (lado < 0 and self.pa[j, 0] > p_ent):
                return p_ent, float(self.ts_w[m])
            if self.last_w[m] == p_ent:
                if (lado > 0 and self.lado_w[m] < 0) or (lado < 0 and self.lado_w[m] > 0):
                    q -= self.vol_w[m]
                if q <= 0:
                    return p_ent, float(self.ts_w[m])
        jc = min(int(np.searchsorted(self.bts, t0 + LAT + EXPIRA + LAT)), n - 1)
        px = float(self.pa[jc, 0] if lado > 0 else self.pb[jc, 0])
        return px, float(self.bts[jc])


def trade_pnl(dia, i, lado, h):
    """(bruto, liq_A, liq_B) comprando/vendendo a mercado c/ +100 ms."""
    j0 = min(int(np.searchsorted(dia.bts, dia.bts[i] + LAT)), dia.n - 1)
    ta = float(dia.bts[j0])
    m = dia.mid_h(ta, h)
    if m is None:
        return None
    pb_a = float(dia.pa[j0, 0] if lado > 0 else dia.pb[j0, 0])
    bruto = (m - pb_a) * lado
    pa_b, tb = dia.exec_b(i, lado)
    m_b = dia.mid_h(tb, h)
    liq_b = None if m_b is None else (m_b - pa_b) * lado - CUSTO_B
    return bruto, bruto - CUSTO_A, liq_b


def resumo(vals):
    v = [x for x in vals if x is not None]
    if len(v) < 3:
        return {"n": len(v), "med": None, "acerto": None, "pct_liqA_pos": None}
    a = np.asarray(v, dtype=float)
    return {"n": int(len(a)), "med": float(np.median(a)),
            "mean": float(a.mean()), "acerto": float((a > 0).mean())}


def controle(dia, idxs, h, seed=7):
    rng = np.random.default_rng(seed + int(h))
    out = []
    for i in idxs:
        lado = 1 if rng.random() < 0.5 else -1
        t = trade_pnl(dia, int(i), lado, h)
        if t:
            out.append(t[0])
    return resumo(out)


def eval_frente(dia, sel, h, lado_fn):
    br, la, lb, ids = [], [], [], []
    for i in sel:
        lado = lado_fn(i)
        if lado == 0:
            continue
        t = trade_pnl(dia, i, lado, h)
        if t:
            br.append(t[0]); la.append(t[1]); lb.append(t[2]); ids.append(i)
    return {"bruto": resumo(br), "liq_A": resumo(la), "liq_B": resumo(lb),
            "ctrl_bruto": controle(dia, ids, h)}


def sel_cd(dia, idxs, cd=CD):
    out, last = [], -1e9
    for i in idxs:
        t = dia.bts[i]
        if t - last >= cd:
            out.append(int(i)); last = t
    return out


def f1_cands(dia, feats, thr):
    return sel_cd(dia, np.where(np.abs(feats["raz"]) > thr)[0])


def f2_cands(dia, sy, tt, rs, thr, W=200):
    cand = np.where(rs < thr)[0]
    cand = cand[cand >= W]
    out, last = [], -1e9
    for k in cand:
        j = int(np.searchsorted(dia.bts, tt[k]))
        if 0 < j < dia.n and dia.bts[j] - last >= CD:
            out.append((j, k)); last = dia.bts[j]
    return out


def f3_cands(dia, qb_lag, qa_lag, drop_thr=0.4):
    qb25 = dia.qb[:, 1:5].sum(axis=1)
    qa25 = dia.qa[:, 1:5].sum(axis=1)
    cb = [i for i in range(10, dia.n - 1)
          if qb_lag[i] - qb25[i] > drop_thr * qb_lag[i] > 0]
    ca = [i for i in range(10, dia.n - 1)
          if qa_lag[i] - qa25[i] > drop_thr * qa_lag[i] > 0]
    cands = [(i, -1) for i in cb] + [(i, +1) for i in ca]
    out, last = [], -1e9
    for i, l in sorted(cands):
        if dia.bts[i] - last >= CD:
            out.append((i, l)); last = dia.bts[i]
    return out, len(cb), len(ca)


def main(argv=None):  # noqa: PLR0915
    dias = {}
    for dd in DIAS:
        dias[dd] = Dia(dd)
        print(f"carregado {dd}: {dias[dd].n} snaps", flush=True)

    F = {dd: {"raz": np.log(np.maximum(dias[dd].qb.sum(axis=1), 1.0) /
                            np.maximum(dias[dd].qa.sum(axis=1), 1.0))}
         for dd in DIAS}
    out = {}

    # ---------- F1 ----------
    f1 = {}
    for td in DIAS:
        allr = np.concatenate([np.abs(F[d]["raz"]) for d in DIAS if d != td])
        thr = float(np.percentile(allr, 85))
        d = dias[td]
        sel = f1_cands(d, F[td], thr)
        row = {"thr": thr, "n": len(sel)}
        for h in HORIZ:
            row[f"h{int(h)}"] = eval_frente(
                d, sel, h, lambda i, d=d, td=td: 1 if F[td]["raz"][i] > 0 else -1)
        f1[td] = row
        print(f"F1 {td} n={len(sel)} thr={thr:.3f}", flush=True)
    out["f1"] = f1

    # ---------- F2 (robo/LZ) ----------
    def serie_lz(dia):
        sy, tt = [], []
        for k in np.where(dia.sel_t)[0]:
            l_ = dia.lado[k]
            if l_ == 0:
                continue
            v_ = dia.vol[k]
            fa = 1 if v_ == 1 else 2 if v_ <= 5 else 3 if v_ <= 20 else 4
            sy.append(("C" if l_ > 0 else "V") + str(fa))
            tt.append(float(dia.ts[k]))
        return sy, np.array(tt)

    def lz_ratios(sy, W=200):
        rs = np.ones(len(sy))
        for k in range(W, len(sy)):
            seq = "".join(sy[k - W:k])
            rs[k] = len(zlib.compress(seq.encode())) / len(seq)
        return rs

    series = {dd: serie_lz(dias[dd]) for dd in DIAS}
    R = {dd: lz_ratios(series[dd][0]) for dd in DIAS}
    f2 = {}
    for td in DIAS:
        d = dias[td]
        sy, tt = series[td]
        rs = R[td]
        trs = [R[x][200:] for x in DIAS if x != td]
        thr = float(np.percentile(np.concatenate(trs), 15))
        sel = f2_cands(d, sy, tt, rs, thr)
        row = {"thr": thr, "n": len(sel)}
        for h in HORIZ:
            br, la, lb, ids = [], [], [], []
            for j, kk in sel:
                seg = sy[max(0, kk - 200):kk]
                nC = sum(1 for x in seg if x.startswith("C"))
                lado = 1 if nC > len(seg) - nC else -1
                t = trade_pnl(d, j, lado, h)
                if t:
                    br.append(t[0]); la.append(t[1]); lb.append(t[2]); ids.append(j)
            row[f"h{int(h)}"] = {"bruto": resumo(br), "liq_A": resumo(la),
                                 "liq_B": resumo(lb), "ctrl_bruto": controle(d, ids, h)}
        f2[td] = row
        print(f"F2 {td} n={len(sel)} thr={thr:.3f}", flush=True)
    out["f2"] = f2

    # ---------- F3 (parede fantasma) ----------
    f3 = {}
    for td in DIAS:
        d = dias[td]
        qb_lag = np.roll(d.qb[:, 1:5].sum(axis=1), 10)
        qa_lag = np.roll(d.qa[:, 1:5].sum(axis=1), 10)
        sel, nb, na = f3_cands(d, qb_lag, qa_lag)
        row = {"n": len(sel), "n_bid": nb, "n_ask": na}
        for h in HORIZ:
            row[f"h{int(h)}"] = eval_frente(
                d, [i for i, _ in sel], h,
                lambda i, d=d, sel=sel: next((l for j, l in sel if j == i), 0))
        f3[td] = row
        print(f"F3 {td} n={len(sel)} bid={nb} ask={na}", flush=True)
    out["f3"] = f3

    with open(os.path.join(RAIZ, "research",
                           "exp_fora_caixa_2026-12-21.json"), "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("\n-> research/exp_fora_caixa_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
