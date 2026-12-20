from __future__ import annotations

"""MLOFI5 (OFI L1..L5 normalizado) preditivo, com custo e decaimento.

Diagnostico dia a dia. Nada e' promovido para core/.
Custo congelado em research/sanitizacao.py:
  CUSTO_PASSIVO = 2.56  (round-trip passivo / BTG+RLP)
  CUSTO_ATIVO   = 7.56  (cruzando 1 tick = 5.00 + 2.56)

Passos:
  1. Curva de retorno por |z| do MLOFI5, z-score CAUSAL (media/desvio moving
     da janela anterior, sem olhar o futuro).
     Horizontes 5/10/15/30/60 s; faixas |z|: [0,1), [1,2), [2,3), >=3.
     Retorno BRUTO (mid->mid) e EXECUTAVEL (compra no ask, venda no bid).
  2. Na faixa |z|>=2: MLOFI5 isolado vs MLOFI5 com microprice-mid bruto
     apontando na mesma direcao.
  3. Anti-clustering: repetir |z|>=2 e >=3 com cooldown minimo de 15 s entre
     disparos (o mesmo instante pode marcar muitos snapshots).

Uso: .venv/bin/python research/diagnostico_mlofi_custo.py [--dias ...]
"""
import argparse
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402

HORIZONTES = (5, 10, 15, 30, 60)
FAIXAS = ((0.0, 1.0), (1.0, 2.0), (2.0, 3.0), (3.0, float("inf")))
DIAS = S.DIAS_PADRAO
COOLDOWN_S = 15.0


# --------------------------------------------------------------------------
# Sinais
# --------------------------------------------------------------------------
def mlofi5_normalizado(pb, qb, pa, qa):
    """OFI L1..L5 dividido pela metade da profundidade dos 5 niveis.

    Retorna array de tamanho n-1 (transicoes de snapshot).
    """
    ofi5 = D.ofi_nivel(pb, qb, pa, qa, 5)
    prof = (qb[:, :5].sum(axis=1) + qa[:, :5].sum(axis=1)) / 2.0
    prof_ant = np.roll(prof, 1)
    prof_ant[0] = prof[0]
    return D.normaliza(ofi5, prof_ant[:len(ofi5)])


def zscore_causal_nz(ml5, janela=300):
    """Z-score causal sobre os eventos NAO-ZERO do MLOFI5.

    72,7% dos snapshots tem ml5==0 (book parado). Incluir esses zeros no
    rolling sd colapsa a escala e todo evento nao-zero vira |z|~2
    (medido: 30.420 'sinais' em |z|>=2 com sd geral 0.71).
    Aqui a padronizacao usa apenas as observacoes anteriores nao-zero.

    Retorna array do tamanho de ml5 com NaN onde ml5==0 ou sem historico.
    """
    n = len(ml5)
    out = np.full(n, np.nan)
    hist = []
    for i in range(n):
        v = ml5[i]
        if v == 0.0:
            continue
        if len(hist) >= 30:
            seg = np.asarray(hist[-janela:], dtype=float)
            sd = seg.std()
            if sd > 0:
                out[i] = (v - seg.mean()) / sd
        hist.append(v)
    return out


def micro_menos_mid(pb, qb, pa, qa):
    """microprice - mid (sem Kalman), L1 bid/ask."""
    b_mid = (pa[:, 0] + pb[:, 0]) / 2.0
    soma = qb[:, 0] + qa[:, 0]
    micro = np.where(soma > 0,
                     pb[:, 0] + (pa[:, 0] - pb[:, 0]) * qb[:, 0] / np.where(soma > 0, soma, 1),
                     b_mid)
    return micro - b_mid


# --------------------------------------------------------------------------
# Retornos
# --------------------------------------------------------------------------
def retorno_em(bts, mid, bid, ask, i0, h, lado):
    """Retorno executavel/bruto de i0 a i0+h segundos.

    lado = +1 (LONG: compra no ask de t0, vende no bid de t0+h)
    lado = -1 (SHORT: vende no bid de t0, recompra no ask de t0+h)
    Retorna (bruto_mid, exec) ou (None, None) se sem destino.
    """
    t0 = bts[i0]
    j = int(np.searchsorted(bts, t0 + h))
    if j >= len(bts):
        return None, None
    bruto = lado * (mid[j] - mid[i0])
    if lado > 0:
        exe = bid[j] - ask[i0]
    else:
        exe = bid[i0] - ask[j]
    return float(bruto), float(exe)


def estat(a):
    a = np.asarray(a, dtype=float)
    n = len(a)
    if n < 2:
        return None
    m = a.mean()
    se = a.std(ddof=1) / n ** 0.5
    return {"n": n, "media": m, "se": se,
            "t0": (m / se) if se > 0 else float("nan"),
            "t_pass": ((m - S.CUSTO_PASSIVO) / se) if se > 0 else float("nan"),
            "t_ativ": ((m - S.CUSTO_ATIVO) / se) if se > 0 else float("nan"),
            "liq_pass": m - S.CUSTO_PASSIVO,
            "liq_ativ": m - S.CUSTO_ATIVO}


# --------------------------------------------------------------------------
# Analise
# --------------------------------------------------------------------------
def analisa_dia(dia, verbose=True):  # noqa: PLR0915
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    b_mid = (pa[:, 0] + pb[:, 0]) / 2.0
    bid = pb[:, 0]
    ask = pa[:, 0]

    ml5 = mlofi5_normalizado(pb, qb, pa, qa)
    # ml5 tem n-1 elementos (transicao i->i+1); alinhado ao snapshot i+1
    ml5 = np.concatenate([[0.0], ml5])[:len(bts)]
    z = zscore_causal_nz(ml5, janela=300)
    desv = micro_menos_mid(pb, qb, pa, qa)

    res = {"dia": dia, "n_snaps": len(bts), "faixas": {}, "confirm": {},
           "cooldown": {}}

    def linha(sel_mask, h, lado, cooldown=False):
        """Retorno para UMA mascara e UM lado (LONG ou SHORT).

        lado = +1 long, -1 short. Cooldown de 15 s entre disparos se pedido.
        """
        idxs = np.where(sel_mask)[0]
        if cooldown:
            keep = []
            last = -1e18
            for i in idxs:
                if bts[i] - last >= COOLDOWN_S:
                    keep.append(i)
                    last = bts[i]
            idxs = np.array(keep, dtype=int)
        br, ex = [], []
        for i in idxs:
            r = retorno_em(bts, b_mid, bid, ask, int(i), h, lado)
            if r[0] is not None:
                br.append(r[0]); ex.append(r[1])
        return {"bruto": estat(br), "exec": estat(ex), "n_sinal": int(len(idxs))}

    for f0, f1 in FAIXAS:
        nome = f"{f0:g}-{f1:g}" if f1 != float("inf") else f">={f0:g}"
        masc = (np.abs(z) >= f0) & (np.abs(z) < f1) & np.isfinite(z)
        for lado_lbl, sinal in (("long", +1), ("short", -1)):
            masc_l = masc & (np.sign(z) == sinal)
            cel = res["faixas"].setdefault(nome, {})
            cel[lado_lbl] = {}
            for h in HORIZONTES:
                cel[lado_lbl][h] = linha(masc_l, h, sinal)

    # faixa |z|>=2 combinada com confirmacao do microprice-mid bruto
    masc2 = (np.abs(z) >= 2.0) & np.isfinite(z)
    for lado_lbl, sinal in (("long", +1), ("short", -1)):
        m = masc2 & (np.sign(z) == sinal)
        conf = m & (np.sign(desv) == sinal)
        res["confirm"].setdefault(lado_lbl, {})
        for h in HORIZONTES:
            res["confirm"][lado_lbl][h] = {
                "isolado": linha(m, h, sinal),
                "com_micro": linha(conf, h, sinal)}

    # cooldown 15s para |z|>=2 e >=3
    for lim in (2.0, 3.0):
        nome = f">={lim:g}"
        res["cooldown"].setdefault(nome, {})
        for lado_lbl, sinal in (("long", +1), ("short", -1)):
            m = (np.abs(z) >= lim) & np.isfinite(z) & (np.sign(z) == sinal)
            res["cooldown"][nome].setdefault(lado_lbl, {})
            for h in HORIZONTES:
                res["cooldown"][nome][lado_lbl][h] = linha(m, h, sinal,
                                                           cooldown=True)
    return res


def mid_teto(dia):  # noqa: PLR0915
    """Teto teorico em MID (sem spread, sem selecao adversa) por |z|.

    Compra/venda no MID de t0 e fecha no MID de t0+h; desconto = CUSTO_PASSIVO
    (2,56). Se nem em mid o ganho passa 2,56, nao ha como pagar custo algum.
    """
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    ml5 = mlofi5_normalizado(pb, qb, pa, qa)
    ml5 = np.concatenate([[0.0], ml5])[:len(bts)]
    z = zscore_causal_nz(ml5, 300)
    fin = np.isfinite(z)
    out = {"dia": dia, "limites": {}}
    for lim in (2.0, 3.0):
        for lado_lbl, sinal in (("long", +1), ("short", -1)):
            m = fin & (np.abs(z) >= lim) & (np.sign(z) == sinal)
            idx = np.where(m)[0]
            keep, last = [], -1e18
            for i in idx:
                if bts[i] - last >= COOLDOWN_S:
                    keep.append(int(i)); last = bts[i]
            res = {}
            for h in HORIZONTES:
                vals = []
                for i in keep:
                    j = int(np.searchsorted(bts, bts[i] + h))
                    if j < len(bts):
                        vals.append(sinal * (mid[j] - mid[i]))
                res[str(h)] = estat(vals)
                res[str(h) + "_n"] = len(keep)
            out["limites"].setdefault(f"{lim:g}", {})[lado_lbl] = res
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", nargs="*", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--mid", action="store_true",
                    help="testa o teto em mid (sem spread) por |z|")
    args = ap.parse_args(argv)
    dias = args.dias or list(DIAS)
    out = []
    for dia in dias:
        try:
            r = mid_teto(dia) if args.mid else analisa_dia(dia)
            out.append(r)
        except Exception as e:  # noqa: BLE001
            print(f"ERRO {dia}: {e}", flush=True)
            out.append({"dia": dia, "erro": str(e)})
    if args.json:
        with open(args.json, "w") as f:
            json.dump(out, f, default=float, indent=1)
        print(f"-> {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
