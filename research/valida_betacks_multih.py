from __future__ import annotations

"""Beta_CKS e acf1 como preditores de volatilidade multi-horizonte (WIN, 5 dias).

Pergunta: o beta_CKS (sensibilidade do mid ao OFI CKS de 5 niveis) e a
autocorrelacao lag-1 da agressao da barra (acf1) prevem a VOLATILIDADE e a
AMPLITUDE futuras, acima de um baseline HAR-RV? Alvo h = 60/180/300 s.

Sem grid-search: grade pequena e declarada (dada pela tarefa).
  janelas de barra  : 60 s e 180 s (disjuntas, ancoradas no relogio)
  horizontes (alvo) : h = 60, 180, 300 s (em segundos, medidos do fim da barra)
  barras 60 s -> k = 1, 3, 5 barras a frente; barras 180 s -> k = 1, 1, 2

CAUSALIDADE: o alvo comeca em t_ref = fim da barra + 1 tick (o instante da
barra em si nao entra no alvo). A barra de previsao e' [t_ref - janela, t_ref]
e o alvo e' [t_ref, t_ref + h]. Nenhuma sobreposicao entre preditor e alvo.

LODO 5 folds (4 treino -> 1 teste). TODOS os coeficientes sao ajustados nos
4 dias de treino e aplicados cego no dia omitido. Cada dia e' reportado
separado.

Alunos:
  HAR-RV    : RV_hat = b0 + b1*RV1 + b2*RV5 + b3*RV22   (baseline)
  HAR+BETA  : HAR + g*beta_CKS   (beta padronizado no treino)
  HAR+ACF1  : HAR + g*acf1       (acf1 padronizado no treino)
  HAR+BETA+A: HAR + g*beta_CKS + d*acf1

Metricas (alvo RV em RV^2 -> sqrt; alvo amplitude em pontos de preco):
  R2_oos : 1 - MSE / MSEnull, MSEnull = MSE da media do alvo no treino
           (baseline zero-informacao, NAO a variancia do teste)
  dMSE_% : 100*(MSE_modelo/MSE_HAR - 1)  (negativo = melhor que HAR)
  QLIKE  : em RV^2 (variancia realizada) e em RV (sqrt) -- dito explicito
Amplitude futura = (max(mid) - min(mid)) em [t_ref, t_ref+h], pontos de preco.

Sanitizacao/custo: `sanitizacao.py` (unica fonte). Gap > GAP_ALERTA_S (3 s)
invalida qualquer janela que o cruze, no lookback e no futuro.

Uso: env -u PYTHONPATH .venv/bin/python research/valida_betacks_multih.py
Saida: research/valida_betacks_multih.json
"""
import json
import math
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import cache_loader as C  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402
import sanitizacao as S  # noqa: E402

DIAS = C.DIAS
JANELAS = (60, 180)
HORIZ = (60, 180, 300)


# --------------------------------------------------------------------------
# Barras causais de tempo
# --------------------------------------------------------------------------
def cruz_gap(t0, t1, gaps_l):
    for g0, g1 in gaps_l:
        if t0 <= g1 and t1 >= g0:
            return True
    return False


def barras(dia, janela):
    """Fim de cada barra k*janela; indice do snapshot causal <= k."""
    k0 = math.floor(dia.bts[0] / janela) * janela + janela
    ks = np.arange(k0, dia.bts[-1], janela)
    idx = np.searchsorted(dia.bts, ks, side="right") - 1
    return ks, idx


# --------------------------------------------------------------------------
# Features por barra: beta_CKS (OFI CKS 5 niveis), acf1 (agressao), RV, amp
# --------------------------------------------------------------------------
def features_barra(dia, ks, idx, janela, gaps_l):
    ofi = np.concatenate([[0.0], D.ofi_nivel(dia.pb, dia.qb, dia.pa, dia.qa, 5)])
    dm = np.diff(dia.mid, prepend=dia.mid[0])
    lado = dia.lado()
    m = len(idx)
    beta = np.full(m, np.nan)
    acf1 = np.full(m, np.nan)
    rv = np.full(m, np.nan)
    amp = np.full(m, np.nan)
    t_ref = np.full(m, np.nan)
    for b in range(m):
        j = int(idx[b])
        ia = int(np.searchsorted(dia.bts, ks[b] - janela, side="right"))
        if ia >= j:
            continue
        if cruz_gap(dia.bts[ia], dia.bts[j], gaps_l):
            continue
        dmid = dm[ia + 1:j + 1]
        o = ofi[ia + 1:j + 1]
        if len(dmid) >= 3 and np.var(o) > 1e-18:
            beta[b] = float(np.cov(dmid, o)[0, 1] / np.var(o))
        t0, t1 = float(dia.bts[ia]), float(dia.bts[j])
        ta = int(np.searchsorted(dia.ts, t0))
        tb = int(np.searchsorted(dia.ts, t1, side="right"))
        l_seg = lado[ta:tb]
        if len(l_seg) >= 5 and (l_seg != 0).any():
            acf1[b] = D.acf1(l_seg.astype(float))
        rv[b] = math.sqrt(max(float(np.sum(dmid ** 2)), 0.0))
        x = dia.mid[ia:j + 1]
        amp[b] = float(x.max() - x.min())
        t_ref[b] = t1
    return {"beta": beta, "acf1": acf1, "rv": rv, "amp": amp, "t_ref": t_ref}


def alvos(dia, t_ref, h, gaps_l):
    """RV^2 e amplitude (high-low) em (t_ref, t_ref+h], sem cruzar gap."""
    n = len(t_ref)
    rv2 = np.full(n, np.nan)
    amp = np.full(n, np.nan)
    for q in range(n):
        t0 = float(t_ref[q])
        if not np.isfinite(t0) or cruz_gap(t0, t0 + h, gaps_l):
            continue
        ia = int(np.searchsorted(dia.bts, t0, side="right"))
        ib = int(np.searchsorted(dia.bts, t0 + h, side="right"))
        if ia >= ib or ib > dia.n:
            continue
        seg = dia.mid[ia:ib]
        if len(seg) < 2:
            continue
        rv2[q] = float(np.sum(np.diff(seg) ** 2))
        amp[q] = float(seg.max() - seg.min())
    return rv2, amp


# --------------------------------------------------------------------------
# LODO
# --------------------------------------------------------------------------
def _lag_smooth(x, k):
    out = np.full(len(x), np.nan)
    for i in range(k - 1, len(x)):
        seg = x[i - k + 1:i + 1]
        if np.isfinite(seg).all():
            out[i] = float(np.mean(seg ** 2))
    return out


def bloco(f):
    ok = (np.isfinite(f["beta"]) & np.isfinite(f["acf1"]) &
          np.isfinite(f["rv1"]) & np.isfinite(f["rv5"]) &
          np.isfinite(f["rv22"]) & np.isfinite(f["tgt_rv2"]) &
          np.isfinite(f["tgt_amp"]))
    return ok


def ajusta(X, y):
    A = np.column_stack([np.ones(len(y))] + [np.asarray(c, float) for c in X])
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    return coef


def prediz(coef, X):
    A = np.column_stack([np.ones(len(X[0]))] + [np.asarray(c, float) for c in X])
    return A @ coef


def qlike(y_true, y_pred, unidade):
    yt = np.asarray(y_true, float)
    yp = np.maximum(np.asarray(y_pred, float), 1e-12)
    if unidade == "RV":
        yt = yt ** 2
        yp = yp ** 2
    yt = np.maximum(yt, 1e-12)
    return float(np.mean(yt / yp - np.log(yt / yp) - 1.0))


def celula(dados, janela, h, gaps):
    feats = {}
    for dd in DIAS:
        d = dados[dd]
        ks, idx = barras(d, janela)
        f = features_barra(d, ks, idx, janela, gaps[dd])
        tgt_rv2, tgt_amp = alvos(d, f["t_ref"], h, gaps[dd])
        rv2 = np.where(np.isfinite(f["rv"]), f["rv"] ** 2, np.nan)
        feats[dd] = {
            "beta": f["beta"], "acf1": f["acf1"],
            "rv1": np.sqrt(np.maximum(rv2, 0.0)),
            "rv5": np.sqrt(np.maximum(_lag_smooth(rv2, 5), 0.0)),
            "rv22": np.sqrt(np.maximum(_lag_smooth(rv2, 22), 0.0)),
            "tgt_rv2": tgt_rv2, "tgt_amp": tgt_amp,
        }

    por_dia = {}
    for td in DIAS:
        tre = [x for x in DIAS if x != td]
        xh, xb, xa, yrv, yamp = [], [], [], [], []
        for dd in tre:
            f = feats[dd]
            ok = bloco(f)
            if not ok.any():
                continue
            xh.append(np.column_stack([f["rv1"][ok], f["rv5"][ok], f["rv22"][ok]]))
            xb.append(f["beta"][ok])
            xa.append(f["acf1"][ok])
            yrv.append(np.sqrt(np.maximum(f["tgt_rv2"][ok], 0.0)))
            yamp.append(f["tgt_amp"][ok])
        if not xh:
            por_dia[td] = {"n": 0, "aviso": "sem treino"}
            continue
        Xh = np.vstack(xh)
        xb_c, xa_c = np.concatenate(xb), np.concatenate(xa)
        yrv, yamp = np.concatenate(yrv), np.concatenate(yamp)
        mb, sb = float(xb_c.mean()), float(xb_c.std()) or 1.0
        ma, sa = float(xa_c.mean()), float(xa_c.std()) or 1.0
        zb, za = (xb_c - mb) / sb, (xa_c - ma) / sa

        Xs = {"HAR": [Xh], "HAR+BETA": [Xh, zb], "HAR+ACF1": [Xh, za],
              "HAR+BETA+ACF1": [Xh, zb, za]}
        coef_rv = {k: ajusta(v, yrv) for k, v in Xs.items()}
        coef_amp = {k: ajusta(v, yamp) for k, v in Xs.items()}

        f = feats[td]
        ok = bloco(f)
        if ok.sum() < 5:
            por_dia[td] = {"n": int(ok.sum()), "aviso": "poucas linhas"}
            continue
        Xht = np.column_stack([f["rv1"][ok], f["rv5"][ok], f["rv22"][ok]])
        zbt = (f["beta"][ok] - mb) / sb
        zat = (f["acf1"][ok] - ma) / sa
        Xt = {"HAR": [Xht], "HAR+BETA": [Xht, zbt], "HAR+ACF1": [Xht, zat],
              "HAR+BETA+ACF1": [Xht, zbt, zat]}
        yt_rv2 = f["tgt_rv2"][ok]
        yt_rv = np.sqrt(np.maximum(yt_rv2, 0.0))
        yt_amp = f["tgt_amp"][ok]
        mse_null_rv = float(np.mean((yt_rv - yrv.mean()) ** 2))
        mse_null_amp = float(np.mean((yt_amp - yamp.mean()) ** 2))

        linha = {"n": int(ok.sum()), "mse_null_rv": mse_null_rv,
                 "mse_null_amp": mse_null_amp,
                 "coef_beta_rv": float(coef_rv["HAR+BETA"][-1]),
                 "coef_acf1_rv": float(coef_rv["HAR+ACF1"][-1]),
                 "coef_beta_amp": float(coef_amp["HAR+BETA"][-1]),
                 "coef_acf1_amp": float(coef_amp["HAR+ACF1"][-1]),
                 "rv": {}, "amp": {}}
        for nome in Xt:
            pr_rv = prediz(coef_rv[nome], Xt[nome])
            pr_amp = prediz(coef_amp[nome], Xt[nome])
            mse_rv = float(np.mean((yt_rv - pr_rv) ** 2))
            mse_amp = float(np.mean((yt_amp - pr_amp) ** 2))
            linha["rv"][nome] = {
                "mse": mse_rv,
                "r2_oos": float(1 - mse_rv / mse_null_rv)
                if mse_null_rv > 0 else None,
                "qlike_rv2": qlike(yt_rv2, pr_rv ** 2, "RV2"),
                "qlike_rv": qlike(yt_rv, pr_rv, "RV"),
                "corr": float(np.corrcoef(yt_rv, pr_rv)[0, 1])
                if yt_rv.std() > 0 else None,
            }
            linha["amp"][nome] = {
                "mse": mse_amp,
                "r2_oos": float(1 - mse_amp / mse_null_amp)
                if mse_null_amp > 0 else None,
                "corr": float(np.corrcoef(yt_amp, pr_amp)[0, 1])
                if yt_amp.std() > 0 else None,
            }
        base_rv = linha["rv"]["HAR"]["mse"]
        base_amp = linha["amp"]["HAR"]["mse"]
        for nome in Xt:
            linha["rv"][nome]["dmse_pct"] = 100.0 * (
                linha["rv"][nome]["mse"] / base_rv - 1) if base_rv > 0 else None
            linha["amp"][nome]["dmse_pct"] = 100.0 * (
                linha["amp"][nome]["mse"] / base_amp - 1) if base_amp > 0 else None
        por_dia[td] = linha
    return por_dia


def _reporta(chave, cel):
    print(f"\n=== {chave} ===", flush=True)
    for td, row in cel.items():
        if "rv" not in row:
            print(f"  {td}: {row}", flush=True)
            continue
        r, rb, ra, rba = (row["rv"]["HAR"], row["rv"]["HAR+BETA"],
                          row["rv"]["HAR+ACF1"], row["rv"]["HAR+BETA+ACF1"])
        ab, aa = row["amp"]["HAR+BETA"], row["amp"]["HAR+ACF1"]
        print(f"  {td} n={row['n']} R2oos HAR={r['r2_oos']:+.4f} "
              f"+B={rb['r2_oos']:+.4f} +A={ra['r2_oos']:+.4f} "
              f"+BA={rba['r2_oos']:+.4f} | dMSE%rv +B={rb['dmse_pct']:+.2f} "
              f"+A={ra['dmse_pct']:+.2f} +BA={rba['dmse_pct']:+.2f} | "
              f"amp +B={ab['dmse_pct']:+.2f} +A={aa['dmse_pct']:+.2f}",
              flush=True)


def main(argv=None):
    dados, gaps = {}, {}
    for dd in DIAS:
        d = C.carrega(dd)
        dados[dd] = d
        gaps[dd] = S.gaps(d.bts.tolist())
        print(f"carregado {dd}: n={d.n} snaps gaps3s={len(gaps[dd])}", flush=True)

    out = {"dias": list(DIAS), "janelas": list(JANELAS),
           "horizontes": list(HORIZ),
           "unidade_rv": "alvo RV^2; R2/Qlike em RV (sqrt) e QLIKE tambem em RV^2",
           "unidade_amp": "pontos de preco do WIN (high-low do mid)",
           "lodo": "5 folds 4->1, coefs ajustados nos 4 dias de treino",
           "celulas": {}}
    for jan in JANELAS:
        for h in HORIZ:
            chave = f"J{jan}_h{h}"
            cel = celula(dados, jan, h, gaps)
            out["celulas"][chave] = cel
            _reporta(chave, cel)
    with open(os.path.join(RAIZ, "research", "valida_betacks_multih.json"), "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("\n-> research/valida_betacks_multih.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
