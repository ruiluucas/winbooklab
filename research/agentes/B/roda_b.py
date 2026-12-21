from __future__ import annotations

"""Agente B — fluxo e propagador (B1-B3). RODA OS 15 TRIALS E GRAVA NO LEDGER.

Trial plan (15 = orcamento maximo; B-001..B-015):

 B1 — fluxo assinado (agressoras), sinal de direcao por snapshot.
      Sinal unitario: rank causal de f_k vs janela passada de 300 snapshots
      em (-0.5, 0.5), lag 1 snapshot (estritamente causal para operar no
      mid de bts[k]: usa ticks <= bts[k-1]).
      * B-001..B-004: h=5,15,30,60  custo 2.5
      * B-005..B-006: h=5,15        custo 7.5   (os dois horizontes que passam P1)
      * B-007:        h=30          custo 7.5
      * B-008:        h=60          custo 7.5
 B2 — Hawkes bivariado (counts/1s, kernel exp, inibicao permitida):
      sinal = desequilibrio da intensidade condicional (lam_c - lam_s)/(lam_c+lam_s).
      * B-009: h=5  custo 2.5
      * B-010: h=15 custo 2.5
      * B-011: h=5  custo 7.5
      * B-012: h=15 custo 7.5
 B3 — filtro de regime desvio = beta - beta_c (B1) sobre o fluxo:
      desvio estimado em blocos de 300 s (gamma/beta por bloco, causal);
      opera no bloco SEGUINTE se desvio_prev >= quantil 0.80 do TREINO
      (recorte por dia: quantil de treino do dia mais proximo em LODO
      = media dos quantis dos outros 4 dias).
      * B-013: h=5  custo 2.5
      * B-014: h=15 custo 2.5
      * B-015: h=5  custo 7.5

Uso (da raiz):
  env -u PYTHONPATH .venv/bin/python research/agentes/B/roda_b.py
"""

import json
import os
import sys

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(_RAIZ, "research"))
sys.path.insert(0, os.path.join(_RAIZ, "research", "agentes", "B"))

import cache_loader as C  # noqa: E402
import common as B  # noqa: E402
from harness import avaliar as H  # noqa: E402
from harness import baselines as HB  # noqa: E402
import b2_hawkes as HK  # noqa: E402

W_RANK = 300          # snapshots (~30 s) para o rank causal do fluxo
SUB = 10              # subamostra de snapshots (1 s)
W_BLOCO = 300         # s por bloco para o desvio (B3)
Q_REGIME = 0.80       # quantil extremo do treino (LODO)


# ---------------------------------------------------------------------------
# B1: fluxo causal
# ---------------------------------------------------------------------------
def fluxo_dia(d):
    """Fluxo assinado (contratos) por snapshot: ticks em (bts[k-1], bts[k]].

    Retorna f (n,) causal (so ticks <= bts[k]).
    """
    lado = d.lado().astype(float)
    sgn = lado * d.vol
    cs = np.concatenate([[0.0], np.cumsum(sgn)])
    hi = np.searchsorted(d.ts, d.bts, side="right")
    lo = np.concatenate([[0], hi[:-1]])
    return cs[hi] - cs[lo]


def rank_causal(f, w=W_RANK):
    """Rank causal de f[k] vs (f[k-w..k-1]) em (-0.5, +0.5). 0 no comeco."""
    n = len(f)
    out = np.zeros(n)
    for k in range(n):
        lo = max(0, k - w)
        win = f[lo:k]
        if len(win) < 20:
            continue
        out[k] = (np.sum(win < f[k]) + 0.5 * np.sum(win == f[k])) / len(win) - 0.5
    return out


def sinal_b1(d):
    f = fluxo_dia(d)
    r = rank_causal(f)
    return np.concatenate([[0.0], r[:-1]])   # lag 1 snapshot = estritamente causal


def alvo_h(d, h):
    j = np.searchsorted(d.bts, d.bts + h)
    ok = j < d.n
    fut = np.full(d.n, np.nan)
    fut[ok] = d.mid[j[ok]] - d.mid[ok]
    return fut


# ---------------------------------------------------------------------------
# B2: Hawkes bivariado
# ---------------------------------------------------------------------------
def sinal_b2(d):
    """Desequilibrio da intensidade condicional Hawkes (bins de 1 s).

    Retorna (deseq, tb, mid_no_bin) para a grade de 1 s.
    """
    r = HK.ajusta_dia(d)
    de = HK.deseq(r["lc"], r["ls"])
    tb = r["t0"] + (np.arange(r["nb"]) + 1.0) * r["h_bin"]
    idx = np.clip(np.searchsorted(d.bts, tb, side="right"), 1, d.n) - 1
    return de, tb, d.mid[idx]


# ---------------------------------------------------------------------------
# B3: desvio (beta - beta_c) em blocos de 300 s, causal, filtro LODO
# ---------------------------------------------------------------------------
def desvio_blocos(d, W=W_BLOCO):
    """desvio por bloco de W s: gamma e beta ajustados em log-log (lags 1..60 s)."""
    lado = d.lado().astype(float)
    sgn = lado * d.vol
    t0 = float(d.ts[0])
    sec = np.floor(d.ts - t0).astype(int)
    nb = int(sec.max()) + 1
    X = np.bincount(sec, weights=sgn, minlength=nb)
    tb = np.clip(np.searchsorted(d.bts, t0 + np.arange(nb) + 1.0, side="right"), 1, d.n) - 1
    M = d.mid[tb]
    nblk = nb // W
    des = np.full(nblk, np.nan)
    ls = np.arange(1, 61)
    for b in range(nblk):
        sl = slice(b * W, (b + 1) * W)
        x = X[sl] - X[sl].mean()
        vx = float((x * x).sum())
        vx2 = float(np.var(X[sl]))
        if vx <= 0 or vx2 <= 0:
            continue
        Cl = np.array([float((x[l:] * x[:-l]).sum() / vx) for l in ls])
        ok = Cl > 0.005
        g = -np.polyfit(np.log(ls[ok]), np.log(Cl[ok]), 1)[0] if ok.sum() > 5 else np.nan
        G = np.array([float(np.mean((M[sl][l:] - M[sl][:-l]) * x[:-l]) / vx2)
                      for l in ls])
        okb = G > 0
        be = -np.polyfit(np.log(ls[okb]), np.log(G[okb]), 1)[0] if okb.sum() > 5 else np.nan
        if np.isfinite(g) and np.isfinite(be):
            des[b] = be - (1.0 - g) / 2.0
    return des, nblk, tb


def sinal_b3(d, q_treino):
    """Fluxo (rank causal) restrito aos blocos com desvio_prev >= q_treino.

    `q_treino` = quantil 0.80 do treino (LODO); desvio do bloco anterior.
    O bloco b (b>0) usa o desvio do bloco b-1 (causal).
    Retorna sinal por snapshot (0 fora), mask, desvio.
    """
    des, nblk, tb = desvio_blocos(d)
    s = sinal_b1(d)
    pass_ok = np.zeros(nblk, dtype=bool)
    for b in range(1, nblk):
        if np.isfinite(des[b - 1]) and des[b - 1] >= q_treino:
            pass_ok[b] = True
    # bloqueia por indice de tempo de bts (0.1s) -> segundo
    t0b = float(d.ts[0])
    sec_b = np.floor(d.bts - t0b).astype(int)
    blk = sec_b // W_BLOCO
    m = np.zeros(len(s), dtype=bool)
    ok = (blk >= 0) & (blk < nblk)
    m[ok] = pass_ok[blk[ok]]
    return np.where(m, s, np.nan), m, des


# ---------------------------------------------------------------------------
# Monta arrays por horizonte (B1 e B3) na subamostra de 1 s
# ---------------------------------------------------------------------------
def arrays_h(dias, h, tipo):
    """Retorna (sinal, alvo, dias, t0) pooled para o horizonte h."""
    ss, aa, dd, tt = [], [], [], []
    for dia in dias:
        d = C.carrega(dia)
        if tipo == "B1":
            s = sinal_b1(d)
        elif tipo == "B3":
            s = sinal_b3(d, QB3[dia])[0]
        idx = np.arange(1, d.n, SUB)
        a = alvo_h(d, h)[idx]
        ss.append(s[idx])
        aa.append(a)
        dd.append(np.full(len(idx), dia))
        tt.append(d.bts[idx])
    return (np.concatenate(ss), np.concatenate(aa),
            np.concatenate(dd), np.concatenate(tt))


# QB3: quantil 0.80 do desvio do TREINO (LODO) de cada dia, alinhado ao
# n de blocos daquele dia. Resolvido em `prepara_b3`.
QB3 = {}


def prepara_b3(dias):
    """Preenche QB3[dia] com o q80 do desvio dos OUTROS 4 dias (media dos q80)."""
    des_por_dia = {}
    for dia in dias:
        d = C.carrega(dia)
        des, nblk, _ = desvio_blocos(d)
        des_por_dia[dia] = des[np.isfinite(des)]
    for dia in dias:
        outros = np.concatenate([des_por_dia[o] for o in dias if o != dia])
        QB3[dia] = float(np.quantile(outros, Q_REGIME)) if len(outros) else 0.0
    return des_por_dia


def main():
    dias = list(C.DIAS)
    des_por_dia = prepara_b3(dias)
    print("QB3 (q80 treino LODO por dia):", {k[-5:]: round(v, 3) for k, v in QB3.items()}, flush=True)

    # ----- estimativas gamma/beta/beta_c por dia (B1) -----
    est = {}
    for dia in dias:
        d = C.carrega(dia)
        f = fluxo_dia(d)
        lado = d.lado().astype(float)
        sgn = lado * d.vol
        t0 = float(d.ts[0])
        sec = np.floor(d.ts - t0).astype(int)
        nb = int(sec.max()) + 1
        X = np.bincount(sec, weights=sgn, minlength=nb)
        tb = np.clip(np.searchsorted(d.bts, t0 + np.arange(nb) + 1.0, side="right"), 1, d.n) - 1
        M = d.mid[tb]
        x = X - X.mean()
        vx = float((x * x).sum())
        vx2 = float(np.var(X))
        ls = np.arange(1, 61)
        Cl = np.array([float((x[l:] * x[:-l]).sum() / vx) for l in ls])
        ok = Cl > 0.005
        gam = -np.polyfit(np.log(ls[ok]), np.log(Cl[ok]), 1)[0] if ok.sum() > 5 else np.nan
        G = np.array([float(np.mean((M[l:] - M[:-l]) * x[:-l]) / vx2) for l in ls])
        okb = G > 0
        bet = -np.polyfit(np.log(ls[okb]), np.log(G[okb]), 1)[0] if okb.sum() > 5 else np.nan
        betc = (1.0 - gam) / 2.0
        est[dia] = {"gamma": float(gam), "beta": float(bet), "beta_c": float(betc),
                    "desvio": float(bet - betc), "n_ok_C": int(ok.sum()), "n_ok_G": int(okb.sum())}
        print(f"  {dia} gamma={gam:.3f} beta={bet:.3f} beta_c={betc:.3f} desvio={bet-betc:+.3f}",
              flush=True)
    with open(os.path.join(_RAIZ, "research", "agentes", "B", "b1_estimativas.json"), "w") as fh:
        json.dump(est, fh, indent=1)

    # =====================================================================
    # B1: fluxo — 4 horizontes x custo 2.5 (B-001..B-004) e 7.5 (B-005..B-008)
    # =====================================================================
    for h in (5, 15, 30, 60):
        s, a, dd, tt = arrays_h(dias, h, "B1")
        for c in (2.5,):
            r = H.avaliar(s, a, h, c, dias=dd, t0=tt, agente="B", hipotese="B1",
                          descricao=f"B1 fluxo rank causal (lag1) h={h} custo={c}",
                          gravar=True)
            bl = HB.baselines(s, a, dd, tt, seed=0, n_b0=200, n_b2=20)
            print(f"B1 h={h} c={c} IC={r['ic_spearman']:.4f} t={r['ic_t']:.2f} "
                  f"dias={r['dias_positivos']} bruto={r['bruto_mean']:.3f} "
                  f"liq25={r['liq_passivo_mean']:.3f} p1={r['p1']} p2={r['p2']} "
                  f"id={r['ledger_id']} bate_b1={bl['bate_b1']} b2p={bl['b2']['p_valor']:.3f}",
                  flush=True)
    for h in (5, 15, 30, 60):
        s, a, dd, tt = arrays_h(dias, h, "B1")
        r = H.avaliar(s, a, h, 7.5, dias=dd, t0=tt, agente="B", hipotese="B1",
                      descricao=f"B1 fluxo rank causal (lag1) h={h} custo=7.5",
                      gravar=True)
        print(f"B1 h={h} c=7.5 IC={r['ic_spearman']:.4f} t={r['ic_t']:.2f} "
              f"dias={r['dias_positivos']} liq75={r['liq_ativo_mean']:.3f} "
              f"p1={r['p1']} p2={r['p2']} id={r['ledger_id']}", flush=True)

    # =====================================================================
    # B2: Hawkes — 4 trials (h=5,15 x custo 2.5, 7.5) -> B-009..B-012
    # =====================================================================
    for h in (5, 15):
        for c in (2.5, 7.5):
            ss, aa, dd, tt = [], [], [], []
            for dia in dias:
                d = C.carrega(dia)
                de, tb, mid_b = sinal_b2(d)
                j = np.searchsorted(tb, tb + h)
                ok = j < len(tb)
                fut = np.full(len(tb), np.nan)
                fut[ok] = mid_b[j[ok]] - mid_b[ok]
                ss.append(de)
                aa.append(fut)
                dd.append(np.full(len(tb), dia))
                tt.append(tb)
            s = np.concatenate(ss)
            a = np.concatenate(aa)
            dd = np.concatenate(dd)
            tt = np.concatenate(tt)
            r = H.avaliar(s, a, h, c, dias=dd, t0=tt, agente="B", hipotese="B2",
                          descricao=f"B2 Hawkes bivariado deseq h={h} custo={c}",
                          gravar=True)
            print(f"B2 h={h} c={c} IC={r['ic_spearman']:.4f} t={r['ic_t']:.2f} "
                  f"dias={r['dias_positivos']} bruto={r['bruto_mean']:.4f} "
                  f"liq={r['liq_passivo_mean'] if c==2.5 else r['liq_ativo_mean']:.3f} "
                  f"p1={r['p1']} p2={r['p2']} id={r['ledger_id']}", flush=True)

    # =====================================================================
    # B3: filtro de regime desvio sobre o fluxo -> B-013..B-015
    # =====================================================================
    for h in (5, 15):
        s, a, dd, tt = arrays_h(dias, h, "B3")
        r = H.avaliar(s, a, h, 2.5, dias=dd, t0=tt, agente="B", hipotese="B3",
                      descricao=f"B3 fluxo filtrado desvio>=q80 treino h={h} custo=2.5",
                      gravar=True)
        print(f"B3 h={h} c=2.5 IC={r['ic_spearman']:.4f} t={r['ic_t']:.2f} "
              f"dias={r['dias_positivos']} n={r['n_eventos']} "
              f"bruto={r['bruto_mean']:.3f} liq25={r['liq_passivo_mean']:.3f} "
              f"p1={r['p1']} p2={r['p2']} id={r['ledger_id']}", flush=True)
    s, a, dd, tt = arrays_h(dias, 5, "B3")
    r = H.avaliar(s, a, 5, 7.5, dias=dd, t0=tt, agente="B", hipotese="B3",
                  descricao="B3 fluxo filtrado desvio>=q80 treino h=5 custo=7.5",
                  gravar=True)
    print(f"B3 h=5 c=7.5 IC={r['ic_spearman']:.4f} t={r['ic_t']:.2f} "
          f"dias={r['dias_positivos']} liq75={r['liq_ativo_mean']:.3f} "
          f"p1={r['p1']} p2={r['p2']} id={r['ledger_id']}", flush=True)


if __name__ == "__main__":
    main()
