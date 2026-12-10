#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402

CUSTO_PASSIVO = 2.56
CUSTO_MERCADO = 7.56

BORDAS_IMB = np.array([0.239, 0.418, 0.583, 0.755])
SPREAD_1TICK_PTS = 7.5

JANELA_LATCH_S = 1.0
KADD_ADIC = 10.0
KCANC_CAN = 50.0

HORIZONTES_S = (5, 15, 30)
H_PRINCIPAL = 15
GAP_MAX_S = 3.0
HORA_INI = 9
HORA_FIM = 17
N_MIN = 30
WARMUP_MIN = 5

def carrega(dia: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    cur = M.conecta().cursor()
    return M.carrega_ticks(cur, dia), M.carrega_book(cur, dia)

def serie_book(book: pd.DataFrame) -> pd.DataFrame:
    b = M.pivot_book(book).sort_index()
    b.index = pd.DatetimeIndex(b.index).as_unit("ns")
    b["mid"] = (b["bid0"] + b["ask0"]) / 2.0
    b["bid"] = b["bid0"]
    b["ask"] = b["ask0"]
    return b

def estados(b: pd.DataFrame) -> np.ndarray:
    qb = b["qbid0"].to_numpy(float)
    qa = b["qask0"].to_numpy(float)
    tot = qb + qa
    imb = np.where(tot > 0, qb / tot, 0.5)
    faixa = np.searchsorted(BORDAS_IMB, imb)
    spread = b["ask0"].to_numpy(float) - b["bid0"].to_numpy(float)
    sx = np.where(spread <= SPREAD_1TICK_PTS, 0, 1)
    return (faixa * 2 + sx).astype(np.int64)

def filas(b: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    qb = b["qbid0"].to_numpy(float)
    qa = b["qask0"].to_numpy(float)
    dqb = np.diff(qb, prepend=np.nan)
    dqa = np.diff(qa, prepend=np.nan)
    add_bid = np.where(np.isnan(dqb), 0.0, np.maximum(dqb, 0.0))
    add_ask = np.where(np.isnan(dqa), 0.0, np.maximum(dqa, 0.0))
    can_bid = np.where(np.isnan(dqb), 0.0, np.maximum(-dqb, 0.0))
    can_ask = np.where(np.isnan(dqa), 0.0, np.maximum(-dqa, 0.0))
    return add_bid, add_ask, can_bid, can_ask

def soma_janela_anterior(x: np.ndarray, ts_ns: np.ndarray, janela_s: float) -> np.ndarray:
    prefixo = np.concatenate([[0.0], np.cumsum(x)])
    lo = np.searchsorted(ts_ns, ts_ns - int(janela_s * 1e9), side="left")
    hi = np.searchsorted(ts_ns, ts_ns, side="left")
    return prefixo[hi] - prefixo[lo]

def idx_ns(b: pd.DataFrame) -> np.ndarray:
    return pd.DatetimeIndex(b.index).as_unit("ns").asi8

def retorno(b: pd.DataFrame, i0: np.ndarray, h_s: int, direcao: int) -> np.ndarray:
    ns = idx_ns(b)
    mid = b["mid"].to_numpy(float)
    alvo = ns[i0] + int(h_s * 1e9)
    j = np.minimum(np.searchsorted(ns, alvo, side="left"), len(ns) - 1)
    return (mid[j] - mid[i0]) * direcao

def sem_gap(b: pd.DataFrame, i0: np.ndarray, h_s: int) -> np.ndarray:
    ns = idx_ns(b)
    dt = np.diff(ns, prepend=ns[0]) / 1e9
    quebra = (dt > GAP_MAX_S).astype(np.int64)
    prefixo = np.concatenate([[0], np.cumsum(quebra)])
    lo = i0
    hi = np.minimum(np.searchsorted(ns, ns[i0] + int(h_s * 1e9), side="left"), len(ns) - 1)
    return (prefixo[hi + 1] - prefixo[lo + 1]) == 0

def subamostra_nao_sobreposta(idxs: np.ndarray, ns: np.ndarray, h_s: int) -> np.ndarray:
    if len(idxs) == 0:
        return idxs
    saida = []
    ultimo = -np.inf
    passo = h_s * 1e9
    for i in idxs:
        t = ns[i]
        if t - ultimo >= passo:
            saida.append(i)
            ultimo = t
    return np.array(saida, dtype=np.int64)

def avalia_celula(mid_traj: dict, idxs: np.ndarray, h_s: int, direcao: int,
                  sem_gap_mask: np.ndarray) -> dict:
    if len(idxs) == 0:
        return {"n_val": 0, "bruto": float("nan"), "liq": float("nan"),
                "mfe_med": float("nan"), "mae_med": float("nan"),
                "ic95": (float("nan"), float("nan")),
                "ic95_ni": (float("nan"), float("nan")), "n_ni": 0}
    idxs = idxs[sem_gap_mask[idxs]]
    if len(idxs) == 0:
        return {"n_val": 0, "bruto": float("nan"), "liq": float("nan"),
                "mfe_med": float("nan"), "mae_med": float("nan"),
                "ic95": (float("nan"), float("nan")),
                "ic95_ni": (float("nan"), float("nan")), "n_ni": 0}
    ns = mid_traj["ns"]
    mid = mid_traj["mid"] * direcao
    j = np.minimum(np.searchsorted(ns, ns[idxs] + int(h_s * 1e9), side="left"), len(ns) - 1)
    ret = mid[j] - mid[idxs]
    mfe = np.empty(len(idxs)); mae = np.empty(len(idxs))
    for k, (i0, jj) in enumerate(zip(idxs, j, strict=False)):
        if jj <= i0:
            mfe[k] = 0.0; mae[k] = 0.0
            continue
        seg = mid[i0:jj + 1] - mid[i0]
        mfe[k] = seg.max(); mae[k] = seg.min()
    ok = np.isfinite(ret)
    ret, mfe, mae = ret[ok], mfe[ok], mae[ok]
    if len(ret) == 0:
        return {"n_val": 0, "bruto": float("nan"), "liq": float("nan"),
                "mfe_med": float("nan"), "mae_med": float("nan"),
                "ic95": (float("nan"), float("nan")),
                "ic95_ni": (float("nan"), float("nan")), "n_ni": 0}
    mu = float(np.mean(ret))
    sd = float(np.std(ret, ddof=1)) if len(ret) > 1 else 0.0
    semi = 1.96 * sd / np.sqrt(len(ret)) if len(ret) > 1 else float("nan")
    idx_ni = subamostra_nao_sobreposta(idxs, ns, h_s)
    j_ni = np.minimum(np.searchsorted(ns, ns[idx_ni] + int(h_s * 1e9), side="left"),
                      len(ns) - 1)
    ret_ni = mid[j_ni] - mid[idx_ni]
    if len(ret_ni) > 1:
        mu_ni = float(np.mean(ret_ni))
        semi_ni = 1.96 * float(np.std(ret_ni, ddof=1)) / np.sqrt(len(ret_ni))
        ic_ni = (mu_ni - semi_ni, mu_ni + semi_ni)
        n_ni = int(len(ret_ni))
    else:
        ic_ni = (float("nan"), float("nan"))
        n_ni = int(len(ret_ni))
    return {
        "n_val": int(len(ret)), "bruto": mu, "liq": mu - CUSTO_PASSIVO,
        "mfe_med": float(np.median(mfe)), "mae_med": float(np.median(mae)),
        "ic95": (mu - semi, mu + semi),
        "ic95_ni": ic_ni, "n_ni": n_ni,
    }

def avalia_dia(b: pd.DataFrame, dia: str) -> list[dict]:
    est = estados(b)
    add_bid, add_ask, can_bid, can_ask = filas(b)
    ts_ns = idx_ns(b)
    traj = {"ns": ts_ns, "mid": b["mid"].to_numpy(float)}

    rep_bid = soma_janela_anterior(add_bid, ts_ns, JANELA_LATCH_S) >= KADD_ADIC
    rep_ask = soma_janela_anterior(add_ask, ts_ns, JANELA_LATCH_S) >= KADD_ADIC
    canb = soma_janela_anterior(can_bid, ts_ns, JANELA_LATCH_S) >= KCANC_CAN
    cana = soma_janela_anterior(can_ask, ts_ns, JANELA_LATCH_S) >= KCANC_CAN

    hh = pd.DatetimeIndex(b.index).hour
    dentro = (hh >= HORA_INI) & (hh < HORA_FIM)
    idx_ts = pd.DatetimeIndex(b.index)
    t_first = idx_ts[0] + pd.Timedelta(minutes=WARMUP_MIN)
    t_last = idx_ts[-1] - pd.Timedelta(minutes=WARMUP_MIN)
    dentro = dentro & (idx_ts >= t_first) & (idx_ts <= t_last)

    linhas = []
    for alvo, favor_bid, dirn, nome in (
        (8, True, +1, "estado 8 LONG"),
        (0, False, -1, "estado 0 SHORT"),
    ):
        base = dentro & (est == alvo)
        rep_fav = rep_bid if favor_bid else rep_ask
        can_opp = cana if favor_bid else canb
        filtros = {
            "(a) todos": np.ones_like(base),
            "(b) favor repôs": rep_fav,
            "(c) rep+oposto canc": rep_fav & can_opp,
        }
        gap_ok = {h_s: sem_gap(b, np.arange(len(b)), h_s) for h_s in HORIZONTES_S}
        for h_s in HORIZONTES_S:
            for rot, mask in filtros.items():
                m = base & mask & gap_ok[h_s]
                n_estado = int(base.sum())
                n_fill = int((base & mask).sum())
                res = avalia_celula(traj, np.flatnonzero(m), h_s, dirn, gap_ok[h_s])
                linhas.append({
                    "dia": dia, "estado": nome, "recorte": rot, "h": h_s,
                    "n_estado": n_estado, "n_fill": n_fill, "taxa": 100.0 * n_fill / n_estado if n_estado else 0.0,
                    **res,
                })
    return linhas

def resumo_fila(b: pd.DataFrame, dia: str) -> None:
    est = estados(b)
    add_bid, add_ask, can_bid, can_ask = filas(b)
    ts_ns = idx_ns(b)
    dt = np.diff(ts_ns, prepend=ts_ns[0]) / 1e9
    ok = dt <= GAP_MAX_S
    print(f"\n  ── decomposição fila L1 — {dia} (contratos/segundo, média por estado) ──")
    print(f"  {'estado':>6}{'n':>8}{'q_bid':>8}{'q_ask':>8}"
          f"{'add_bid/s':>10}{'canc_bid/s':>11}{'add_ask/s':>10}{'canc_ask/s':>11}")
    print("  " + "-" * 72)
    qb = b["qbid0"].to_numpy(float)
    qa = b["qask0"].to_numpy(float)
    for e in (8, 0, 4, 2):
        m = (est == e) & ok
        if not m.any():
            continue
        tim = dt[m].sum()
        print(f"  {e:>6d}{m.sum():>8d}{np.mean(qb[m]):>8.0f}{np.mean(qa[m]):>8.0f}"
              f"{add_bid[m].sum()/tim:>10.1f}{can_bid[m].sum()/tim:>11.1f}"
              f"{add_ask[m].sum()/tim:>10.1f}{can_ask[m].sum()/tim:>11.1f}")

def por_hora(b: pd.DataFrame) -> None:
    est = estados(b)
    add_bid, add_ask, can_bid, can_ask = filas(b)
    ts_ns = idx_ns(b)
    rep_bid = soma_janela_anterior(add_bid, ts_ns, JANELA_LATCH_S) >= KADD_ADIC
    rep_ask = soma_janela_anterior(add_ask, ts_ns, JANELA_LATCH_S) >= KADD_ADIC
    canb = soma_janela_anterior(can_bid, ts_ns, JANELA_LATCH_S) >= KCANC_CAN
    cana = soma_janela_anterior(can_ask, ts_ns, JANELA_LATCH_S) >= KCANC_CAN
    mid = b["mid"].to_numpy(float)
    hh = pd.DatetimeIndex(b.index).hour
    t0 = pd.Timestamp(b.index[0]) + pd.Timedelta(minutes=WARMUP_MIN)
    dentro = (b.index >= t0) & (hh >= HORA_INI) & (hh < HORA_FIM)
    print(f"\n  ── (c) rep+oposto canc, h={H_PRINCIPAL}s, por hora ──")
    for alvo, rep_fav, can_opp, dirn, nome in (
        (8, rep_bid, cana, +1, "8 LONG"), (0, rep_ask, canb, -1, "0 SHORT")):
        idxs = np.flatnonzero(dentro & (est == alvo) & rep_fav & can_opp)
        if len(idxs) == 0:
            continue
        jj = np.minimum(np.searchsorted(ts_ns, ts_ns[idxs] + H_PRINCIPAL * 10**9,
                                        side="left"), len(ts_ns) - 1)
        ret = (mid[jj] - mid[idxs]) * dirn
        idx_ni = subamostra_nao_sobreposta(idxs, ts_ns, H_PRINCIPAL)
        jj_ni = np.minimum(np.searchsorted(ts_ns, ts_ns[idx_ni] + H_PRINCIPAL * 10**9,
                                           side="left"), len(ts_ns) - 1)
        ret_ni = (mid[jj_ni] - mid[idx_ni]) * dirn
        hrs = pd.DatetimeIndex(b.index[idxs]).hour
        hrs_ni = pd.DatetimeIndex(b.index[idx_ni]).hour
        linha = []
        for hr in range(HORA_INI, HORA_FIM):
            mm = hrs == hr
            mm_ni = hrs_ni == hr
            if mm.sum() == 0:
                continue
            media = ret[mm].mean()
            m_ni = ret_ni[mm_ni].mean() if mm_ni.sum() else float("nan")
            linha.append(f"{hr}h n={int(mm_ni.sum()):>3d} {media:+.1f}/{m_ni:+.1f}")
        print(f"  {nome}: " + " | ".join(linha))
    print("    (formato hora n_ni bruto_sobreposto/bruto_ni)")

def imprime_tabela(linhas: list[dict], dia: str) -> None:
    print(f"\n  ── {dia} ──")
    print(f"  {'estado / recorte':<28}{'h':>3}{'n_est':>7}{'n_fill':>7}{'taxa':>6}"
          f"{'bruto/op':>9}{'liquido':>8}{'mfe':>7}{'mae':>7}"
          f"{'  IC95 sobreposto':>19}{'  IC95 nao-sobrep':>20}")
    print("  " + "-" * 112)
    for l in linhas:
        ic = l["ic95"]
        ic_ni = l.get("ic95_ni", (float("nan"), float("nan")))
        ic_s = f"[{ic[0]:+.1f},{ic[1]:+.1f}]" if np.isfinite(ic[0]) else "    —    "
        icn_s = f"[{ic_ni[0]:+.1f},{ic_ni[1]:+.1f}]" if np.isfinite(ic_ni[0]) else "    —    "
        print(f"  {l['estado'] + ' ' + l['recorte']:<28}{l['h']:>3d}{l['n_estado']:>7d}"
              f"{l['n_fill']:>7d}{l['taxa']:>5.1f}%{l['bruto']:>+9.2f}{l['liq']:>+8.2f}"
              f"{l['mfe_med']:>+7.1f}{l['mae_med']:>+7.1f}{ic_s:>19}{icn_s:>20}")

def veredito(linhas: list[dict]) -> bool:
    print("\n" + "─" * 112)
    print(f"VEREDITO — célula (h={H_PRINCIPAL}s, n_ni ≥ {N_MIN}) supera 2,56 líquido com "
          "IC95 NÃO-SOBREPOSTO > 0?")
    print("─" * 112)
    ganha = False
    for l in linhas:
        if l["h"] != H_PRINCIPAL or l.get("n_ni", 0) < N_MIN:
            continue
        ok_liq = np.isfinite(l["liq"]) and l["liq"] > 0
        ic = l["ic95_ni"]
        ic_zero = np.isfinite(ic[0]) and ic[0] > 0
        if ok_liq and ic_zero:
            rot = "✓ supera"
        elif ok_liq:
            rot = "~ liq>0, IC cruza"
        else:
            rot = "✗ não paga"
        if ok_liq and ic_zero:
            ganha = True
        print(f"  {l['dia']} {l['estado']} {l['recorte']:<20} "
              f"n_ni={l['n_ni']:>5d} bruto {l['bruto']:+7.2f}  liq {l['liq']:+7.2f}  "
              f"IC_ni [{ic[0]:+.2f},{ic[1]:+.2f}]  {rot}")
    print("─" * 112)
    if ganha:
        msg = "HÁ célula com líquido > 0 e IC95 não-sobreposto > 0"
    else:
        msg = "NENHUMA célula supera 2,56 líquido com IC95 não-sobreposto > 0"
    print(f"CONCLUSÃO: {msg}")
    print("  Ressalva: uma célula isolada de 1 dia / poucas horas (n_ni pequeno) é")
    print("  candidata a ruído de subperíodo, não edge. Repetir com ≥6 dias.")
    return ganha

def _teste_sinal_short() -> None:
    ns = np.array([0, 1_000_000_000], dtype=np.int64)
    mid = np.array([100.00, 98.35])
    b = pd.DataFrame({"mid": mid}, index=pd.to_datetime(ns, utc=True))
    r = retorno(b, np.array([0]), 1, -1)
    assert np.isclose(r[0], +1.65), f"SHORT com queda 1,65 lê {r[0]}, esperado +1,65"
    mid = np.array([100.00, 101.65])
    b = pd.DataFrame({"mid": mid}, index=pd.to_datetime(ns, utc=True))
    r = retorno(b, np.array([0]), 1, -1)
    assert np.isclose(r[0], -1.65), f"SHORT com alta 1,65 lê {r[0]}, esperado -1,65"
    r = retorno(b, np.array([0]), 1, +1)
    assert np.isclose(r[0], +1.65), f"LONG com alta 1,65 lê {r[0]}, esperado +1,65"
    print("  [OK] teste do sinal do SHORT: queda +1,65 / alta −1,65 (2 valores sintéticos)")

def principal() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="2026-12-08",
                    help="dia (YYYY-MM-DD): 08/12 treino, 09/12 teste")
    ap.add_argument("--dias", default="",
                    help="dois dias separados por vírgula (treino,teste)")
    ap.add_argument("--corte", default="",
                    help="HH:MM — trunca o dia nesse horário (o banco do dia corrente "
                         "está AINDA SENDO COLETADO; sem corte, cada run vê um book "
                         "diferente e o número não reproduz)")
    args = ap.parse_args()
    dias = [d.strip() for d in (args.dias.split(",") if args.dias else [args.data]) if d.strip()]
    corte = args.corte.strip()

    print("=" * 108)
    print("QUEUE-REACTIVE — decomposição fila L1 e filtro de reposição, OOS")
    print(f"custo passivo {CUSTO_PASSIVO:.2f}  |  a mercado {CUSTO_MERCADO:.2f}  |  "
          f"horizonte principal {H_PRINCIPAL}s")
    print(f"bordas imbalance (08/12): {BORDAS_IMB.tolist()}  "
          f"latch: add≥{KADD_ADIC:.0f} & oposto canc≥{KCANC_CAN:.0f} em {JANELA_LATCH_S:.1f}s")
    print("=" * 108)
    _teste_sinal_short()
    todas: list[dict] = []
    for dia in dias:
        print(f"\ncarregando {dia} …", flush=True)
        ticks, book = carrega(dia)
        if ticks.empty or book.empty:
            print(f"  {dia}: sem dados"); continue
        b = serie_book(book)
        if corte:
            corte_ts = pd.Timestamp(f"{dia} {corte}", tz=b.index.tz)
            b = b[b.index < corte_ts]
            ticks = ticks[ticks["ts"] < corte_ts]
        print(f"  snapshots {len(b):,}  |  ticks {len(ticks):,}"
              + (f"  (corte {corte})" if corte else ""), flush=True)
        resumo_fila(b, dia)
        linhas = avalia_dia(b, dia)
        imprime_tabela(linhas, dia)
        por_hora(b)
        todas.extend(linhas)
    veredito(todas)
    return 0

if __name__ == "__main__":
    raise SystemExit(principal())
