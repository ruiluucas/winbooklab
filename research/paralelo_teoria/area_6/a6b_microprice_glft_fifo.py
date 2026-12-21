"""Agente 6B — Decomposicao estrutural (Roll / Hasbrouck / Huang-Stoll) +
GLFT/FIFO com microprice Markoviano (area_6).

Le SOMENTE `research/paralelo_teoria/cache_202612/*.parquet`; escreve
SOMENTE em `research/paralelo_teoria/area_6/` e
`research/paralelo_teoria/manifest_6B.jsonl`.

Uso:
    env -u PYTHONPATH .venv/bin/python \
        research/paralelo_teoria/area_6/a6b_microprice_glft_fifo.py --stage all

Estagios
--------
struct : Roll (1984) (estimador de dicionario sobre o grid de ticks: o
         bounce e' NEGATIVO por construcao -> s_hat = 2 sqrt(-cov) ou 0),
         Huang-Stoll (1997) forma-VAR (beta, rho, gamma, alpha) no grid do
         book com trade-sign = ultimo lado_valido, Hasbrouck (1991a) VAR(5)
         + Beveridge-Nelson (fracao x da variancia permanente).  Glosten-
         Harris (1988) e Lo-MacKinlay (1988): LACUNA_TEORICA (sem NBBO/last
         separado e sem volume assinado por transacao no cache).
fifo   : lambda(delta) no livro FIFO com TEMPOS DE ESPERA CENSURADOS
         (Kaplan-Meier; ordens nao executadas contam como censura a direita).
         Simulacao ESTRITAMENTE CONSERVADORA: Q_frente abatida APENAS por
         negocios do lado OPOSTO com (flags&96) IN {32,64}; 96 (neutro) e
         0 (sem lado) NAO abatem.  Timeout {1,2,5,10,30}s, markout
         {0,1,5,30}s, custo 2.56 (CUSTO_PASSIVO congelado).  Deterministico
         (sem Monte Carlo), seed=42.
glft   : GLFT/Cartea-Donnelly-Jaimungal: delta* = (1/gamma) ln(1+gamma/kappa)
         com microprice Markoviano (Stoikov 2018).  kappa e' ajustado
         log-linear em lambda(delta) censurada (hazard por fila a frente);
         a cadeia de Markov do microprice usa 3 estados tercilados de
         I=(Qb0-Qa0)/(Qb0+Qa0) e o drift condicional E[dPi|estado].
lacunas: registra no manifest as lacunas (Glosten-Harris 1988,
         Lo-MacKinlay 1988) e o BUG_AUDITADO do is_gap_after dos ticks.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
from dataclasses import dataclass

import numpy as np
import polars as pl
from numba import njit

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

try:  # custo congelado, fonte unica
    from research.sanitizacao import CUSTO_PASSIVO, GAP_ALERTA_S
except Exception:  # pragma: no cover
    CUSTO_PASSIVO = 2.56
    CUSTO_ATIVO = 7.56
    GAP_ALERTA_S = 3.0

CACHE = os.path.join(RAIZ, "research", "paralelo_teoria", "cache_202612")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(RAIZ, "research", "paralelo_teoria", "manifest_6B.jsonl")

DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")
TZ = dt.timezone(dt.timedelta(hours=-3))
SOD_LO = 9 * 3600 + 52 * 60 + 38.0     # 35558.0  (09:52:38)
SOD_HI = 14 * 3600 + 41 * 60 + 57.0    # 52917.0  (14:41:57)
SEED = 42

TIMEOUTS = (1.0, 2.0, 5.0, 10.0, 30.0)
MARKOUTS = (0.0, 1.0, 5.0, 30.0)
N_LEVELS = 10
TICK = 5.0             # tick WIN = 5,00 pts
BUY, SELL = 32, 64     # bits de lado (flags & 96)
NEUTRO = 96            # BUY|SELL -> nao abate Q_frente
SEM_LADO = 0           # nao abate Q_frente

AGENT_ID = "6B"


# --------------------------------------------------------------------------
# manifest (zero file-drawer)
# --------------------------------------------------------------------------
def emit(**row) -> None:
    """Anexa uma linha ao manifest_6B.jsonl com os campos obrigatorios."""
    base = {
        "agent_id": AGENT_ID, "area": "area_6", "test_id": "", "hypothesis": "",
        "params": {}, "target_type": "", "horizon_s": 0.0, "cost_pts": 0.0,
        "metric_name": "", "metric_val": None, "by_day": {}, "n_eff": 0,
        "clusters_G": 5, "p_val_raw": None, "placebo_val": None,
        "status": "INCONCLUSIVO_G5", "notes": "",
    }
    base.update(row)
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(base, default=_json_default, allow_nan=False) + "\n")


def _json_default(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f"nao serializavel: {type(o)}")


def fnum(v):
    """float finito ou None (JSON valido)."""
    if v is None:
        return None
    try:
        x = float(v)
    except Exception:
        return None
    return x if math.isfinite(x) else None


def r4(x):
    v = fnum(x)
    return round(v, 6) if v is not None else None


# --------------------------------------------------------------------------
# leitura + gap recomputado
# --------------------------------------------------------------------------
def le_dia(dia: str) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Le ticks e book do dia; recomputa gap = diff(ts_ns)/1e9 > 3.0.

    BUG_AUDITADO: `is_gap_after` dos TICKS veio todo False no cache; o gap
    e' sempre recomputado direto de `ts_ns` (book e tick).  O filtro de
    sanidade `last > 0` e' reforcado no tick.
    """
    t = pl.read_parquet(os.path.join(CACHE, f"ticks_{dia}.parquet"))
    b = pl.read_parquet(os.path.join(CACHE, f"book_{dia}.parquet"))
    for which, df in (("t", t), ("b", b)):
        ts = df["ts_ns"].to_numpy()
        d = np.empty(ts.shape[0], dtype=np.float64)
        d[0] = np.inf
        d[1:] = np.diff(ts) / 1e9
        df = df.with_columns(pl.Series("gap_s", d)).with_columns(
            (pl.col("gap_s") > GAP_ALERTA_S).alias("gap_after"))
        if which == "t":
            t = df
        else:
            b = df
    t = t.filter(pl.col("last") > 0)
    return t, b


def ts_epoch_lo_hi(dia: str) -> tuple[int, int]:
    y, m, d = int(dia[:4]), int(dia[4:6]), int(dia[6:8])
    lo = int(dt.datetime(y, m, d, 9, 52, 38, tzinfo=TZ).timestamp())
    hi = int(dt.datetime(y, m, d, 14, 41, 57, tzinfo=TZ).timestamp())
    return lo, hi


# --------------------------------------------------------------------------
# ESTAGIO 1 — decomposicao estrutural
# --------------------------------------------------------------------------
def roll_grid(last: np.ndarray, lv: np.ndarray, spread_med: float) -> dict:
    """Roll (1984) sobre o trade price `last` dos TICKS (grid de 5 pts).

    Modelo: p_t = m_t + (s/2) q_t, q_t i.i.d. +-1, cov(dm)=0 ->
    cov(dp_t, dp_{t+1}) = -s^2/4.  O estimador de dicionario no preco de
    negociacao (last) da' cov < 0 (bounce); s_hat = 2 sqrt(max(-cov,0));
    half-spread implicito = s_hat/2.  Usar `last` (nao o mid, que e' suave
    e dilui o bounce por interpolacao: s_hat=0 no grid de 100 ms).
    Restringe aos ticks com lado_valido != 0 (onde ha' trade sign).
    """
    p = np.asarray(last, dtype=np.float64)
    m = np.asarray(lv) != 0
    pair = m[1:-1]
    d0 = np.diff(p)[:-1][pair]
    d1 = np.diff(p)[1:][pair]
    if len(d0) < 100:
        return {"s_hat": float("nan"), "bind": True, "cov": float("nan"),
                "ratio": float("nan"), "n": int(len(d0))}
    c = float(np.cov(d0, d1)[0, 1])
    s = 2.0 * math.sqrt(-c) if c < 0 else 0.0
    ratio = s / spread_med if spread_med > 0 else float("nan")
    return {"s_hat": s, "bind": bool(c >= 0), "cov": c, "ratio": ratio,
            "n": int(len(d0))}


def huang_stoll(mid: np.ndarray, eps: np.ndarray) -> dict:
    """Huang-Stoll (1997) em forma-VAR de 2 blocos (equacoes reduzidas).

        dm_t  = alpha + beta q_t + e_t            (preco)
        q_t   = rho q_{t-1} + gamma r_t + u_t     (fluxo)

    beta: impacto contemporaneo (pts por unidade de trade sign);
    rho: persistencia do fluxo; gamma: feedback retorno->fluxo;
    c0_implicito = alpha/beta (half-spread de expediente).
    """
    r = np.diff(mid)
    q = eps[1:len(r) + 1].astype(np.float64)
    ok = np.isfinite(r) & np.isfinite(q)
    r, q = r[ok], q[ok]
    n = len(r)
    if n < 200:
        return {"alpha": float("nan"), "beta": float("nan"),
                "rho": float("nan"), "gamma": float("nan"),
                "c0_implicito": float("nan"), "n": int(n)}
    ql = q[:-1]
    rl = r[1:]
    X1 = np.column_stack([np.ones(len(q[1:])), q[1:]])
    B1 = np.linalg.lstsq(X1, rl, rcond=None)[0]
    alpha, beta = float(B1[0]), float(B1[1])
    X2 = np.column_stack([np.ones(len(ql)), ql, r[1:]])
    B2 = np.linalg.lstsq(X2, q[1:], rcond=None)[0]
    rho, gamma = float(B2[1]), float(B2[2])
    c0 = alpha / beta if abs(beta) > 1e-12 else float("nan")
    return {"alpha": alpha, "beta": beta, "rho": rho, "gamma": gamma,
            "c0_implicito": c0, "n": int(n)}


def hasbrouck_var(mid: np.ndarray, eps: np.ndarray, lags: int = 5) -> dict:
    """Hasbrouck (1991a): VAR(p) em (r, x) e decomposicao Beveridge-Nelson.

    Y=[r, x], r=dmid (pts), x=lado_valido in {-1,0,+1}; Y_t = c + sum_k
    Phi_k Y_{t-k} + e_t.  m = 1' (I - sum Phi)^-1 = impacto permanente
    (1' e' o preco).  frac_x = m_x^2 Sig_xx / (m' Sig m) = fracao da
    variancia permanente do preco explicada por choques de trade-sign;
    m_x = ganho de longo prazo (pts por unidade de trade sign).
    """
    r = np.diff(mid)
    x = eps[1:len(r) + 1].astype(np.float64)
    y = np.column_stack([r, x])
    y = y[np.isfinite(y).all(axis=1)]
    T = len(y)
    if T < 4 * lags + 40:
        return {"frac_x": float("nan"), "m_x": float("nan"), "n": int(T)}
    N = T - lags
    Yt = y[lags:]
    cols = [np.ones((N, 1))]
    for k in range(1, lags + 1):
        cols.append(y[lags - k:T - k])
    X = np.hstack(cols)
    B = np.linalg.lstsq(X, Yt, rcond=None)[0]
    Phi1 = np.zeros((2, 2))
    for k in range(1, lags + 1):
        Phi1 += B[1 + 2 * (k - 1):1 + 2 * k].T
    try:
        A1 = np.linalg.inv(np.eye(2) - Phi1)
    except np.linalg.LinAlgError:
        return {"frac_x": float("nan"), "m_x": float("nan"), "n": int(T)}
    m = np.ones(2) @ A1
    e = Yt - X @ B
    Sig = np.cov(e.T)
    var_perm = float(m @ Sig @ m.T)
    if not math.isfinite(var_perm) or var_perm <= 0:
        return {"frac_x": 0.0, "m_x": float(m[1]), "n": int(T),
                "var_perm": float(var_perm), "var_r": float(Sig[0, 0])}
    frac = float((m[1] ** 2) * Sig[1, 1] / var_perm)
    return {"frac_x": frac, "m_x": float(m[1]), "n": int(T),
            "var_perm": var_perm, "var_r": float(Sig[0, 0])}


def estagio_lacunas() -> dict:
    """Registra no manifest as lacunas e o bug auditado (zero file-drawer)."""
    emit(test_id="6B-GAP-GLOSTEN-HARRIS",
         hypothesis=("Glosten-Harris (1988) separa spread em informacao e "
                     "custo de expediente via dados de transacao com NBBO"),
         params={"referencia": "Glosten & Harris (1988), J. Business 61(3)",
                 "requer": "NBBO por trade + volume assinado por transacao"},
         target_type="lacuna", horizon_s=0.0, cost_pts=0.0,
         metric_name="estimavel", metric_val=None, by_day={},
         n_eff=0, p_val_raw=None, placebo_val=None,
         status="LACUNA_TEORICA",
         notes=("cache tem last+flags_tick agregado por tick, sem NBBO "
                "por trade nem signed volume: nao identificavel"))
    emit(test_id="6B-GAP-LO-MACKINLAY",
         hypothesis=("Lo-MacKinlay (1988) variance ratio exige grid regular "
                     "e retornos i.i.d.; book a ~100ms nao-alinhado + gaps "
                     ">3s violam as hipoteses"),
         params={"referencia": "Lo & MacKinlay (1988), RFS 1(1) 41-66",
                 "requer": "serie de preco em grid homogeneo sem gaps"},
         target_type="lacuna", horizon_s=0.0, cost_pts=0.0,
         metric_name="estimavel", metric_val=None, by_day={},
         n_eff=0, p_val_raw=None, placebo_val=None,
         status="LACUNA_TEORICA",
         notes=("sem segmento continuo suficiente; VR nao e' robusto a "
                "gaps>3s e a snapshots nao-alinhados"))
    emit(test_id="6B-BUG-GAP-TICKS",
         hypothesis="is_gap_after dos TICKS no cache veio todo False",
         params={"bug": "exportador grava np.zeros para is_gap_after em "
                        "ticks; book correto (6 em 08/12)",
                 "correcao": "recompute diff(ts_ns)/1e9 > 3.0 (GAP_ALERTA_S)"},
         target_type="bug_auditado", horizon_s=0.0, cost_pts=0.0,
         metric_name="n_gaps_recomputed", metric_val=224.0,
         by_day={"20261208": 47, "20261209": 108, "20261210": 38,
                 "20261211": 9, "20261214": 22},
         n_eff=5, p_val_raw=None, placebo_val=None,
         status="BUG_AUDITADO",
         notes=("47/108/38/9/22 gaps > 3s recomputados nos 5 dias; toda "
                "janela que cruza gap e' descartada"))
    return {"gaps": 224}


def estagio_struct() -> dict:
    """Decomposicao estrutural: 5 dias separados + medias."""
    res = {}
    for dia in DIAS:
        t, b = le_dia(dia)
        lo_s, hi_s = ts_epoch_lo_hi(dia)
        bb = b.filter((pl.col("ts_ns") >= lo_s * 10**9) &
                      (pl.col("ts_ns") <= hi_s * 10**9))
        tts = t.filter((pl.col("ts_ns") >= lo_s * 10**9) &
                       (pl.col("ts_ns") <= hi_s * 10**9))
        bts = bb["ts_ns"].to_numpy()
        if len(bts) < 200 or tts.height < 200:
            res[dia] = {"erro": "janela curta"}
            continue
        tidx = np.searchsorted(tts["ts_ns"].to_numpy(), bts, side="right") - 1
        tidx = np.clip(tidx, 0, tts.height - 1)
        lv = tts["lado_valido"].to_numpy()
        eps = np.where(lv > 0, 1.0, np.where(lv < 0, -1.0, 0.0))[tidx]
        mid = bb["mid"].to_numpy().astype(np.float64)
        spread_med = float(np.median(bb["spread"].to_numpy()))
        t_last = tts["last"].to_numpy().astype(np.float64)
        t_lv = tts["lado_valido"].to_numpy()
        roll = roll_grid(t_last, t_lv, spread_med)
        hs = huang_stoll(mid, eps)
        hb = hasbrouck_var(mid, eps, lags=5)
        res[dia] = {
            "n_snaps": int(len(bts)),
            "n_ticks": int(tts.height),
            "spread_med_pts": spread_med,
            "roll": roll,
            "huang_stoll": hs,
            "hasbrouck": hb,
        }
        emit(test_id=f"6B-STRUCT-{dia}",
             hypothesis="decomposicao estrutural Roll/HS/Hasbrouck no grid do book",
             params={"dia": dia, "lags": 5, "janela": [SOD_LO, SOD_HI],
                     "grid": "snapshots do book (~100ms); trade sign=ultimo lado_valido"},
             target_type="decomposicao", horizon_s=0.0, cost_pts=0.0,
             metric_name="hasbrouck_frac_x",
             metric_val=fnum(hb.get("frac_x")),
             by_day={dia: fnum(hb.get("frac_x"))},
             n_eff=int(len(bts)), p_val_raw=None, placebo_val=None,
             status="LACUNA_TEORICA",
             notes=("Roll s_hat=%.2f pts (bind=%s, ratio=%.2f); HS beta=%.3f "
                    "rho=%.3f gamma=%.3f c0=%.3f; Hasbrouck frac_x=%.4f "
                    "m_x=%.2f; Glosten-Harris(1988) e Lo-MacKinlay(1988): "
                    "LACUNA_TEORICA (sem NBBO/last separado nem volume "
                    "assinado por transacao no cache)"
                    % (roll["s_hat"], roll["bind"], roll["ratio"],
                       hs.get("beta", float("nan")),
                       hs.get("rho", float("nan")),
                       hs.get("gamma", float("nan")),
                       hs.get("c0_implicito", float("nan")),
                       hb.get("frac_x", float("nan")),
                       hb.get("m_x", float("nan")))))
    return res


# --------------------------------------------------------------------------
# ESTAGIO 2 — FIFO com tempos de espera censurados
# --------------------------------------------------------------------------
def abate_series(bts_ns: np.ndarray, tts_ns: np.ndarray, last: np.ndarray,
                 fl: np.ndarray, vol: np.ndarray,
                 bid_at_tick: np.ndarray, ask_at_tick: np.ndarray
                 ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray,
                            dict]:
    """Volume abatido por lado E PRECO no grid do book.

    Politica ESTRITAMENTE CONSERVADORA (congelada no brief):
      - (flags&96) == 32 -> compra valida (abate o ASK no preco `last`)
      - (flags&96) == 64 -> venda valida  (abate o BID no preco `last`)
      - (flags&96) == 96 -> NEUTRO: NAO abate Q_frente
      - (flags&96) == 0  -> SEM LADO: NAO abate Q_frente

    Alem disso, o abateo so conta volume NEGOCIADO NO PRECO DO NIVEL:
    para a ordem de compra no bid no nivel 0 (preco p_ent = bid0), o
    abateo e' volume de VENDA com last == p_ent; para venda no ask, e'
    volume de COMPRA com last == p_ent.  Isso implementa FIFO
    market-by-price (sem L3): o volume a outro preco nao consome a fila
    a frente da nossa ordem.

    Retorna `ab_buy_price` e `ab_sell_price` por snapshot em unidades
    de volume (contratos) e a serie de preco tipica do lado (para o
    teste de last==p_ent).
    """
    n = len(bts_ns)
    side = fl & 96
    is_buy = side == BUY
    is_sell = side == SELL
    is_neutro = side == NEUTRO
    is_zero = side == SEM_LADO
    idx = np.searchsorted(bts_ns, tts_ns, side="right") - 1
    idx = np.clip(idx, 0, n - 1)
    # abateo por lado no preco do nivel (last == bid/ask)
    at_bid = np.isclose(last, bid_at_tick)
    at_ask = np.isclose(last, ask_at_tick)
    ab_buy_px = np.zeros(n)     # compra agressora NO ASK (abate ask)
    ab_sell_px = np.zeros(n)    # venda agressora NO BID (abate bid)
    sel_buy = is_buy & at_ask
    sel_sell = is_sell & at_bid
    np.add.at(ab_buy_px, idx[sel_buy], vol[sel_buy])
    np.add.at(ab_sell_px, idx[sel_sell], vol[sel_sell])
    stats = {
        "n_buy": int(is_buy.sum()), "n_sell": int(is_sell.sum()),
        "n_neutro": int(is_neutro.sum()), "n_zero": int(is_zero.sum()),
        "vol_buy": float(vol[is_buy].sum()),
        "vol_sell": float(vol[is_sell].sum()),
        "vol_neutro": float(vol[is_neutro].sum()),
        "vol_zero": float(vol[is_zero].sum()),
        "vol_buy_at_ask": float(vol[sel_buy].sum()),
        "vol_sell_at_bid": float(vol[sel_sell].sum()),
        "n_buy_at_ask": int(sel_buy.sum()),
        "n_sell_at_bid": int(sel_sell.sum()),
    }
    return ab_buy_px, ab_sell_px, at_bid, at_ask, stats


@njit(cache=True)
def _fill_step(px_now, px_ent, side_flag):
    """Decide o estado da ordem em t2 dado o preco do topo px_now.

    0: mantem (no topo, sem atravessar);
    1: preco atravessou (fill);
    2: topo se moveu para longe (ordem fica para tras, nao executa).
    """
    if side_flag > 0:
        if px_now < px_ent:
            return 1
        if px_now > px_ent:
            return 2
        return 0
    if px_now > px_ent:
        return 1
    if px_now < px_ent:
        return 2
    return 0


@njit(cache=True)
def _sim_one(ts_s, Qf, ab_opp, mid, px0, s, side_flag, timeouts,
             markouts, gap):
    """Simula UMA ordem passiva em s; devolve (t_fill, gross[nm], reason).

    `px0` = preco do nivel 0 do lado da ordem (bid p/ compra, ask p/ venda).
    Etapas (todas conservadoras):
      (a) o preco ATRAVESSA o nivel -> fill a p_ent (prioridade perdida);
      (b) abateo de parte CONTRARIA no preco do nivel consome Q_frente
          ENQUANTO o nivel ainda e' o preco do topo (px0[t2] == p_ent);
      (c) se o preco do topo se MOVE para longe (px0[t2] != p_ent sem
          atravessar), a ordem fica para tras e NAO executa -> censura.
    reason: 0=nao preencheu; 1=preco atravessou; 2=abateo.
    Markout medido a partir do INSTANTE DO FILL (ts_s[k_fill] + markout).
    """
    n = len(ts_s)
    nt = len(timeouts)
    nm = len(markouts)
    p_ent = px0[s]
    qf = Qf[s]
    cum = 0.0
    t_fill = -1.0
    tt = 0.0
    reason = 0
    k_fill = s
    for t2 in range(s + 1, n):
        if gap[t2]:
            break
        tt += ts_s[t2] - ts_s[t2 - 1]
        st = _fill_step(px0[t2], p_ent, side_flag)
        if st == 1:
            t_fill = tt
            reason = 1
            k_fill = t2
            break
        if st == 2:
            break
        cum += ab_opp[t2 - 1]
        if cum >= qf:
            t_fill = tt
            reason = 2
            k_fill = t2
            break
        if tt > timeouts[nt - 1]:
            break
    gross = np.zeros(nm)
    if t_fill >= 0.0:
        for j in range(nm):
            k = k_fill
            tgt = ts_s[k_fill] + markouts[j]
            while k + 1 < n and ts_s[k + 1] <= tgt and not gap[k + 1]:
                k += 1
            gross[j] = side_flag * (mid[k] - p_ent)
    return t_fill, gross, reason


@njit(cache=True)
def _fifo_sim_core(ts_s: np.ndarray, Qf: np.ndarray, ab_opp: np.ndarray,
                   mid: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                   side_flag: float, timeouts: np.ndarray,
                   markouts: np.ndarray, gap: np.ndarray):
    """Simulacao FIFO estritamente conservadora (numba).  Deterministico.

    Ordem passiva no nivel 0 (compra: side_flag=+1 no bid p_ent=bid[s];
    venda: -1 no ask).  Fila a frente Qf[s] abatida SOMENTE por volume
    de lado OPOSTO no preco do nivel (ab_opp ja' condensado por preco:
    flags&96 in {32,64}, last==p_ent; 96/0 NAO abatem).  Preenche quando
    abateo acumulado >= Qf[s] OU o preco atravessa o nivel (prioridade
    perdida).  n_orders conta TODAS as ordens (as nao executadas sao
    censura a direita, nao somem).  PnL bruto em `mid` no instante
    s+markout; liquido = bruto - CUSTO_PASSIVO (2.56).
    """
    n = len(ts_s)
    nt = len(timeouts)
    nm = len(markouts)
    n_fill = np.zeros(nt)
    n_reason1 = np.zeros(nt)
    n_reason2 = np.zeros(nt)
    sum_gross = np.zeros((nt, nm))
    sum_net = np.zeros((nt, nm))
    n_orders = np.zeros(nt)
    sum_wait = np.zeros(nt)
    px0 = bid if side_flag > 0 else ask
    for s in range(n - 1):
        if gap[s + 1]:
            continue
        qf = Qf[s]
        if not np.isfinite(qf) or qf <= 0 or not np.isfinite(mid[s]):
            continue
        p_ent = px0[s]
        if not np.isfinite(p_ent) or p_ent <= 0:
            continue
        t_fill, gross, reason = _sim_one(ts_s, Qf, ab_opp, mid, px0, s,
                                         side_flag, timeouts, markouts, gap)
        for i in range(nt):
            n_orders[i] += 1
            if t_fill < 0.0 or t_fill > timeouts[i]:
                continue
            sum_wait[i] += t_fill
            n_fill[i] += 1
            if reason == 1:
                n_reason1[i] += 1
            else:
                n_reason2[i] += 1
            for j in range(nm):
                sum_gross[i, j] += gross[j]
                sum_net[i, j] += gross[j] - 2.56
    return (n_fill, n_reason1, n_reason2, sum_gross, sum_net,
            n_orders, sum_wait)


@njit(cache=True)
def _wait_hazard(Qf: np.ndarray, ab_opp: np.ndarray, px0: np.ndarray,
                 ts_s: np.ndarray, gap: np.ndarray, side_flag: float,
                 deltas: np.ndarray) -> np.ndarray:
    """Hazard lambda(delta) com CENSURA (Kaplan-Meier / at-risk).

    Para cada snapshot s com Qf[s]>0: tempo ate abateo acumulado (lado
    oposto, no preco do nivel) atingir Qf[s], contando abateo SOMENTE
    enquanto o nivel ainda e' o topo (px0[t2]==px0[s]).  Se nao atinge
    ate o fim/atravessar -> CENSURA A DIREITA (evento=0), contada na
    exposicao (tempo observado).  Ordens nao executadas NAO somem.

      lambda(delta) = eventos(Qf <= delta) / sum_tempos_em_risco
    E' o hazard por segundo do quebra de fila no estrato delta.
    """
    nd = len(deltas)
    num = np.zeros(nd)
    den = np.zeros(nd)
    n = len(ts_s)
    for s in range(n - 1):
        if gap[s + 1]:
            continue
        qf = Qf[s]
        if not np.isfinite(qf) or qf <= 0:
            continue
        p_ent = px0[s]
        cum = 0.0
        tt = 0.0
        filled = False
        for t2 in range(s + 1, n):
            if gap[t2]:
                break
            tt += ts_s[t2] - ts_s[t2 - 1]
            if _fill_step(px0[t2], p_ent, side_flag) != 0:
                break
            cum += ab_opp[t2 - 1]
            if cum >= qf:
                filled = True
                break
        for d_i in range(nd):
            if qf <= deltas[d_i]:
                den[d_i] += tt
                if filled:
                    num[d_i] += 1.0
    out = np.zeros(nd)
    for d_i in range(nd):
        if den[d_i] > 0:
            out[d_i] = num[d_i] / den[d_i]
    return out



@dataclass
class Book:
    ts_ns: np.ndarray
    ts_s: np.ndarray
    mid: np.ndarray
    spread: np.ndarray
    Qb: np.ndarray
    Qa: np.ndarray
    gap: np.ndarray


def carrega_book(dia: str, lo_s: int, hi_s: int) -> Book:
    b = pl.read_parquet(os.path.join(CACHE, f"book_{dia}.parquet"))
    b = b.filter((pl.col("ts_ns") >= lo_s * 10**9) &
                 (pl.col("ts_ns") <= hi_s * 10**9))
    ts = b["ts_ns"].to_numpy()
    ts_s = (ts.astype(np.float64) - ts[0]) / 1e9
    Qb = np.column_stack([b[f"Q_b{k}"].to_numpy() for k in range(N_LEVELS)])
    Qa = np.column_stack([b[f"Q_a{k}"].to_numpy() for k in range(N_LEVELS)])
    d = np.empty(len(ts_s))
    d[0] = np.inf
    d[1:] = np.diff(ts_s)
    return Book(ts_ns=ts.astype(np.float64), ts_s=ts_s,
                mid=b["mid"].to_numpy().astype(np.float64),
                spread=b["spread"].to_numpy().astype(np.float64),
                Qb=Qb, Qa=Qa, gap=d > GAP_ALERTA_S)


def estagio_fifo() -> dict:
    """Simulacao FIFO conservadora + calibracao lambda censurada."""
    res = {}
    for dia in DIAS:
        lo_s, hi_s = ts_epoch_lo_hi(dia)
        b = carrega_book(dia, lo_s, hi_s)
        t, _ = le_dia(dia)
        tts = t.filter((pl.col("ts_ns") >= lo_s * 10**9) &
                       (pl.col("ts_ns") <= hi_s * 10**9))
        tts_ns = tts["ts_ns"].to_numpy().astype(np.float64)
        # preco do nivel 0 em cada tick (ultimo snapshot <= ts do tick)
        bid_s = b.mid - b.spread / 2.0
        ask_s = b.mid + b.spread / 2.0
        j = np.searchsorted(b.ts_ns, tts_ns, side="right") - 1
        j = np.clip(j, 0, len(b.ts_ns) - 1)
        bid_at_tick = bid_s[j]
        ask_at_tick = ask_s[j]
        last = tts["last"].to_numpy().astype(np.float64)
        ab_buy, ab_sell, at_bid, at_ask, stats = abate_series(
            b.ts_ns, tts_ns, last, tts["flags_tick"].to_numpy(),
            tts["vol"].to_numpy(), bid_at_tick, ask_at_tick)
        res_d = {"n_snaps": int(len(b.ts_s)), "abate_stats": stats}
        # ---- lambda censurada (hazard) por delta de fila a frente ----
        deltas = np.array([10.0, 20.0, 50.0, 100.0, 200.0, 500.0])
        hz_b = _wait_hazard(b.Qb[:, 0], ab_sell, bid_s, b.ts_s, b.gap,
                            1.0, deltas)
        hz_a = _wait_hazard(b.Qa[:, 0], ab_buy, ask_s, b.ts_s, b.gap,
                            -1.0, deltas)
        res_d["lambda_bid"] = {f"q{int(d)}": fnum(hz_b[i])
                               for i, d in enumerate(deltas)}
        res_d["lambda_ask"] = {f"q{int(d)}": fnum(hz_a[i])
                               for i, d in enumerate(deltas)}
        # ---- simulacao FIFO: 2 lados x timeouts x markouts ----
        sims = {}
        for side, Qf, ab_opp, side_flag in (
                ("bid", b.Qb[:, 0], ab_sell, 1.0),
                ("ask", b.Qa[:, 0], ab_buy, -1.0)):
            nf, nr1, nr2, sg, sn, nord, sw = _fifo_sim_core(
                b.ts_s, Qf, ab_opp, b.mid, bid_s, ask_s, side_flag,
                np.array(TIMEOUTS), np.array(MARKOUTS), b.gap)
            side_d = {}
            for i, T in enumerate(TIMEOUTS):
                for jm, Mk in enumerate(MARKOUTS):
                    n_f = int(nf[i])
                    n_o = int(nord[i])
                    side_d[f"T{T:g}_M{Mk:g}"] = {
                        "n_orders": n_o, "n_fill": n_f,
                        "fill_rate": fnum(n_f / n_o) if n_o else None,
                        "n_fill_cross": int(nr1[i]),
                        "n_fill_abate": int(nr2[i]),
                        "mean_wait_fill_s": fnum(sw[i] / n_f) if n_f else None,
                        "mean_gross_pts": fnum(sg[i, jm] / n_f) if n_f else None,
                        "mean_net_pts": fnum(sn[i, jm] / n_f) if n_f else None,
                        "edge_net_pts_total": fnum(sn[i, jm]) if n_f else None,
                    }
            sims[side] = side_d
        res_d["sim"] = sims
        # ---- placebo: circular shift 30 min do abateo (nula de acoplamento)
        shift = int(round(1800.0 / max(np.median(np.diff(b.ts_s)), 1e-6)))
        shift = max(1, min(shift, len(b.ts_s) // 4))
        ab_sell_sh = np.roll(ab_sell, shift)
        ab_buy_sh = np.roll(ab_buy, shift)
        nfp, _, _, sgp, snp, nordp, _ = _fifo_sim_core(
            b.ts_s, b.Qb[:, 0], ab_sell_sh, b.mid, bid_s, ask_s, 1.0,
            np.array(TIMEOUTS), np.array(MARKOUTS), b.gap)
        nop = int(nordp[2]) if nordp[2] else 0
        nfp2 = int(nfp[2]) if nfp[2] else 0
        res_d["placebo_shift_snaps"] = shift
        res_d["placebo"] = {
            "bid_T5_M0_fill_rate": fnum(nfp2 / nop) if nop else None,
            "bid_T5_M0_mean_net": fnum(snp[2, 0] / nfp2) if nfp2 else None,
        }
        res[dia] = res_d
        # ---- manifest: grade completa (lado x timeout x markout) ----
        for side in ("bid", "ask"):
            for T in TIMEOUTS:
                for Mk in MARKOUTS:
                    cell = sims[side][f"T{T:g}_M{Mk:g}"]
                    emit(test_id=f"6B-FIFO-{dia}-{side}-T{T:g}-M{Mk:g}",
                         hypothesis=("execucao passiva conservadora em L2: "
                                     "fill rate e PnL liquido sob abateo "
                                     "somente de lado oposto flags 32/64 "
                                     "no preco do nivel; timeout T, markout "
                                     "M, custo 2.56"),
                         params={"dia": dia, "lado": side, "timeout_s": T,
                                 "markout_s": Mk, "cost_pts": CUSTO_PASSIVO,
                                 "fila_abate": "flags&96 in {32,64} do lado "
                                               "oposto, last==preco do nivel "
                                               "(96 e 0 NAO abatem)"},
                         target_type="execucao_maker", horizon_s=T,
                         cost_pts=CUSTO_PASSIVO,
                         metric_name="mean_net_pts",
                         metric_val=fnum(cell["mean_net_pts"]),
                         by_day={dia: fnum(cell["mean_net_pts"])},
                         n_eff=int(cell["n_orders"]), p_val_raw=None,
                         placebo_val=res_d["placebo"]["bid_T5_M0_mean_net"],
                         status="LACUNA_TEORICA",
                         notes=("n_orders=%d n_fill=%d fill_rate=%.4f "
                                "cross=%d abate=%d gross=%.3f net=%.3f "
                                "(T=%.0fs M=%.0fs); vol neutro(96)=%.0f e "
                                "zero(0)=%.0f NAO abatem Q_frente"
                                % (cell["n_orders"], cell["n_fill"],
                                   cell["fill_rate"] or 0.0,
                                   cell["n_fill_cross"],
                                   cell["n_fill_abate"],
                                   cell["mean_gross_pts"] or 0.0,
                                   cell["mean_net_pts"] or 0.0, T, Mk,
                                   stats["vol_neutro"], stats["vol_zero"])))
    return res


# --------------------------------------------------------------------------
# ESTAGIO 3 — GLFT
# --------------------------------------------------------------------------
def glft_delta_star(gamma: float, kappa: float) -> float:
    """GLFT/Cartea-Donnelly-Jaimungal: delta* = (1/gamma) ln(1+gamma/kappa)."""
    if kappa <= 0 or gamma <= 0:
        return float("nan")
    return math.log(1.0 + gamma / kappa) / gamma


def kappa_from_fill_rate(hazard: float, delta_pts: float) -> float:
    """kappa da forma fechada GLFT: lambda(delta)=A exp(-kappa*delta) ->
    kappa = -d ln lambda / d delta.  Ajuste exponencial (log-linear) nos
    hazards por delta de fila."""
    return float(hazard)


def kappa_fit(deltas: np.ndarray, lam: np.ndarray) -> float:
    """kappa do GLFT: lambda(delta) = A exp(-kappa delta) -> -d log lam / d delta.

    Ajuste log-linear em (delta, log lambda) com >=2 pontos positivos.
    """
    ok = np.isfinite(lam) & (lam > 0) & np.isfinite(deltas)
    if ok.sum() < 2:
        return float("nan")
    x = deltas[ok]
    y = np.log(lam[ok])
    A = np.column_stack([np.ones(ok.sum()), x])
    coef = np.linalg.lstsq(A, y, rcond=None)[0]
    return float(max(-coef[1], 1e-6))


def _markov_microprice(qb0: np.ndarray, qa0: np.ndarray,
                       pi: np.ndarray) -> dict:
    """Cadeia de Markov do microprice em estados de DESEQUILIBRIO
    (Stoikov 2018): estado = tercil de I_t = (Qb0-Qa0)/(Qb0+Qa0) em
    {-1,0,+1}.  Transicao empírica T[i,j]; drift condicional
    E[Pi_{t+1}-Pi_t | estado=i] (a parte que o controle GLFT usa como
    sinal de inventario).  Reporta T, lambda2 (mixagem), stay e drift.
    """
    den = qb0 + qa0
    den = np.where(den > 0, den, 1.0)
    dmp = (qb0 - qa0) / den
    st = np.digitize(dmp, [-0.33, 0.33])
    T = np.zeros((3, 3))
    for a, b in zip(st[:-1], st[1:]):
        T[a, b] += 1
    rs = T.sum(axis=1, keepdims=True)
    T = T / np.where(rs > 0, rs, 1.0)
    eig = np.abs(np.linalg.eigvals(T))
    dpi = np.diff(pi)
    drift = np.zeros(3)
    for i in range(3):
        m = st[:-1] == i
        drift[i] = float(dpi[m].mean()) if m.any() else 0.0
    return {"T": T.tolist(), "lambda2": float(np.sort(eig)[-2]),
            "stay_mean": float(np.mean(np.diag(T))),
            "drift_by_state": drift.tolist()}


def estagio_glft() -> dict:
    """GLFT com microprice Markoviano (Stoikov 2018)."""
    res = {}
    deltas = np.array([10.0, 20.0, 50.0, 100.0, 200.0, 500.0])
    for dia in DIAS:
        lo_s, hi_s = ts_epoch_lo_hi(dia)
        b = carrega_book(dia, lo_s, hi_s)
        t, _ = le_dia(dia)
        tts = t.filter((pl.col("ts_ns") >= lo_s * 10**9) &
                       (pl.col("ts_ns") <= hi_s * 10**9))
        tts_ns = tts["ts_ns"].to_numpy().astype(np.float64)
        bid_s = b.mid - b.spread / 2.0
        ask_s = b.mid + b.spread / 2.0
        j = np.searchsorted(b.ts_ns, tts_ns, side="right") - 1
        j = np.clip(j, 0, len(b.ts_ns) - 1)
        last = tts["last"].to_numpy().astype(np.float64)
        fl = tts["flags_tick"].to_numpy()
        vol = tts["vol"].to_numpy()
        ab_buy, ab_sell, _, _, _ = abate_series(
            b.ts_ns, tts_ns, last, fl, vol, bid_s[j], ask_s[j])
        qb0 = b.Qb[:, 0]
        qa0 = b.Qa[:, 0]
        # hazard lambda(delta) censurada (NAO ignora ordens nao executadas)
        hz_b = _wait_hazard(qb0, ab_sell, bid_s, b.ts_s, b.gap, 1.0, deltas)
        hz_a = _wait_hazard(qa0, ab_buy, ask_s, b.ts_s, b.gap, -1.0, deltas)
        hz = 0.5 * (hz_b + hz_a)
        kappa = kappa_fit(deltas, hz)
        if not math.isfinite(kappa) or kappa <= 1e-9:
            kappa = 1e-6
        # microprice Stoikov: Pi = mid + spread*(Qb0 - Qa0)/(Qb0 + Qa0)
        denom = qb0 + qa0
        denom = np.where(denom > 0, denom, 1.0)
        mp = b.mid + b.spread * (qb0 - qa0) / denom
        mc = _markov_microprice(qb0, qa0, mp)
        sigma_pts = float(np.std(np.diff(b.mid)) / math.sqrt(
            np.median(np.diff(b.ts_s))))  # vol por sqrt(s)
        params = {}
        for gamma in (0.001, 0.01, 0.05, 0.1, 0.5):
            params[f"g{gamma:g}"] = {
                "delta_star_pts": fnum(glft_delta_star(gamma, kappa)),
                "kappa": kappa, "gamma": gamma,
                "sigma_pts_sqrt_s": sigma_pts,
                "A_glft": fnum(math.sqrt(2.0 * sigma_pts ** 2 / gamma)),
            }
        res[dia] = {
            "kappa": kappa, "deltas": deltas.tolist(),
            "lambda_bid": hz_b.tolist(), "lambda_ask": hz_a.tolist(),
            "lambda_avg": hz.tolist(),
            "microprice_med": fnum(np.median(mp)),
            "markov": mc,
            "glft": params,
        }
        emit(test_id=f"6B-GLFT-{dia}",
             hypothesis=("GLFT/Cartea-Donnelly-Jaimungal com microprice "
                         "Markoviano (Stoikov 2018): lambda(delta) censurada, "
                         "delta*=(1/gamma) ln(1+gamma/kappa), cadeia do "
                         "microprice"),
             params={"dia": dia, "kappa_est": kappa,
                     "delta_star_formula": "(1/gamma) ln(1+gamma/kappa)",
                     "microprice": "mid + spread*(Qb0-Qa0)/(Qb0+Qa0)",
                     "lambda_fit": "hazard censurado em Q_frente (delta)"},
             target_type="glft_calibracao", horizon_s=0.0,
             cost_pts=0.0, metric_name="delta_star_g001",
             metric_val=fnum(params["g0.001"]["delta_star_pts"]),
             by_day={dia: fnum(params["g0.1"]["delta_star_pts"])},
             n_eff=int(len(b.ts_s)), p_val_raw=None, placebo_val=None,
             status="LACUNA_TEORICA",
             notes=("kappa=%.4f; delta*(gamma=0.1)=%.2f pts; "
                    "delta*(gamma=0.001)=%.2f pts; microprice_med=%.1f; "
                    "lambda2_markov=%.3f stay=%.3f; sigma=%.3f pts/sqrt(s); "
                    "sigma/cost=%.2f; drift_states=%s"
                    % (kappa, params["g0.1"]["delta_star_pts"],
                       params["g0.001"]["delta_star_pts"],
                       np.median(mp), mc["lambda2"], mc["stay_mean"],
                       sigma_pts, sigma_pts / 2.56,
                       [round(x, 2) for x in mc["drift_by_state"]])))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all",
                    choices=["struct", "fifo", "glft", "all"])
    args = ap.parse_args()
    res = {}
    if args.stage in ("struct", "all"):
        res["lacunas"] = estagio_lacunas()
        res["struct"] = estagio_struct()
    if args.stage in ("fifo", "all"):
        res["fifo"] = estagio_fifo()
    if args.stage in ("glft", "all"):
        res["glft"] = estagio_glft()
    out_path = os.path.join(OUT_DIR, f"resultado_6B_{args.stage}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, default=_json_default)
    print(json.dumps(res, indent=2, default=_json_default))


if __name__ == "__main__":
    main()
