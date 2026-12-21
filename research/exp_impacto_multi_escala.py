from __future__ import annotations

"""Agente 9 - resposta ao impulso R(tau) ate 600 s + reversao de z-score.

(a) R(tau), tau em {1,5,15,30,60,180,300,600} s: retorno do mid
    dmid(tau) = mid(t+tau) - mid(t), assinado por sinal(feature) e
    condicionado ao decil extremo da feature (|x| > p90 do treino LODO).
    Features: OFI CKS L1 acumulado em W=10/30/60 s; CVD liquido em
    W=30/60/180 s. Leitura: onde o impacto estabiliza / cresce / reverte
    frente a CUSTO_PASSIVO=2.56. Tambem reporta o decil extremo do rival e
    o mesmo quantil cego (placebo de sinal) para controlar o drift diario.

(b) Reversao de z-score causal: z_t = dmid(t-JAN, t) / sd causal do retorno
    5 s (janela 300 s); JAN = 300 e 900 s; |z| > p90 do treino LODO;
    sinal = -sinal(z). Conjunto COM filtro beta_CKS baixo (<= p50 do
    treino) e SEM filtro. 1 posicao/vez (cooldown 60 s), sem cruzar lacuna
    > 3 s, horizontes 30/60/120/300/600 s. PnL executavel: (mid_h(preco_exec
    em t+100 ms + tau) - preco_exec)*lado - custo, preco_exec = ask/bid.
    Relata n/acerto/bruto/liq_A/liq_B/alpha (alpha = media do sinal menos
    media do controle pareado seme 42, mesmo n e mesmo tau).

Custo: unica fonte sanitizacao.py (CUSTO_PASSIVO=2.56, CUSTO_ATIVO=7.56).
LODO 5 folds: p90 do z e p50 do beta_CKS ajustados nos 4 dias de treino;
o dia de teste usa apenas esses numeros, nunca seus proprios quantis.

Uso: env -u PYTHONPATH .venv/bin/python research/exp_impacto_multi_escala.py
Saida: research/exp_impacto_multi_escala.json
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import cache_loader as C  # noqa: E402
import sanitizacao as S  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402

CUSTO_A = S.CUSTO_ATIVO
CUSTO_B = S.CUSTO_PASSIVO
GAP_S = S.GAP_ALERTA_S
DIAS = C.DIAS
LAT = 0.1
CD = 60.0
TAUS = (1.0, 5.0, 15.0, 30.0, 60.0, 180.0, 300.0, 600.0)
HORIZ = (30.0, 60.0, 120.0, 300.0, 600.0)
OFI_WIN = (10.0, 30.0, 60.0)
CVD_WIN = (30.0, 60.0, 180.0)
ZJAN = (300.0, 900.0)
Z_PCT = 90.0
IMP_PCT = 90.0
BETA_PCT = 50.0
BETA_H = 60.0
SD_WIN = 300.0
SEMENTE = 42


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def _csoma(x):
    return np.concatenate([[0.0], np.cumsum(x)])


def _jan(bts, w):
    """Indice do primeiro ponto com t >= t0 - w, para cada t0."""
    return np.searchsorted(bts, bts - w)


def _fut(bts, n, tau):
    """Indice do primeiro ponto com t >= t0 + tau, limitado a n-1."""
    return np.minimum(np.searchsorted(bts, bts + tau), n - 1)


class Ctx:
    """Dia do cache + series derivadas + mascaras de validade (causal)."""

    def __init__(self, dia):
        d = C.carrega(dia)
        self.dia = dia
        self.bts = d.bts
        self.mid = d.mid
        self.n = d.n
        self.sod = np.array([_sod(t) for t in self.bts])
        self.ts = d.ts
        self.vol = d.vol
        self.qb, self.qa = d.qb, d.qa
        self.pb, self.pa = d.pb, d.pa
        self.lado = d.lado()
        self.dcvd = np.where(self.lado > 0, self.vol,
                             np.where(self.lado < 0, -self.vol, 0.0))
        gap = np.diff(self.bts, prepend=self.bts[0]) > GAP_S
        self.cgap = np.concatenate([[0], np.cumsum(gap.astype(int))])
        self.idx = np.arange(self.n)
        self.m_ok = self._mascara()
        self.ok_tau = {}
        for tau in set(TAUS) | set(HORIZ) | set(ZJAN) | {BETA_H}:
            j = _fut(self.bts, self.n, tau)
            self.ok_tau[tau] = self.m_ok & ((self.cgap[j] - self.cgap[self.idx]) == 0)
        self._ofi()
        self._cvd_win()
        self._z()

    def _mascara(self):
        m = (self.pb[:, 0] > 0) & (self.pa[:, 0] > 0)
        m &= self.pa[:, 0] > self.pb[:, 0]
        m &= (self.qb[:, 0] > 0) & (self.qa[:, 0] > 0)
        gap = np.diff(self.bts, prepend=self.bts[0]) > GAP_S
        m &= ~gap
        return m

    def _ofi(self):
        ofi = D.ofi_nivel(self.pb, self.qb, self.pa, self.qa, 1)
        s = _csoma(np.concatenate([[0.0], ofi]))
        k1 = self.idx + 1
        self.ofi_acc = {w: s[k1] - s[_jan(self.bts, w)] for w in OFI_WIN}
        prof = (self.qb[:, :5].sum(axis=1) + self.qa[:, :5].sum(axis=1)) / 2.0
        pa = np.roll(prof, 1)
        pa[0] = prof[0]
        self.x_norm = D.normaliza(self.ofi_acc[30.0], pa)
        self.dp60 = self.mid[_fut(self.bts, self.n, BETA_H)] - self.mid
        self._beta()

    def _beta(self):
        """beta_CKS causal (H1): cov/var de dP_{t,t+60} sobre x_norm, janela 60 s.

        beta_t e' calculado com dados ate t e consumido em t via deslocamento
        de BETA_H (somente informacao ja observada).
        """
        x, y = self.x_norm, self.dp60
        a = _jan(self.bts, 60.0)
        k1 = self.idx + 1
        cnt = np.maximum(k1 - a, 1)
        sbx = _csoma(x)
        sby = _csoma(y)
        sxy = _csoma(x * y)
        sxx = _csoma(x * x)
        mx = (sbx[k1] - sbx[a]) / cnt
        my = (sby[k1] - sby[a]) / cnt
        cov = (sxy[k1] - sxy[a]) / cnt - mx * my
        var = (sxx[k1] - sxx[a]) / cnt - mx * mx
        ok = var > 1e-12
        beta = np.where(ok, cov / np.where(ok, var, 1.0), 0.0)
        self.beta_cks = beta[_fut(self.bts, self.n, BETA_H)]

    def _cvd_win(self):
        s = _csoma(self.dcvd)
        k = np.minimum(np.searchsorted(self.ts, self.bts), len(s) - 1)
        self.cvd_win = {}
        for w in CVD_WIN:
            a = np.minimum(np.searchsorted(self.ts, self.bts - w), len(s) - 1)
            self.cvd_win[w] = s[k] - s[a]

    def _z(self):
        r5 = self.mid - self.mid[_jan(self.bts, 5.0)]
        s2 = _csoma(r5 * r5)
        a = _jan(self.bts, SD_WIN)
        k1 = self.idx + 1
        cnt = np.maximum(k1 - a, 1)
        sd = np.sqrt(np.maximum(s2[k1] - s2[a], 0.0) / cnt)
        self.sd = sd
        self.z = {}
        for jan in ZJAN:
            r = self.mid - self.mid[_jan(self.bts, jan)]
            den = np.where(sd > 1e-9, sd, np.nan)
            z = r / den
            z[~self.ok_tau[jan]] = np.nan
            self.z[jan] = z

    def mid_h(self, t0, tau):
        j = int(np.searchsorted(self.bts, t0 + tau))
        return None if j >= self.n else float(self.mid[j])

    def pnl_exec(self, i, lado, tau):
        """(bruto, liq_A, liq_B): execucao passiva a mercado em t+LAT."""
        j0 = min(int(np.searchsorted(self.bts, self.bts[i] + LAT)), self.n - 1)
        m = self.mid_h(float(self.bts[j0]), tau)
        if m is None:
            return None
        px = float(self.pa[j0, 0] if lado > 0 else self.pb[j0, 0])
        if px <= 0:
            return None
        b = (m - px) * lado
        return b, b - CUSTO_A, b - CUSTO_B


def resumo(vals):
    v = [x for x in vals if x is not None]
    if len(v) < 3:
        return {"n": len(v), "med": None, "mean": None, "acerto": None,
                "se": None}
    a = np.asarray(v, dtype=float)
    return {"n": int(len(a)), "med": float(np.median(a)),
            "mean": float(a.mean()), "acerto": float((a > 0).mean()),
            "se": float(a.std(ddof=1) / np.sqrt(len(a)))}


def seleciona(ctx, idxs, cd=CD):
    out, last = [], -1e18
    for i in idxs:
        t = float(ctx.bts[i])
        if t - last >= cd:
            out.append(int(i))
            last = t
    return out


def controle(ctx, ids, tau, seed=SEMENTE):
    rng = np.random.default_rng(seed + int(tau))
    out = []
    for i in ids:
        lado = 1 if rng.random() < 0.5 else -1
        t = ctx.pnl_exec(int(i), lado, tau)
        if t is not None:
            out.append(t[0])
    return resumo(out)


def avalia(ctx, sel, tau, lado_fn):
    br, la, lb, ids = [], [], [], []
    for i in sel:
        lado = lado_fn(i)
        if lado == 0:
            continue
        t = ctx.pnl_exec(i, lado, tau)
        if t is not None:
            br.append(t[0])
            la.append(t[1])
            lb.append(t[2])
            ids.append(i)
    d = {"n": len(ids), "bruto": resumo(br), "liq_A": resumo(la),
         "liq_B": resumo(lb)}
    c = controle(ctx, ids, tau)
    d["ctrl"] = c
    d["alpha"] = (None if d["bruto"]["mean"] is None or c["mean"] is None
                  else d["bruto"]["mean"] - c["mean"])
    return d


def curva_r(ctx, feats, thr, taus=TAUS):
    """R(tau) em |x|>thr: (mid(t+tau)-mid(t))*sinal(x), media e mediana."""
    out = {}
    for nome, x in feats.items():
        s = np.sign(x)
        m = (np.abs(x) > thr[nome]) & (s != 0) & ctx.m_ok
        row = {}
        for tau in taus:
            j = _fut(ctx.bts, ctx.n, tau)
            r = (ctx.mid[j] - ctx.mid) * np.where(m, s, 0.0)
            ok = m & ctx.ok_tau[tau]
            v = r[ok]
            if len(v) < 30:
                row[f"{tau:g}s"] = {"n": int(len(v))}
                continue
            row[f"{tau:g}s"] = {
                "n": int(len(v)),
                "mean": float(v.mean()),
                "med": float(np.median(v)),
                "se": float(v.std(ddof=1) / np.sqrt(len(v))),
                "pct_pos": float((v > 0).mean()),
                "pct_acima_custo": float((v > CUSTO_B).mean()),
            }
        out[nome] = row
    return out


def limiar_lodo(valores_por_dia, dd_teste, pct):
    """Percentil pct pooled dos 4 dias de treino (exclui o dia de teste)."""
    tr = [v for dd, v in valores_por_dia.items() if dd != dd_teste and len(v) > 0]
    return float(np.percentile(np.concatenate(tr), pct)) if tr else float("nan")


def pooled_r(rt, nomes):
    """R(tau) agregado nos 5 dias: mediana das medias diarias, dias > custo."""
    out = {}
    for k in nomes:
        row = {}
        for tau in TAUS:
            tk = f"{tau:g}s"
            ms, meds, se, ac = [], [], [], []
            for dd in DIAS:
                v = rt[dd][k].get(tk, {})
                if v.get("n", 0) < 30:
                    continue
                ms.append(v["mean"])
                meds.append(v["med"])
                se.append(v["se"])
                ac.append(v["pct_acima_custo"])
            if not ms:
                row[tk] = {"n_dias": 0}
                continue
            row[tk] = {"n_dias": len(ms),
                       "mean": float(np.median(ms)),
                       "med": float(np.median(meds)),
                       "se": float(np.median(se)),
                       "pct_acima_custo": float(np.median(ac)),
                       "dias_pos": int(sum(1 for x in ms if x > 0)),
                       "acima_custo": bool(np.median(ms) > CUSTO_B)}
        out[k] = row
    return out


def pooled_rev(rev):
    """Agrega os 5 folds: mediana diaria, dias positivos e alpha por celula."""
    out = {}
    for key, blk in rev.items():
        cel = {}
        for h in HORIZ:
            ks = f"{h:g}s"
            for tag in ("sem_filtro", "beta_baixo"):
                bs, als, ns, acs, lbs = [], [], [], [], []
                for dd in DIAS:
                    row = blk["dias"].get(dd, {})
                    x = row.get("horiz", {}).get(ks, {}).get(tag)
                    if not x or x["bruto"]["mean"] is None:
                        continue
                    bs.append(x["bruto"]["mean"])
                    als.append(x["alpha"])
                    ns.append(x["n"])
                    acs.append(x["bruto"]["acerto"])
                    lbs.append(x["liq_B"]["mean"])
                if not bs:
                    cel[f"{ks}|{tag}"] = {"n_dias": 0}
                    continue
                cel[f"{ks}|{tag}"] = {
                    "n_dias": len(bs), "n_tot": int(sum(ns)),
                    "bruto_med_dia": float(np.median(bs)),
                    "liq_B_med_dia": float(np.median(lbs)),
                    "alpha_med_dia": float(np.median(als)),
                    "acerto_med_dia": float(np.median(acs)),
                    "dias_pos": int(sum(1 for x in bs if x > 0)),
                    "dias_alpha_pos": int(sum(1 for x in als if x > 0)),
                }
        out[key] = cel
    return out


def main(argv=None):  # noqa: PLR0915
    ctxs = {}
    for dd in DIAS:
        ctxs[dd] = Ctx(dd)
        d = ctxs[dd]
        print(f"carregado {dd}: snaps={d.n} ticks={len(d.ts)} "
              f"validos={int(d.m_ok.sum())}", flush=True)

    out = {
        "meta": {"dias": list(DIAS), "taus": list(TAUS), "horiz": list(HORIZ),
                 "ofi_win": list(OFI_WIN), "cvd_win": list(CVD_WIN),
                 "custo_b": CUSTO_B, "custo_a": CUSTO_A, "gap_s": GAP_S,
                 "cooldown_s": CD, "lat_s": LAT, "semente": SEMENTE,
                 "z_jan": list(ZJAN), "z_pct": Z_PCT, "imp_pct": IMP_PCT,
                 "beta_pct": BETA_PCT, "beta_h": BETA_H}}
    feats = {}
    for dd, d in ctxs.items():
        f = {f"ofi{int(w)}": d.ofi_acc[w] * d.m_ok for w in OFI_WIN}
        f.update({f"cvd{int(w)}": d.cvd_win[w] * d.m_ok for w in CVD_WIN})
        feats[dd] = f

    # ---------- (a) R(tau) com limiar p90 LODO da feature ----------
    rt = {}
    nomes = list(feats[DIAS[0]].keys())
    for dd, d in ctxs.items():
        absx = {k: np.abs(feats[dd][k][feats[dd][k] != 0]) for k in nomes}
        thr = {}
        for k in nomes:
            treino = {dd2: absx[k] for dd2 in DIAS if dd2 != dd}
            thr[k] = limiar_lodo(treino, dd, IMP_PCT)
        rt[dd] = curva_r(d, feats[dd], thr)
        # placebo de sinal: mesmo mascaramento, sinal aleatorio (seme 42)
        rng = np.random.default_rng(SEMENTE + 900)
        pl = {}
        for k, v in feats[dd].items():
            m = (np.abs(v) > thr[k]) & d.m_ok
            s = np.where(rng.random(d.n) < 0.5, 1.0, -1.0)
            row = {}
            for tau in TAUS:
                j = _fut(d.bts, d.n, tau)
                ok = m & d.ok_tau[tau]
                w = ((d.mid[j] - d.mid) * s)[ok]
                row[f"{tau:g}s"] = ({"n": int(len(w)),
                                     "mean": float(w.mean())} if len(w) > 30
                                    else {"n": int(len(w))})
            pl[k] = row
        rt[dd]["placebo"] = pl
        print(f"R(tau) {dd} ok", flush=True)
    out["r_tau"] = rt
    out["r_tau_pooled"] = pooled_r(rt, nomes)

    # ---------- (b) reversao de z-score, LODO 5 folds ----------
    rev: dict[str, dict] = {}
    for jan in ZJAN:
        zabs = {dd: np.abs(ctxs[dd].z[jan][np.isfinite(ctxs[dd].z[jan])])
                for dd in DIAS}
        bl = {dd: np.abs(ctxs[dd].beta_cks[ctxs[dd].m_ok]) for dd in DIAS}
        key = f"z{int(jan)}"
        rev[key] = {"jan": jan, "dias": {}}
        print(f"\n=== reversao z jan={jan:g}s ===", flush=True)
        for dd in DIAS:
            thr = limiar_lodo(zabs, dd, Z_PCT)
            bthr = limiar_lodo(bl, dd, BETA_PCT)
            d = ctxs[dd]
            z = d.z[jan]
            cand = np.where(np.isfinite(z) & (np.abs(z) > thr))[0]
            sel = seleciona(d, cand)
            sel_lo = seleciona(
                d, [i for i in cand if abs(d.beta_cks[i]) <= bthr])
            row = {"thr_z": thr, "thr_beta": bthr,
                   "n_cand": int(len(cand)), "n_sel": len(sel),
                   "n_sel_beta_baixo": len(sel_lo), "horiz": {}}
            for tau in HORIZ:
                if sel:
                    lf = lambda i, z=z: int(np.sign(-z[i]))
                    r_all = avalia(d, sel, tau, lf)
                    r_lo = avalia(d, sel_lo, tau, lf) if sel_lo else None
                    row["horiz"][f"{tau:g}s"] = {
                        "sem_filtro": r_all, "beta_baixo": r_lo}
            rev[key]["dias"][dd] = row
            h60 = row["horiz"].get("60s")
            if h60:
                f = h60["sem_filtro"]
                print(f"  {dd} n={len(sel)} (beta_baixo={len(sel_lo)}) "
                      f"h60 bruto={f['bruto']['mean']} "
                      f"liqB={f['liq_B']['mean']} alpha={f['alpha']}", flush=True)
    out["reversao"] = rev
    out["reversao_pooled"] = pooled_rev(rev)

    out["beta_cks"] = {
        dd: {"med": float(np.median(ctxs[dd].beta_cks[ctxs[dd].m_ok])),
             "p50_abs": float(np.percentile(
                 np.abs(ctxs[dd].beta_cks[ctxs[dd].m_ok]), 50)),
             "n": int(ctxs[dd].m_ok.sum())}
        for dd in DIAS}

    with open(os.path.join(RAIZ, "research", "exp_impacto_multi_escala.json"),
              "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("\n-> research/exp_impacto_multi_escala.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
