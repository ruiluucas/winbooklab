from __future__ import annotations

"""Diagnostico dos sensores continuos da literatura sobre o book/tick.

Somente diagnostico (n=5 dias, sonde de pipeline). NAO promove nada.
Dados: banco `mercado` (Timescale) -> sanitizacao congelada em sanitizacao.py.
Schema real do book (confirmado 20/12/2026):
    lado=2 (BID): niveis 0..9, preco decrescente (nivel 0 = best bid)
    lado=1 (ASK): niveis 10..19, preco crescente (nivel 10 = best ask)
Nao usar "nivel 0..4 BID / 5..9 ASK" -- nao existe neste banco.

Secoes:
  1. Barras de volume (500 contratos) vs barras de tempo (5s, 15s):
     autocorrelacao lag-1 e curtose excessiva; fronteira de sessao e
     nao atravessar lacuna > GAP_ALERTA_S.
  2. OFI L1 vs MLOFI (L1-L5) normalizado pela profundidade:
     contemporaneo (R2 de dP_t vs OFI_t) e preditivo (corr com dP_{t+15,30,60s}).
  3. Kalman 1D no beta_t do OFI (dP = beta_t*OFI + eps): ADF antes, beta e
     residuo padronizado z dia a dia (laterais vs direcionais).
  4. Kalman 1D no microprice vs (microprice - mid) bruto: reducao de ruido,
     corr com dP futuro 15/30/60s com t-stat e quebra por dia.

Regua: t > 3,0 para multiplos testes. Taxa de cancelamento: heuristica
exploratoria, marcada como tal.

Uso: .venv/bin/python research/diagnostico_sensores_literatura.py [--dias ...]
"""
import argparse
import math
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402

DIAS = S.DIAS_PADRAO
VOL_BARRA = 500.0
HORIZONTES = (15, 30, 60)


# --------------------------------------------------------------------------
# Dados
# --------------------------------------------------------------------------
def le_dia(dia: str):
    """Ticks sanitizados + book, alinhados por tempo.

    Retorna dict com arrays numpy:
      ts, bid, ask, last, vol, lado, e book por snapshot:
      bts, bid_l(10), ask_l(10) (preco, vol) dos niveis.
    """
    import psycopg2
    cur = psycopg2.connect(S._dsn()).cursor()

    cur.execute("""
        SELECT ts, bid, ask, last, volume, flags_tick
        FROM tick
        WHERE ts::date=%s AND volume > 0
        ORDER BY ts
    """, (dia,))
    rows = cur.fetchall()
    ts, bid, ask, last, vol, lado = [], [], [], [], [], []
    for t, b, a, l, v, f in rows:
        if not b or not a or b <= 0 or a <= 0 or a < b or l is None or l <= 0:
            continue
        ts.append(t.timestamp())
        bid.append(float(b))
        ask.append(float(a))
        last.append(float(l))
        vol.append(float(v))
        lado.append(S.flags_para_lado(f, l, b, a))

    # Book: lado=2 BID niveis 0..9, lado=1 ASK niveis 10..19
    cur.execute("""
        SELECT ts, lado, nivel, preco, volume
        FROM book
        WHERE ts::date=%s
        ORDER BY ts, lado, nivel
    """, (dia,))
    bro = {}
    for t, lado_b, nivel, preco, v in cur.fetchall():
        tt = round(t.timestamp(), 6)
        d = bro.setdefault(tt, {1: {}, 2: {}})
        d[int(lado_b)][int(nivel)] = (float(preco), float(v))
    bts = sorted(bro.keys())
    div = {
        "ts": np.array(ts), "bid": np.array(bid), "ask": np.array(ask),
        "last": np.array(last), "vol": np.array(vol), "lado": np.array(lado),
        "bts": np.array(bts), "bro": bro,
    }
    return div


def _book_arrays(bro, bts):
    """Matrizes (n_snap x 10) de preco e volume para BID e ASK."""
    nb = len(bts)
    pb = np.zeros((nb, 10)); qb = np.zeros((nb, 10))
    pa = np.zeros((nb, 10)); qa = np.zeros((nb, 10))
    for i, t in enumerate(bts):
        d = bro[t]
        for k in range(10):
            p, q = d[2].get(k, (0.0, 0.0))     # BID nivel 0..9
            pb[i, k] = p; qb[i, k] = q
            p2, q2 = d[1].get(10 + k, (0.0, 0.0))  # ASK nivel 10..19
            pa[i, k] = p2; qa[i, k] = q2
    return pb, qb, pa, qa


# --------------------------------------------------------------------------
# Barras
# --------------------------------------------------------------------------
def barras_volume(ts, vol, ts_ini, ts_fim, alvo=VOL_BARRA, gaps_l=()):
    """Barras de volume: acumula vol ate atingir `alvo` dentro da sessao.

    Nao atravessa lacuna > GAP_ALERTA_S nem a fronteira de sessao.
    Retorna lista de (t_fim, volume, n_ticks, t_ini, t_fim).
    """
    out = []
    acc = 0.0
    t_ini = None
    t_fim = None
    n = 0
    for t, v in zip(ts, vol):
        t = float(t)
        if t < ts_ini or t > ts_fim:
            continue
        if t_ini is None:
            t_ini = t
        elif t_fim is not None and (t - t_fim) > S.GAP_ALERTA_S:
            if acc > 0:
                out.append((t_fim, acc, n, t_ini, t_fim))
            acc = 0.0; n = 0; t_ini = t
        acc += float(v)
        n += 1
        t_fim = t
        if acc >= alvo:
            out.append((t_fim, acc, n, t_ini, t_fim))
            acc = 0.0; n = 0; t_ini = None
    return out


def barras_tempo(ts, ts_ini, ts_fim, passo, gaps_l=()):
    """Barras de tempo fixo de `passo` segundos dentro da sessao."""
    out = []
    k = math.ceil((ts_ini) / passo) * passo
    while k <= ts_fim:
        out.append(k)
        k += passo
    return out


def acf1(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 3:
        return float("nan")
    x = x - x.mean()
    d = (x * x).sum()
    if d == 0:
        return float("nan")
    return float((x[1:] * x[:-1]).sum() / d)


def curtose_excesso(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 4:
        return float("nan")
    m = x.mean(); s = x.std()
    if s == 0:
        return float("nan")
    return float(((x - m) ** 4).mean() / s ** 4 - 3.0)


# --------------------------------------------------------------------------
# OFI
# --------------------------------------------------------------------------
def ofi_l1(pb0, qb0, pa0, qa0, pb1, qb1, pa1, qa1):
    """OFI classico de 1 nivel (Cont-Kukanov-Stoikov)."""
    dw_b = np.where(pb1 > pb0, qb1, np.where(pb1 == pb0, qb1 - qb0, -qb0))
    dw_a = np.where(pa1 > pa0, -qa0, np.where(pa1 == pa0, qa1 - qa0, qa1))
    return dw_b - dw_a


def ofi_nivel(pb, qb, pa, qa, k):
    """OFI somando os k primeiros niveis (L1..Lk)."""
    s = ofi_l1(pb[:-1, 0], qb[:-1, 0], pa[:-1, 0], qa[:-1, 0],
               pb[1:, 0], qb[1:, 0], pa[1:, 0], qa[1:, 0])
    for j in range(1, k):
        s = s + ofi_l1(pb[:-1, j], qb[:-1, j], pa[:-1, j], qa[:-1, j],
                       pb[1:, j], qb[1:, j], pa[1:, j], qa[1:, j])
    return s


def normaliza(ofi, prof):
    prof = np.asarray(prof, dtype=float)
    out = np.where(prof > 0, ofi / prof, 0.0)
    return out


def r2_simples(x, y):
    """R2 da regressao y ~ x (sem intercepto? com intercepto)."""
    x = np.asarray(x, dtype=float); y = np.asarray(y, dtype=float)
    if len(x) < 3 or x.std() == 0 or y.std() == 0:
        return float("nan"), float("nan")
    b = np.cov(x, y)[0, 1] / x.var()
    a = y.mean() - b * x.mean()
    pred = a + b * x
    ss_res = ((y - pred) ** 2).sum()
    ss_tot = ((y - y.mean()) ** 2).sum()
    if ss_tot == 0:
        return float("nan"), float("nan")
    return float(1 - ss_res / ss_tot), float(b)


def pearson(x, y):
    x = np.asarray(x, dtype=float); y = np.asarray(y, dtype=float)
    if len(x) < 3 or x.std() == 0 or y.std() == 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def tstat_corr(r, n):
    if n < 4 or not np.isfinite(r) or abs(r) >= 1:
        return float("nan")
    return float(r * math.sqrt((n - 2) / (1 - r * r)))


# --------------------------------------------------------------------------
# ADF / KPSS simples
# --------------------------------------------------------------------------
def adf_stat(x, lag=1):
    """Estatistica ADF (com constante) via OLS manual."""
    x = np.asarray(x, dtype=float)
    if len(x) < lag + 10:
        return float("nan")
    dx = np.diff(x)
    y = dx[lag:]
    n = len(y)
    X = [np.ones(n)]
    X.append(x[lag:-1] if len(x[lag:-1]) == n else x[lag:lag + n])
    for j in range(1, lag + 1):
        X.append(dx[lag - j: len(dx) - j])
    X = np.column_stack(X)
    try:
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        resid = y - X @ beta
        s2 = (resid @ resid) / (n - X.shape[1])
        cov = s2 * np.linalg.pinv(X.T @ X)
        se = math.sqrt(max(cov[1, 1], 1e-18))
        return float(beta[1] / se)
    except Exception:
        return float("nan")


# --------------------------------------------------------------------------
# Kalman 1D
# --------------------------------------------------------------------------
def kalman_1d(y, x, q=1e-4, r=1.0):
    """Kalman 1D: y_t = beta_t*x_t + eps_t, beta_t = beta_{t-1} + w_t.

    Retorna beta_hat (n), z (n) residuo padronizado.
    """
    y = np.asarray(y, dtype=float); x = np.asarray(x, dtype=float)
    n = len(y)
    b = 0.0
    p = 1.0
    betas = np.zeros(n)
    z = np.zeros(n)
    for i in range(n):
        if x[i] == 0:
            betas[i] = b
            z[i] = 0.0
            continue
        pred = b * x[i]
        s = p * x[i] * x[i] + r
        k = p * x[i] / s
        b = b + k * (y[i] - pred)
        p = (1 - k * x[i]) * p + q
        betas[i] = b
        z[i] = (y[i] - pred) / math.sqrt(s)
    return betas, z


def kalman_microprice(mid, micro, q=1e-4, r=1.0):
    """Kalman 1D: estado x_t, observacao z_t = x_t + v_t (v~N(0,r)), x_t = x_{t-1} + w_t.

    x_hat inicia na primeira observacao; p inicia em r (incerteza do estado).
    Retorna (x_hat, v_padronizado) com v = z - x_pred, padronizado por sqrt(S).
    """
    mid = np.asarray(mid, dtype=float); micro = np.asarray(micro, dtype=float)
    n = len(mid)
    x = micro[0]
    p = r
    out = np.zeros(n); z = np.zeros(n)
    for i in range(n):
        if i > 0:
            p = p + q                 # predicao
            s = p + r                 # variancia da inovacao
            k = p / s
            v = micro[i] - x
            x = x + k * v
            p = (1.0 - k) * p
            out[i] = x
            z[i] = v / math.sqrt(s)
        else:
            out[i] = x
            z[i] = 0.0
    return out, z


# --------------------------------------------------------------------------
# Analise por dia
# --------------------------------------------------------------------------
def analisa_dia(dia):  # noqa: PLR0915
    print(f"\n{'='*78}\nDIA {dia}\n{'='*78}", flush=True)
    d = le_dia(dia)
    ts = d["ts"]; bid = d["bid"]; ask = d["ask"]; vol = d["vol"]
    ts_ini, ts_fim = S.sessao_dia(dia)
    gaps_l = S.gaps(ts.tolist())
    res = {"dia": dia, "ticks": int(len(ts)), "snaps": int(len(d["bts"])),
           "lacunas": len(gaps_l), "barras": {}, "ofi": {}, "kalman_ofi": {},
           "kalman_micro": {}}
    print(f"ticks sanitizados={len(ts)}  snaps={len(d['bts'])}  "
          f"lacunas>{S.GAP_ALERTA_S}s={len(gaps_l)}  "
          f"sessao={ts_ini:.0f}..{ts_fim:.0f}")
    if len(ts) == 0:
        return res

    # ---------- 1. barras ----------
    mid = (bid + ask) / 2.0
    bv = barras_volume(ts, vol, ts_ini, ts_fim, VOL_BARRA, gaps_l)
    print(f"\n-- 1. Barras de volume ({VOL_BARRA:.0f} contr) --")
    print(f"  n_barras={len(bv)}")
    # retorno da barra = mid no fim - mid no inicio (via indice de tick)
    ts_idx = np.searchsorted(ts, np.array([row[0] for row in bv]))
    ret_bv = np.diff(mid[ts_idx]) if len(ts_idx) > 1 else np.array([])
    print(f"  ACF1={acf1(ret_bv):.4f}  curtose_exc={curtose_excesso(ret_bv):.3f}  "
          f"n={len(ret_bv)}")
    res["barras"]["vol"] = {"n_barras": len(bv), "acf1": acf1(ret_bv),
                            "kurt": curtose_excesso(ret_bv)}

    for passo in (5, 15):
        bts_t = barras_tempo(ts, ts_ini, ts_fim, passo, gaps_l)
        idx = np.searchsorted(ts, np.array(bts_t))
        idx = idx[idx < len(mid)]
        r_t = np.diff(mid[idx]) if len(idx) > 1 else np.array([])
        print(f"  tempo {passo:2d}s: n={len(r_t)}  ACF1={acf1(r_t):.4f}  "
              f"curtose_exc={curtose_excesso(r_t):.3f}")
        res["barras"][f"t{passo}"] = {"n": len(r_t), "acf1": acf1(r_t),
                                      "kurt": curtose_excesso(r_t)}

    # ---------- 2. OFI vs MLOFI ----------
    pb, qb, pa, qa = _book_arrays(d["bro"], d["bts"])
    bts = d["bts"]
    if len(bts) > 2:
        # mid do book por snapshot
        b_mid = (pa[:, 0] + pb[:, 0]) / 2.0
        dP = np.diff(b_mid)
        # OFI L1 (niveis 0) e MLOFI L1..L5
        ofi1 = ofi_nivel(pb, qb, pa, qa, 1)
        ofi5 = ofi_nivel(pb, qb, pa, qa, 5)
        prof = (qb[:, :5].sum(axis=1) + qa[:, :5].sum(axis=1)) / 2.0
        prof_ant = np.roll(prof, 1); prof_ant[0] = prof[0]
        on1 = normaliza(ofi1, prof_ant[:-1] if len(prof_ant) > 1 else prof)
        on5 = normaliza(ofi5, prof_ant[:len(ofi5)])
        # alinhar tamanhos: dP tem len(bts)-1; ofi1/ofi5 tambem
        n = min(len(dP), len(on1), len(on5))
        dP = dP[:n]; on1 = on1[:n]; on5 = on5[:n]
        r2_1, b_1 = r2_simples(on1, dP)
        r2_5, b_5 = r2_simples(on5, dP)
        res["ofi"]["contemporaneo"] = {
            "n": n, "r2_l1": r2_1, "beta_l1": b_1,
            "r2_mlofi5": r2_5, "beta_mlofi5": b_5}
        print(f"\n-- 2. OFI L1 vs MLOFI (L1-L5), normalizado por profundidade --")
        print(f"  contemporaneo: R2(L1)={r2_1:.4f} beta={b_1:.3f} | "
              f"R2(MLOFI5)={r2_5:.4f} beta={b_5:.3f}  (n={n})")
        for h in HORIZONTES:
            # dP futuro: do snapshot t ate t+h => usa indice de tempo
            j = np.searchsorted(bts, bts + h)
            j = np.clip(j, 0, len(bts) - 1)
            fut = b_mid[j] - b_mid
            m = min(len(fut), len(on1))
            r1 = pearson(on1[:m], fut[:m])
            r5 = pearson(on5[:m], fut[:m])
            t1 = tstat_corr(r1, m); t5 = tstat_corr(r5, m)
            print(f"  +{h:2d}s  corr(OFI_L1)={r1:+.4f} t={t1:+.2f} | "
                  f"corr(MLOFI5)={r5:+.4f} t={t5:+.2f}")
            res["ofi"][f"h{h}"] = {"n": m, "r_l1": r1, "t_l1": t1,
                                   "r_mlofi5": r5, "t_mlofi5": t5}

        # ---------- 3. Kalman no beta do OFI ----------
        adf_dp = adf_stat(dP, 1); adf_of = adf_stat(on5, 1)
        print(f"\n-- 3. Kalman 1D no beta_t do OFI (dP = beta*MLOFI5 + eps) --")
        print(f"  ADF(dP)={adf_dp:.2f}  ADF(MLOFI5)={adf_of:.2f}")
        # escala: r = var(dP), q = 1% de r (beta varia devagar entre dias)
        r_b = float(np.var(dP)) or 1.0
        q_b = r_b * 0.01
        bet, zt = kalman_1d(dP, on5, q=q_b, r=r_b)
        print(f"  beta: media={bet.mean():.4f} sd={bet.std():.4f} "
              f"p05={np.percentile(bet,5):.4f} p95={np.percentile(bet,95):.4f}")
        print(f"  z: media={zt.mean():.3f} sd={zt.std():.3f} "
              f"|z|>3={(np.abs(zt)>3).mean():.3f}")
        res["kalman_ofi"] = {
            "adf_dp": adf_dp, "adf_mlofi5": adf_of,
            "beta_medio": float(bet.mean()), "beta_sd": float(bet.std()),
            "beta_p05": float(np.percentile(bet, 5)),
            "beta_p95": float(np.percentile(bet, 95)),
            "z_sd": float(zt.std()), "z_gt3": float((np.abs(zt) > 3).mean())}

        # ---------- 4. Kalman no microprice ----------
        qb_l1 = qb[:, 0]; qa_l1 = qa[:, 0]
        soma = qb_l1 + qa_l1
        micro = np.where(soma > 0,
                         pb[:, 0] + (pa[:, 0] - pb[:, 0]) * qb_l1 / soma,
                         b_mid)
        micro_f = micro.copy()
        for i in range(1, len(micro_f)):
            if soma[i] == 0:
                micro_f[i] = micro_f[i - 1]

        # O objeto comparavel e' (micro - mid) vs dP futuro, e o Kalman
        # aplicado ao DESVIO (micro - mid), nao ao nivel (nivel tem
        # nao-estacionariedade e correlacao mecanica com dP futuro).
        desvio = micro_f - b_mid
        # Kalman 1D no DESVIO em si (estado = desvio limpo, obs = desvio),
        # para nao perder precisao somando ao nivel do mid (~1.7e5 pts).
        r_var = float(np.var(desvio)) or 1e-4
        q_var = r_var * 0.01
        zeros = np.zeros(len(desvio))
        dev_km, zk = kalman_microprice(zeros, desvio, q=q_var, r=r_var)
        desvio_km = dev_km

        df_mid = np.abs(np.diff(b_mid)).mean()
        df_mic = np.abs(np.diff(micro_f)).mean()
        df_km = np.abs(np.diff(desvio_km)).mean()
        print(f"\n-- 4. microprice - mid (e Kalman 1D no desvio) --")
        print(f"  |d| medio: mid={df_mid:.3f}  micro={df_mic:.3f}  "
              f"kalman-dev={df_km:.3f}")
        print(f"  desvio: sd={desvio.std():.3f}")
        res["kalman_micro"]["d_medio"] = {
            "mid": float(df_mid), "micro": float(df_mic),
            "kalman_dev": float(df_km)}
        res["kalman_micro"]["desvio_sd"] = float(desvio.std())
        for h in HORIZONTES:
            j = np.clip(np.searchsorted(bts, bts + h), 0, len(bts) - 1)
            fut = b_mid[j] - b_mid
            for nome, serie in (("micro-mid", desvio),
                                ("kalman-dev", desvio_km)):
                m = min(len(fut), len(serie))
                r = pearson(serie[:m], fut[:m])
                t = tstat_corr(r, m)
                print(f"    {nome:11s} +{h:2d}s corr={r:+.4f} t={t:+.2f}  n={m}")
                res["kalman_micro"].setdefault(nome, {})[f"h{h}"] = {
                    "n": m, "r": r, "t": t}
        print(f"  z_kalman |z|>3={ (np.abs(zk)>3).mean():.3f}  "
              f"(heuristica exploratoria)")
        print(f"  z_micro  mean={zk.mean():.2f} sd={zk.std():.2f}")
        res["kalman_micro"]["z_gt3"] = float((np.abs(zk) > 3).mean())
        res["kalman_micro"]["z_sd"] = float(zk.std())
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", nargs="*", default=None)
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)
    dias = args.dias or list(DIAS)
    saida = []
    for dia in dias:
        try:
            saida.append(analisa_dia(dia))
        except Exception as e:  # noqa: BLE001
            print(f"ERRO {dia}: {e}")
            saida.append({"dia": dia, "erro": str(e)})
    if args.json:
        import json
        with open(args.json, "w") as f:
            json.dump(saida, f, ensure_ascii=False, indent=1, default=float)
        print(f"\n-> {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
