from __future__ import annotations

"""Agente 8 — PC2 do book + momentum intradiario (LODO 4->1, 5 pregoes).

(a) PC2 do book: divergencia entre profundidade/OFI do topo (L1-L2) e do
    fundo (L5-L10). Segue o fundo quando diverge do topo. Sinais por 60 s
    com cooldown 30 s, horizontes 60/180/300 s, 1 posicao/vez.

(b) Momentum curto de time-series: ret_5m (300 s) -> proximo 5 min e
    ret_15m (900 s) -> proximo 5 min, puro e escalado por 1/sigma com
    RV prevista pelo beta_CKS (RV_t * beta_t normalizado). Grade 300 s
    (cooldown), +100 ms de latencia de execucao.

Custo: sanitizacao.py (CUSTO_ATIVO=7.56, CUSTO_PASSIVO=2.56). Janela
comum SOD_LO..SOD_HI. Nenhuma janela de avaliacao cruza gap > 3 s.

Metricas por dia: n/acerto/bruto/liquido A/liquido B/alpha, com controle
pareado (semente 42) e t-stat do bruto.

Uso: env -u PYTHONPATH .venv/bin/python research/exp_pc2_momentum.py
Saida: research/exp_pc2_momentum.json
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import cache_loader as C  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402
import sanitizacao as S  # noqa: E402

DIAS = C.DIAS
LAT = 0.1                 # +100 ms de latencia de execucao
CD = 30.0                 # cooldown (1 posicao/vez)
HORIZ = (60.0, 180.0, 300.0)
W_PC2 = 60.0              # janela do sinal PC2
NIVEL_TOPO = (0, 2)       # L1-L2 (indices 0..1 no array do book)
NIVEL_FUNDO = (4, 10)     # L5-L10 (indices 4..9 no array do book)
GRADE_MOM = 300.0         # passo da grade do momentum (5 min)
JAN_MOM = (300.0, 900.0)  # lookbacks ret_5m e ret_15m
H_FUT = 300.0             # horizonte de previsao do momentum
W_BETA = 60                # janela do beta_CKS (em snaps)
SEED_CTRL = 42


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def _gaps_bts(bts):
    """Intervalos (t0, t1) com lacuna > GAP_ALERTA_S nos snapshots."""
    out = []
    for a, b in zip(bts, bts[1:]):
        if b - a > S.GAP_ALERTA_S:
            out.append((float(a), float(b)))
    return out


def _cruza(ini, fim, gaps):
    for g0, g1 in gaps:
        if ini <= g1 and fim >= g0:
            return True
    return False


def carrega(dia):
    """Dia do cache com gaps derivados e lado vetorizado."""
    d = C.carrega(dia)
    d.gaps = _gaps_bts(d.bts)
    d.gaps_t = _gaps_bts(d.ts)
    lv = d.lado_valido
    lad = np.zeros(len(d.ts), dtype=np.int8)
    lad[lv & (d.flags & 32 > 0) & (d.flags & 64 == 0)] = 1
    lad[lv & (d.flags & 64 > 0) & (d.flags & 32 == 0)] = -1
    d.lado_w = lad
    return d


# ---------------------------------------------------------------------------
# Execucao / avaliaacao (mesma convencao do experimento_fora_da_caixa)
# ---------------------------------------------------------------------------
def _exec_b(dia, i, lado):
    """Execucao passiva (apregoa no topo, fila, catch-up) a +100 ms."""
    n = dia.n
    t0 = float(dia.bts[i])
    j0 = min(int(np.searchsorted(dia.bts, t0 + LAT)), n - 1)
    p_ent = float(dia.pb[j0, 0] if lado > 0 else dia.pa[j0, 0])
    q = float(dia.qb[j0, 0] if lado > 0 else dia.qa[j0, 0])
    if p_ent <= 0 or q <= 0:
        return float(dia.pa[j0, 0] if lado > 0 else dia.pb[j0, 0]), float(dia.bts[j0])
    a = int(np.searchsorted(dia.ts, t0 + LAT))
    b = int(np.searchsorted(dia.ts, t0 + LAT + 5.0))
    for m in range(a, min(b, len(dia.ts))):
        j = min(int(np.searchsorted(dia.bts, dia.ts[m])), n - 1)
        if (lado > 0 and dia.pb[j, 0] < p_ent) or (lado < 0 and dia.pa[j, 0] > p_ent):
            return p_ent, float(dia.ts[m])
        if dia.last[m] == p_ent:
            if (lado > 0 and dia.lado_w[m] < 0) or (lado < 0 and dia.lado_w[m] > 0):
                q -= float(dia.vol[m])
            if q <= 0:
                return p_ent, float(dia.ts[m])
    jc = min(int(np.searchsorted(dia.bts, t0 + LAT + 5.0 + LAT)), n - 1)
    px = float(dia.pa[jc, 0] if lado > 0 else dia.pb[jc, 0])
    return px, float(dia.bts[jc])


def trade_pnl(dia, i, lado, h):
    """(bruto, liq_A, liq_B); None se a janela cruza gap ou falta dados."""
    n = dia.n
    j0 = min(int(np.searchsorted(dia.bts, float(dia.bts[i]) + LAT)), n - 1)
    ta = float(dia.bts[j0])
    jf = int(np.searchsorted(dia.bts, ta + h))
    if jf >= n:
        return None
    m_fim = float(dia.mid[jf])
    if _cruza(ta, float(dia.bts[jf]), dia.gaps):
        return None
    pb_a = float(dia.pa[j0, 0] if lado > 0 else dia.pb[j0, 0])
    bruto = (m_fim - pb_a) * lado
    pa_b, tb = _exec_b(dia, i, lado)
    jb = int(np.searchsorted(dia.bts, tb + h))
    if jb >= n or _cruza(tb, float(dia.bts[jb]), dia.gaps):
        liq_b = None
    else:
        liq_b = (float(dia.mid[jb]) - pa_b) * lado - S.CUSTO_PASSIVO
    return bruto, bruto - S.CUSTO_ATIVO, liq_b


def _st(a):
    a = np.asarray(a, dtype=float)
    if len(a) < 2:
        return None
    sd = a.std(ddof=1)
    return None if sd == 0 else float(a.mean() / (sd / np.sqrt(len(a))))


def resumo(vals):
    v = [x for x in vals if x is not None]
    if len(v) < 3:
        return {"n": len(v), "med": None, "mean": None, "acerto": None,
                "t": None, "se": None}
    a = np.asarray(v, dtype=float)
    return {"n": int(len(a)), "med": float(np.median(a)),
            "mean": float(a.mean()), "acerto": float((a > 0).mean()),
            "t": _st(a), "se": None if len(a) < 2 else float(a.std(ddof=1) / np.sqrt(len(a)))}


def controle(dia, idxs, h, seed=SEED_CTRL):
    """Placebo aleatorio pareado por instante (semente 42)."""
    rng = np.random.default_rng(seed + int(h))
    out = []
    for i in idxs:
        lado = 1 if rng.random() < 0.5 else -1
        t = trade_pnl(dia, int(i), lado, h)
        if t:
            out.append(t[0])
    return resumo(out)


def bloco(dia, sel, h, lado_fn):
    br, la, lb, ids = [], [], [], []
    for i in sel:
        lado = lado_fn(i)
        if lado == 0:
            continue
        t = trade_pnl(dia, i, lado, h)
        if t:
            br.append(t[0])
            la.append(t[1])
            lb.append(t[2])
            ids.append(int(i))
    r_br = resumo(br)
    r_ct = controle(dia, ids, h)
    ctrl = r_ct["mean"]
    return {"bruto": r_br, "liq_A": resumo(la), "liq_B": resumo(lb),
            "ctrl_bruto": r_ct,
            "alpha": None if (ctrl is None or r_br["mean"] is None) else r_br["mean"] - ctrl}


def sel_cd(dia, idxs, cd=CD):
    out, last = [], -1e9
    for i in idxs:
        t = float(dia.bts[i])
        if t - last >= cd:
            out.append(int(i))
            last = t
    return out


# ---------------------------------------------------------------------------
# (a) PC2 do book
# ---------------------------------------------------------------------------
def _ofi(pb, qb, pa, qa):
    """OFI CKS (n-1) somando os niveis dados (indices 0..k)."""
    s = D.ofi_l1(pb[:-1, 0], qb[:-1, 0], pa[:-1, 0], qa[:-1, 0],
                 pb[1:, 0], qb[1:, 0], pa[1:, 0], qa[1:, 0])
    for j in range(1, pb.shape[1]):
        s = s + D.ofi_l1(pb[:-1, j], qb[:-1, j], pa[:-1, j], qa[:-1, j],
                         pb[1:, j], qb[1:, j], pa[1:, j], qa[1:, j])
    return s


def _janelas(dia, bts_ref):
    """Indice j de bts_ref em t-W e t para cada snapshot i (causal)."""
    i_a = np.searchsorted(bts_ref, dia.bts - W_PC2, side="right")
    i_b = np.searchsorted(bts_ref, dia.bts, side="right") - 1
    i_a = np.clip(i_a, 0, len(bts_ref) - 1)
    i_b = np.clip(i_b, 0, len(bts_ref) - 1)
    return i_a, i_b


def feat_pc2(dia):
    """q_topo, q_fundo, ofi_topo, ofi_fundo (L1-L2 e L5-L10) por snapshot."""
    pb, qb, pa, qa = dia.pb, dia.qb, dia.pa, dia.qa
    ofi_t = _ofi(pb[:, :2], qb[:, :2], pa[:, :2], qa[:, :2])
    ofi_f = _ofi(pb[:, 4:10], qb[:, 4:10], pa[:, 4:10], qa[:, 4:10])
    ofi_t = np.concatenate([[0.0], ofi_t])[:dia.n]
    ofi_f = np.concatenate([[0.0], ofi_f])[:dia.n]
    qt = qb[:, :2].sum(axis=1) - qa[:, :2].sum(axis=1)
    qf = qb[:, 4:10].sum(axis=1) - qa[:, 4:10].sum(axis=1)
    i_a, i_b = _janelas(dia, dia.bts)
    # medias da janela W (sem look-ahead: so' valores <= i)
    tot = len(ofi_t)
    cs = np.zeros(tot + 1)
    cs[1:] = np.cumsum(ofi_t)
    s_ofi = (cs[i_b + 1] - cs[i_a]) / np.maximum(i_b - i_a + 1, 1)
    cs = np.zeros(tot + 1)
    cs[1:] = np.cumsum(ofi_f)
    s_ofif = (cs[i_b + 1] - cs[i_a]) / np.maximum(i_b - i_a + 1, 1)
    cs = np.zeros(tot + 1)
    cs[1:] = np.cumsum(qt)
    s_qt = (cs[i_b + 1] - cs[i_a]) / np.maximum(i_b - i_a + 1, 1)
    cs = np.zeros(tot + 1)
    cs[1:] = np.cumsum(qf)
    s_qf = (cs[i_b + 1] - cs[i_a]) / np.maximum(i_b - i_a + 1, 1)
    prof_t = np.maximum(qb[:, :2].sum(axis=1) + qa[:, :2].sum(axis=1), 1.0)
    prof_f = np.maximum(qb[:, 4:10].sum(axis=1) + qa[:, 4:10].sum(axis=1), 1.0)
    z_t = s_ofi / prof_t
    z_f = s_ofif / prof_f
    return {"z_t": z_t, "z_f": z_f, "q_t": s_qt, "q_f": s_qf,
            "ofi_t": ofi_t, "ofi_f": ofi_f}


def _pc2_sinal(f, i, modo):
    """+1 fundo mais comprador, -1 fundo mais vendedor, 0 sem divergencia."""
    zt, zf = f["z_t"][i], f["z_f"][i]
    if modo == "ofi":
        tl, fl = zt, zf
    else:
        tl, fl = f["q_t"][i], f["q_f"][i]
    if abs(fl) < abs(tl):
        return 0                      # fundo nao domina o topo
    if abs(fl) < 1e-9:
        return 0
    if np.sign(fl) == np.sign(tl):
        return 0                      # concordam, nao e' divergencia
    return int(np.sign(fl))


def frente_pc2(dias, feats):
    out = {}
    for modo in ("ofi", "q"):
        out[modo] = {}
        for td in DIAS:
            d = dias[td]
            f = feats[td]
            cand = [i for i in range(30, d.n - 1)
                    if _pc2_sinal(f, i, modo) != 0 and
                    not _cruza(float(d.bts[i]) - W_PC2, float(d.bts[i]), d.gaps)]
            sel = sel_cd(d, cand)
            row = {"n": len(sel), "n_cand": len(cand)}
            for h in HORIZ:
                row[f"h{int(h)}"] = bloco(
                    d, sel, h, lambda i, f=f, modo=modo: _pc2_sinal(f, i, modo))
            out[modo][td] = row
            print(f"PC2[{modo}] {td} n={len(sel)}", flush=True)
    return out


# ---------------------------------------------------------------------------
# (b) Momentum curto (ret_5m, ret_15m) puro e escalado por 1/sigma
# ---------------------------------------------------------------------------
def rv_beta_serie(dia):
    """RV por snapshot (60 snaps) e beta_CKS (cov(dmid, OFI5)/var 60 snaps)."""
    n = dia.n
    ofi = D.ofi_nivel(dia.pb, dia.qb, dia.pa, dia.qa, 5)
    ofi = np.concatenate([[0.0], ofi])[:n]
    dm = np.diff(dia.mid)
    rv = np.zeros(n)
    rv[1:] = np.convolve(dm ** 2, np.ones(W_BETA), mode="same")
    beta = np.zeros(n)
    for i in range(W_BETA, n):
        dd = dm[i - W_BETA:i]
        oo = ofi[i - W_BETA:i]
        m = min(len(dd), len(oo))
        v = np.var(oo[:m])
        if m > 2 and v > 0:
            beta[i] = float(np.cov(dd[:m], oo[:m])[0, 1] / v)
    return rv, beta


def _ret(dia, t, look):
    """Retorno do mid em t less t-look; None se cruza gap ou falta dado."""
    j1 = int(np.searchsorted(dia.bts, t - look))
    j2 = int(np.searchsorted(dia.bts, t))
    if j2 >= dia.n:
        return None
    if _cruza(float(dia.bts[j1]), float(dia.bts[j2]), dia.gaps):
        return None
    return float(dia.mid[j2] - dia.mid[j1])


def sinal_mom(dia, idxs, look, modo, sig):
    """Lado (+1/-1) por instante da grade: puro = sinal(ret); escalado = sinal(ret / sigma)."""
    out = {}
    for i in idxs:
        r = _ret(dia, float(dia.bts[i]), look)
        if r is None or r == 0:
            out[i] = 0
            continue
        if modo == "puro":
            out[i] = 1 if r > 0 else -1
        else:
            s = sig[i] if i < len(sig) else 1.0
            out[i] = 0 if s <= 0 else (1 if r / s > 0 else -1)
    return out


def grade(dia):
    """Primeiro snapshot de cada bucket de 300 s na janela comum."""
    see, out = set(), []
    for i in range(dia.n):
        b = int((float(dia.bts[i]) - float(dia.bts[0])) // GRADE_MOM)
        if b in see:
            continue
        see.add(b)
        out.append(int(i))
    return out


def frente_mom(dias, rvb):
    out = {}
    for td in DIAS:
        d = dias[td]
        rv, beta = rvb[td]
        g = grade(d)
        # sigma prevista: RV60 (dp dos dmid em 60 snaps) * beta_CKS normalizado
        # pelo beta mediano das janelas validas (so' snaps com janela cheia).
        bm = float(np.median(beta[beta != 0])) if np.any(beta != 0) else 1.0
        sig = np.sqrt(np.maximum(rv, 0.0)) * np.abs(beta / bm if bm else 1.0)
        row = {"n_grade": len(g), "beta_med": bm}
        for look in JAN_MOM:
            for modo in ("puro", "sigma"):
                s = sinal_mom(d, g, look, modo, sig)
                sel = sel_cd(d, [i for i in g if s.get(i, 0) != 0], GRADE_MOM)
                row[f"ret{int(look)}_{modo}"] = {
                    "n": len(sel),
                    "fv": bloco(d, sel, H_FUT, lambda i, s=s: s.get(i, 0)),
                }
        out[td] = row
        print(f"MOM {td} grade={len(g)} beta_med={bm:.3e}", flush=True)
    return out


def _veredito(out):
    """Agrega o sinal por braco: media do liquido A/B normalizado nos 5 dias."""
    res = {}
    for modo, bracos in (("ofi", ("h60", "h180", "h300")),
                         ("q", ("h60", "h180", "h300"))):
        for h in ("h60", "h180", "h300"):
            la, lb, al = [], [], []
            for td in DIAS:
                r = out["pc2"][modo][td][h]
                if r["liq_A"]["mean"] is not None:
                    la.append(r["liq_A"]["mean"])
                    lb.append(r["liq_B"]["mean"])
                if r["alpha"] is not None:
                    al.append(r["alpha"])
            n_pos = sum(1 for x in la if x > 0)
            res[f"pc2_{modo}_{h}"] = {
                "n_dias": len(la), "dias_liqA_pos": n_pos,
                "liqA_med_dias": None if not la else float(np.median(la)),
                "liqB_med_dias": None if not lb else float(np.median(lb)),
                "alpha_med_dias": None if not al else float(np.median(al))}
    for k in ("ret300_puro", "ret300_sigma", "ret900_puro", "ret900_sigma"):
        la, lb, al = [], [], []
        for td in DIAS:
            r = out["momentum"][td][k]["fv"]
            if r["liq_A"]["mean"] is not None:
                la.append(r["liq_A"]["mean"])
                lb.append(r["liq_B"]["mean"])
            if r["alpha"] is not None:
                al.append(r["alpha"])
        res[f"mom_{k}"] = {
            "n_dias": len(la), "dias_liqA_pos": sum(1 for x in la if x > 0),
            "liqA_med_dias": None if not la else float(np.median(la)),
            "liqB_med_dias": None if not lb else float(np.median(lb)),
            "alpha_med_dias": None if not al else float(np.median(al))}
    return res


def main(argv=None):
    dias = {}
    for dd in DIAS:
        dias[dd] = carrega(dd)
        print(f"carregado {dd}: {dias[dd].n} snaps", flush=True)
    feats = {dd: feat_pc2(dias[dd]) for dd in DIAS}
    rvb = {dd: rv_beta_serie(dias[dd]) for dd in DIAS}
    out = {
        "dia": list(DIAS),
        "fonte_custo": "sanitizacao.py (CUSTO_ATIVO=7.56, CUSTO_PASSIVO=2.56)",
        "horiz": list(HORIZ),
        "lat": LAT, "cooldown": CD,
        "pc2": frente_pc2(dias, feats),
        "momentum": frente_mom(dias, rvb),
    }
    out["resumo_veredito"] = _veredito(out)
    with open(os.path.join(RAIZ, "research", "exp_pc2_momentum.json"), "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("\n-> research/exp_pc2_momentum.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
