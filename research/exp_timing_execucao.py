from __future__ import annotations

"""Prioridade 3: MLOFI5/microprice como filtro de timing de execucao.

Grade neutra: a cada 30 s dentro da janela comum (09:52:38 -> 14:41:57),
alternando COMPRA e VENDA (desacoplado de qualquer sinal de entrada).

Modelo de fila L2 conservador (market-by-price, sem L3):
  - Ordem passiva de COMPRA em p_ent = bid0(t0) entra ATRAS de Q_frente
    (= qb0(t0)) + latencia. VENDA analogo no ask.
  - Preenche quando (a) o preco cruza atraves do nivel (bid < p_ent para
    compra; ask > p_ent para venda), ou (b) o volume negociado nesse nivel
    (agressor do lado oposto no preco p_ent) consume Q_frente.
  - Janela de exposicao: EXPIRA_S = 5 s; se nao preencher, catch-up a
    mercado no preco do lado oposto em t0+5 s.

Politicas:
  A — cruzar sempre (taker imediato).
  B — apregoar sempre (maker com catch-up 5 s).
  C — adaptativa: apregoar quando o sinal (MLOFI5 z causal) aponta a favor
      ou neutro; cruzar quando aponta contra (risco de fuga/catch-up).

Metricas por dia e por lado (COMPRA/VENDA):
  IS (implementation shortfall) em pts contra o mid de chegada,
  taxa de fill passivo, markout 1/5/30/60 s.

Uso: .venv/bin/python research/exp_timing_execucao.py
"""
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402
import diagnostico_sensores_literatura as D  # noqa: E402
import diagnostico_mlofi_custo as M  # noqa: E402

DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")
SOD_LO = 35558.1
SOD_HI = 52917.9
PASSO_S = 30.0
EXPIRA_S = 5.0
MARKOUTS = (1, 5, 30, 60)
LIMIAR_CONTRA = 1.0


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def _grade(bts):
    """Instantes da grade: a cada 30 s na janela comum, alternando lado."""
    out = []
    t = None
    for i, ts in enumerate(bts):
        s = _sod(ts)
        if s < SOD_LO:
            continue
        if s > SOD_HI:
            break
        if t is None:
            t = ts
        if ts >= t:
            lado = 1 if (len(out) % 2 == 0) else -1
            out.append((i, ts, lado))
            t = ts + PASSO_S
    return out


def _simula_fill(ts_tick, ult_tick, vol_tick, lado_tick, bts, bid, ask, qb,  # noqa: PLR0913
                 qa, i, lado):
    """Simula ordem passiva em i (compra no bid, venda no ask).

    Modelo conservador (market-by-price): a ordem entra atras de Q_frente
    (= volume do melhor nivel em t0) + a latencia de 1 snapshot.
    Preenche quando:
      (a) o preco ATRAVESSA o nivel (bid < p_ent compra / ask > p_ent venda);
      (b) o volume NEGOCIADO NO PRECO DE ENTRADA (last == p_ent e o lado do
          tick e o agressor oposto) consome Q_frente;
      (c) o preco no nivel seca (q nivel == 0) sem reposicao -> a fila nao
          e mais a nossa (zera q_frente).
    Na verdade (c) e conservador demais; usamos so (a) e (b).

    Retorna (fill, preco_exec, t_exec_idx). Sem fill em EXPIRA_S: catch-up a
    mercado (ask/bid) no ultimo snapshot da janela.
    """
    p_ent = bid[i] if lado > 0 else ask[i]
    q_frente = qb[i, 0] if lado > 0 else qa[i, 0]
    t0 = bts[i]
    j_end = int(np.searchsorted(bts, t0 + EXPIRA_S))
    j_end = min(max(j_end, i + 1), len(bts) - 1)
    a_t = int(np.searchsorted(ts_tick, t0))
    e_t = int(np.searchsorted(ts_tick, t0 + EXPIRA_S))
    e_t = min(e_t, len(ts_tick))
    for k in range(a_t, e_t):
        # (a) preco atravessou
        j = int(np.searchsorted(bts, ts_tick[k]))
        j = min(j, len(bts) - 1)
        if lado > 0 and bid[j] < p_ent:
            return True, p_ent, j
        if lado < 0 and ask[j] > p_ent:
            return True, p_ent, j
        # (b) volume negociado NO PRECO DE ENTRADA, agressor contra
        if ult_tick[k] == p_ent:
            if lado > 0 and lado_tick[k] < 0:
                q_frente -= vol_tick[k]
            elif lado < 0 and lado_tick[k] > 0:
                q_frente -= vol_tick[k]
        if q_frente <= 0:
            return True, p_ent, j
    preco = ask[j_end] if lado > 0 else bid[j_end]
    return False, preco, j_end


def simula_dia(dia):  # noqa: PLR0912
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    bid = pb[:, 0]
    ask = pa[:, 0]
    ts_tick = d["ts"]
    vol = d["vol"]
    lado_tick = d["lado"]

    ml5 = M.mlofi5_normalizado(pb, qb, pa, qa)
    ml5 = np.concatenate([[0.0], ml5])[:len(bts)]
    z = M.zscore_causal_nz(ml5, 300)
    z = np.where(np.isfinite(z), z, 0.0)

    grade = _grade(bts)
    rows = []
    for i, ts, lado in grade:
        if i >= len(bts) - 2:
            continue
        m0 = mid[i]
        # A: cruzar sempre
        preco_A = ask[i] if lado > 0 else bid[i]
        # B: apregoar sempre
        fill_B, preco_B, idx_B = _simula_fill(
            ts_tick, d["last"], vol, lado_tick, bts, bid, ask, qb, qa, i, lado)
        # C: adaptativa
        contra = (z[i] * lado) < -LIMIAR_CONTRA
        if contra:
            preco_C = ask[i] if lado > 0 else bid[i]
            fill_C = False
            idx_C = i
        else:
            preco_C = preco_B
            fill_C = fill_B
            idx_C = idx_B
        rows.append({
            "i": i, "ts": ts, "lado": lado, "m0": m0, "mid": mid,
            "A": preco_A, "B": preco_B, "C": preco_C,
            "fill_B": fill_B, "fill_C": fill_C, "idx_B": idx_B, "idx_C": idx_C,
        })

    def is_pts(preco, lado, m0):
        return (preco - m0) * lado

    res: dict = {"dia": dia, "n_ordens": len(rows), "por_pol": {},
                 "fill_B": float(np.mean([r["fill_B"] for r in rows])) if rows else 0.0,
                 "fill_C": float(np.mean([r["fill_C"] for r in rows])) if rows else 0.0}
    for pol in ("A", "B", "C"):
        for ld in (1, -1):
            sel = [r for r in rows if r["lado"] == ld]
            if not sel:
                continue
            vals = [is_pts(r[pol], ld, r["m0"]) for r in sel]
            # markout: preco executado vs mid em t_exec + h, para cada politica
            mo = {}
            for h in MARKOUTS:
                mv = []
                for r in sel:
                    t_exec = r["ts"] if pol == "A" else None
                    if pol == "B":
                        t_exec = r["ts"] + (0.0 if r["fill_B"] else EXPIRA_S)
                    elif pol == "C":
                        if (not r["fill_C"]) and (r["C"] == r["A"]):
                            t_exec = r["ts"]
                        else:
                            t_exec = r["ts"] + (0.0 if r["fill_C"] else EXPIRA_S)
                    if t_exec is None:
                        t_exec = r["ts"]
                    k = int(np.searchsorted(bts, t_exec + h))
                    k = min(k, len(bts) - 1)
                    mv.append((mid[k] - r[pol]) * ld)
                mo[str(h)] = float(np.mean(mv))
            res["por_pol"].setdefault(pol, {})[ld] = {
                "n": len(vals),
                "is_mean": float(np.mean(vals)),
                "is_med": float(np.median(vals)),
                "markout": mo,
            }
    return res


def main(argv=None):
    import argparse
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)
    tot = {}
    for dia in DIAS:
        r = simula_dia(dia)
        tot[dia] = r
        print(f"\n=== {dia} ordens={r['n_ordens']} "
              f"fillB={r['fill_B']:.2f} fillC={r['fill_C']:.2f}")
        for pol in ("A", "B", "C"):
            for ld in (1, -1):
                v = r["por_pol"].get(pol, {}).get(ld)
                if not v:
                    continue
                print(f"  {pol} {'COMPRA' if ld>0 else 'VENDA'} n={v['n']:4d} "
                      f"IS_med={v['is_med']:7.2f} IS_mean={v['is_mean']:7.2f} "
                      f"mk1={v['markout']['1']:+6.2f} mk5={v['markout']['5']:+6.2f}")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(tot, f, default=float, indent=1)
        print(f"\n-> {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
