from __future__ import annotations

"""Continuacao / rompimento em Volume Bars (WINZ26, 5 pregoes, LODO 4->1).

Barras de volume executado (500 e 1500 contratos) na janela comum, sem cruzar
lacuna > GAP_ALERTA_S. Cada barra fechada com deslocamento direcional
(mid_fim - mid_ini != 0) e' candidata; entra +100 ms no lado do deslocamento
se beta_CKS ou acf1 (janela 60 s de retornos das barras) supera o percentil de
treino (p60/p75/p85), calculado LODO nos 4 dias de treino.

  beta_CKS: OFI L1-L5 normalizado pela profundidade, Kalman 1D (q=var*0.01)
            em dP = beta*MLOFI5, valor no snapshot de fechamento da barra.
  acf1    : autocorrelacao lag-1 dos retornos das barras cujo t1 cai nos
            60 s anteriores ao fechamento (minimo 3 retornos).

Saidas: 60/180/300 s (mid) e barreiras simetricas +-50/+100 pts com timeout
600 s. A barreira reporta o retorno do caminho (o que se realiza ao segurar
ate o toque ou o timeout), nao um premio artificial de toque. 1 posicao/vez
(cooldown 30 s entre entradas efetivadas). Controle aleatorio pareado por
horario e lado (semente 42). Custos congelados: liq_A = 7.56, liq_B = 2.56.

Uso: env -u PYTHONPATH .venv/bin/python research/exp_continuacao_vbars.py
Saida: research/exp_continuacao_vbars.json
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
ALVOS = (500.0, 1500.0)
PCTS = (60, 75, 85)
SENSORES = ("beta", "acf")
HORIZ = (60.0, 180.0, 300.0)
BARREIRAS = (50.0, 100.0)
TIMEOUT = 600.0
CD = 30.0
JAN_WIN = 60.0
LAT = 0.1
EXPIRA = 5.0


def serie_beta_cks(dia):
    """beta_CKS por snapshot: dP = beta*MLOFI5, Kalman 1D (q=var*0.01)."""
    ofi5 = D.ofi_nivel(dia.pb, dia.qb, dia.pa, dia.qa, 5)
    prof = (dia.qb[:, :5].sum(axis=1) + dia.qa[:, :5].sum(axis=1)) / 2.0
    prof_ant = np.concatenate([[prof[0]], prof[:-1]])
    ml5 = np.concatenate([[0.0], ofi5])
    ml5 = np.where(prof_ant > 0, ml5 / prof_ant, 0.0)[:dia.n]
    dP = np.concatenate([[0.0], np.diff(dia.mid)])
    r_b = float(np.var(dP)) or 1.0
    bet, _ = D.kalman_1d(dP, ml5, q=r_b * 0.01, r=r_b)
    return bet


def barras(dia, alvo):
    """Barras de volume de `alvo` contratos (sem cruzar lacuna > 3 s)."""
    ts = dia.ts
    vol = dia.vol
    sod = np.array([C._sod(t) for t in ts])
    idx = np.flatnonzero((sod >= C.SOD_LO) & (sod <= C.SOD_HI))
    out = []
    acc = 0.0
    i0 = None
    t1 = None
    for k in idx:
        t = float(ts[k])
        if i0 is None:
            i0 = int(k)
        elif t - t1 > S.GAP_ALERTA_S:
            acc = 0.0
            i0 = int(k)
        acc += float(vol[k])
        t1 = t
        if acc >= alvo:
            out.append({"t0": float(ts[i0]), "t1": t1, "i0": i0,
                        "i1": int(k), "vol": acc})
            acc = 0.0
            i0 = None
    return out


def anota_barras(dia, bars):
    """Preenche mid0/mid1/desloc, beta (fim da barra) e acf1 (60 s)."""
    t0s = np.array([b["t0"] for b in bars])
    t1s = np.array([b["t1"] for b in bars])
    j0 = np.clip(np.searchsorted(dia.bts, t0s), 0, dia.n - 1)
    j1 = np.clip(np.searchsorted(dia.bts, t1s), 0, dia.n - 1)
    beta = serie_beta_cks(dia)
    for k, b in enumerate(bars):
        b["mid0"] = float(dia.mid[j0[k]])
        b["mid1"] = float(dia.mid[j1[k]])
        b["desloc"] = b["mid1"] - b["mid0"]
        b["j1"] = int(j1[k])
        b["beta"] = float(beta[j1[k]])
    rets = np.array([b["desloc"] for b in bars])
    for k, b in enumerate(bars):
        lo = int(np.searchsorted(t1s, b["t1"] - JAN_WIN))
        seg = rets[lo:k]
        a = D.acf1(seg)
        b["acf"] = a if (len(seg) >= 3 and np.isfinite(a)) else float("nan")
    return bars


def _stats(v):
    a = np.asarray(v, dtype=float)
    return {"mean": float(a.mean()), "acerto": float((a > 0).mean())}


def exec_b(dia, i, lado, lado_t):
    """Execucao passiva+filha+catch-up (mecanica de experimento_fora_da_caixa)."""
    n = dia.n
    t0 = float(dia.bts[i])
    j0 = min(int(np.searchsorted(dia.bts, t0 + LAT)), n - 1)
    p_ent = float(dia.pb[j0, 0] if lado > 0 else dia.pa[j0, 0])
    q = float(dia.qb[j0, 0] if lado > 0 else dia.qa[j0, 0])
    if p_ent <= 0 or q <= 0:
        px = float(dia.pa[j0, 0] if lado > 0 else dia.pb[j0, 0])
        return px, float(dia.bts[j0])
    a = int(np.searchsorted(dia.ts, t0 + LAT))
    b = int(np.searchsorted(dia.ts, t0 + LAT + EXPIRA))
    for m in range(a, min(b, len(dia.ts))):
        j = min(int(np.searchsorted(dia.bts, dia.ts[m])), n - 1)
        if (lado > 0 and dia.pb[j, 0] < p_ent) or (lado < 0 and dia.pa[j, 0] > p_ent):
            return p_ent, float(dia.ts[m])
        if dia.last[m] == p_ent:
            if (lado > 0 and lado_t[m] < 0) or (lado < 0 and lado_t[m] > 0):
                q -= dia.vol[m]
            if q <= 0:
                return p_ent, float(dia.ts[m])
    jc = min(int(np.searchsorted(dia.bts, t0 + LAT + EXPIRA + LAT)), n - 1)
    px = float(dia.pa[jc, 0] if lado > 0 else dia.pb[jc, 0])
    return px, float(dia.bts[jc])


def pnl(dia, i, lado, h, lado_t):
    """(bruto, liq_A, liq_B) comprando/vendendo a mercado c/ +100 ms."""
    j0 = min(int(np.searchsorted(dia.bts, dia.bts[i] + LAT)), dia.n - 1)
    ta = float(dia.bts[j0])
    jm = int(np.searchsorted(dia.bts, ta + h))
    if jm >= dia.n:
        return None
    m = float(dia.mid[jm])
    pb_a = float(dia.pa[j0, 0] if lado > 0 else dia.pb[j0, 0])
    bruto = (m - pb_a) * lado
    pa_b, tb = exec_b(dia, i, lado, lado_t)
    jb = int(np.searchsorted(dia.bts, tb + h))
    liq_b = None if jb >= dia.n else (float(dia.mid[jb]) - pa_b) * lado - S.CUSTO_PASSIVO
    return bruto, bruto - S.CUSTO_ATIVO, liq_b


def barreira(dia, j1, lado, bw):
    """Retorno do caminho ate o toque da barreira ou timeout (mid->mid)."""
    j0 = min(int(np.searchsorted(dia.bts, dia.bts[j1] + LAT)), dia.n - 1)
    m_ent = float(dia.mid[j0])
    j = int(np.searchsorted(dia.bts, float(dia.bts[j0]) + TIMEOUT))
    j = min(max(j, j0 + 1), dia.n - 1)
    seg = dia.mid[j0:j + 1]
    caminho = (seg - m_ent) * lado
    hit = np.flatnonzero(caminho >= bw)
    k = int(hit[0]) if len(hit) else len(seg) - 1
    return float(caminho[k])


def sel_cd(bars, sensor, thr):
    """Candidatas (desloc != 0 e sensor > thr) com cooldown 30 s."""
    out, last = [], -1e9
    for b in bars:
        if b["desloc"] == 0.0:
            continue
        if not (np.isfinite(b[sensor]) and b[sensor] > thr):
            continue
        if b["t1"] - last < CD:
            continue
        out.append(b)
        last = b["t1"]
    return out


def eval_cfg(dia, bars, sensor, thr, rng, lado_t):
    """Avalia uma config no dia: n, acerto, bruto, liq A/B, barreiras, ctrl."""
    ents = sel_cd(bars, sensor, thr)
    out = {"thr": float(thr), "n": 0, "por_h": {}, "barreiras": {}}
    br, la, lb, ctrl = [], [], [], []
    bar = {bw: [] for bw in BARREIRAS}
    for b in ents:
        lado = 1 if b["desloc"] > 0 else -1
        j1 = b["j1"]
        ts = [pnl(dia, j1, lado, h, lado_t) for h in HORIZ]
        if any(t is None for t in ts):
            continue
        out["n"] += 1
        for h, t in zip(HORIZ, ts):
            out["por_h"].setdefault(str(int(h)), []).append(t[0])
        br.append(ts[0][0]); la.append(ts[0][1]); lb.append(ts[0][2])
        tc = pnl(dia, j1, 1 if rng.random() < 0.5 else -1, HORIZ[0], lado_t)
        ctrl.append(tc[0] if tc else None)
        for bw in BARREIRAS:
            bar[bw].append(barreira(dia, j1, lado, bw))
    if out["n"] == 0:
        return out
    out["bruto"] = _stats(br); out["liq_A"] = _stats(la)
    out["liq_B"] = _stats(lb)
    out["por_h"] = {k: _stats(v) for k, v in out["por_h"].items()}
    out["barreiras"] = {f"b{int(bw)}": _stats(v) for bw, v in bar.items()}
    cv = [x for x in ctrl if x is not None]
    out["ctrl"] = {"n": len(cv),
                   "mean": float(np.mean(cv)) if cv else None}
    out["alpha"] = (float(np.mean(br)) - float(np.mean(cv))) if cv else None
    return out


def carrega_dia(dd):
    d = C.carrega(dd)
    dados = {alvo: anota_barras(d, barras(d, alvo)) for alvo in ALVOS}
    return d, dados


def roda_fold(td, d, dados, cache):
    """LODO: limiar calculado nos 4 dias de treino; avalia no dia td."""
    rng = np.random.default_rng(42)
    lado_t = d.lado()
    out = {}
    for alvo in ALVOS:
        for sensor in SENSORES:
            vals = [np.array([b[sensor] for b in cache[dd][alvo]])
                    for dd in DIAS if dd != td]
            v = np.concatenate(vals)
            v = v[np.isfinite(v)]
            for pct in PCTS:
                key = f"{int(alvo)}|{sensor}|p{pct}"
                if len(v) == 0:
                    out[key] = {"thr": None, "n": 0}
                    continue
                thr = float(np.percentile(v, pct))
                out[key] = eval_cfg(d, dados[alvo], sensor, thr, rng, lado_t)
    return out


def _key_ord(k):
    a, s, p = k.split("|")
    return (int(a), s, int(p[1:]))


def imprime(por_dia):
    keys = sorted({k for dd in DIAS for k in por_dia[dd]}, key=_key_ord)
    for key in keys:
        print(f"\n== {key} ==")
        for dd in DIAS:
            r = por_dia[dd].get(key)
            if not r or r.get("n", 0) == 0:
                print(f"  {dd} n=0")
                continue
            b, la, lb, c = r["bruto"], r["liq_A"], r["liq_B"], r["ctrl"]
            be = " ".join(f"{k}:{v['mean']:+.2f}/{v['acerto']:.0%}"
                          for k, v in r["barreiras"].items())
            hm = " ".join(f"{h}:{v['mean']:+.2f}"
                          for h, v in r["por_h"].items())
            print(f"  {dd} n={r['n']:4d} acc={b['acerto']:.3f} "
                  f"bruto={b['mean']:+.2f} liqA={la['mean']:+.2f} "
                  f"liqB={lb['mean']:+.2f} alpha={r['alpha']:+.2f} "
                  f"ctrl={c['mean']:+.2f} {hm} {be}")


def agrega(por_dia):
    """Positivo em quantos dias + medias de 5 dias por config."""
    keys = sorted({k for dd in DIAS for k in por_dia[dd]}, key=_key_ord)
    out = {}
    for key in keys:
        rows = [por_dia[dd][key] for dd in DIAS
                if por_dia[dd].get(key, {}).get("n", 0) > 0]
        if not rows:
            out[key] = {"n_dias": 0}
            continue
        out[key] = {
            "n_dias": len(rows),
            "n_medio": float(np.mean([r["n"] for r in rows])),
            "bruto_medio": float(np.mean([r["bruto"]["mean"] for r in rows])),
            "liqA_medio": float(np.mean([r["liq_A"]["mean"] for r in rows])),
            "liqB_medio": float(np.mean([r["liq_B"]["mean"] for r in rows])),
            "alpha_medio": float(np.mean([r["alpha"] for r in rows])),
            "dias_bruto_pos": sum(1 for r in rows if r["bruto"]["mean"] > 0),
            "dias_liqA_pos": sum(1 for r in rows if r["liq_A"]["mean"] > 0),
            "dias_liqB_pos": sum(1 for r in rows if r["liq_B"]["mean"] > 0),
            "dias_alpha_pos": sum(1 for r in rows if r["alpha"] > 0),
        }
    return out


def imprime_agg(agg):
    print("\n== AGREGADO 5 DIAS ==")
    for key, a in agg.items():
        if not a.get("n_dias"):
            continue
        print(f"  {key:20s} n_med={a['n_medio']:6.1f} "
              f"bruto={a['bruto_medio']:+.2f} liqA={a['liqA_medio']:+.2f} "
              f"liqB={a['liqB_medio']:+.2f} alpha={a['alpha_medio']:+.2f} "
              f"dias(b,liqA,liqB,al)=( {a['dias_bruto_pos']},"
              f"{a['dias_liqA_pos']},{a['dias_liqB_pos']},"
              f"{a['dias_alpha_pos']})")


def main(argv=None):
    cache = {}
    for dd in DIAS:
        d, dados = carrega_dia(dd)
        cache[dd] = dados
        print(f"carregado {dd}: snaps={d.n} barras="
              + ",".join(f"{int(a)}:{len(dados[a])}" for a in ALVOS),
              flush=True)
    por_dia = {}
    for td in DIAS:
        d, dados = carrega_dia(td)
        por_dia[td] = roda_fold(td, d, dados, cache)
        print(f"fold {td} ok", flush=True)
    imprime(por_dia)
    agg = agrega(por_dia)
    imprime_agg(agg)
    with open(os.path.join(RAIZ, "research", "exp_continuacao_vbars.json"),
              "w") as fh:
        json.dump({"por_dia": por_dia, "agregado": agg}, fh,
                  default=float, indent=1)
    print("\n-> research/exp_continuacao_vbars.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
