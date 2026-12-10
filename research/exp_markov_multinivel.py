#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime
import math
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import psycopg  # noqa: E402

SIMB = "WINZ26"
BRT = datetime.timezone(datetime.timedelta(hours=-3))
TICK = 5.0

CUSTO = 2.56
NIVEIS = 5
W = np.array([1.0 / (k + 1) for k in range(NIVEIS)])
GAP_S = 3.0
HORIZONTES = (15, 30)
COOLDOWN_S = 180.0
DIA_TR_NOMINAL = "2026-12-08"
DIA_TE_NOMINAL = "2026-12-09"
Z_FILTRO = 2.0
N_MIN_ESTADO = 500
SEMENTE = 20261209
OFI_ZERO = 0.5

def _teste_short_e_ofi() -> None:
    mid_ent, mid_sai = 1000.0, 990.0
    assert mid_ent - mid_sai == 10.0, "convencao do short quebrada"
    assert -(mid_sai - mid_ent) == 10.0

    pb = np.array([1000.0, 995.0, 990.0, 985.0, 980.0])
    pa = np.array([1005.0, 1010.0, 1015.0, 1020.0, 1025.0])
    q0 = np.array([100.0, 50.0, 50.0, 50.0, 50.0])

    def _ofi(k_bid, d_bid, k_ask, d_ask):
        qb1, qa1 = q0.copy(), q0.copy()
        qb1[k_bid] += d_bid
        qa1[k_ask] += d_ask
        return ofi_ponderado(pb, pa, q0, q0,
                             np.vstack([pb, pb]), np.vstack([pa, pa]),
                             np.vstack([q0, qb1]), np.vstack([q0, qa1]))[1]

    assert abs(_ofi(0, 2.0, 0, 0.0) - 2.0 / 1e3) < 1e-15, _ofi(0, 2.0, 0, 0.0)
    assert abs(_ofi(0, 0.0, 0, -3.0) - 3.0 / 1e3) < 1e-15
    assert abs(_ofi(4, 2.0, 0, 0.0) - 2.0 / 5.0 / 1e3) < 1e-15
    assert abs(_ofi(2, 0.0, 2, 0.0)) < 1e-15
    ofi = ofi_ponderado(pb, pa, q0, q0, np.vstack([pb, pb]), np.vstack([pa, pa]),
                        np.vstack([q0, q0]), np.vstack([q0, q0]))
    assert ofi[0] == 0.0, "primeiro snapshot nao tem anterior"

    ofi2 = ofi_ponderado(pb, pa, q0, q0,
                         np.vstack([pb, np.array([995.0, 990.0, 985.0, 980.0, 975.0])]),
                         np.vstack([pa, pa]),
                         np.vstack([q0, np.array([0.0, 100.0, 100.0, 100.0, 100.0])]),
                         np.vstack([q0, q0]))[1]
    esperado2 = (W[0] * -100.0 + W[1] * -50.0 + (W[2:] * -50.0).sum()) / 1e3
    assert abs(ofi2 - esperado2) < 1e-15, (ofi2, esperado2)

    qb = np.array([[100.0, 80.0, 80.0, 80.0, 80.0]])
    qa = np.array([[100.0, 10.0, 10.0, 10.0, 10.0]])
    sk = skew_feita(qb, qa)[0]
    esperado = (320.0 - 40.0) / 560.0
    assert abs(sk - esperado) < 1e-15, (sk, esperado)
    assert 0 < sk < 1
    assert skew_feita(np.array([[300.0, 10.0, 10.0, 10.0, 10.0]]),
                      np.array([[100.0, 50.0, 50.0, 50.0, 50.0]]))[0] < 0
    assert skew_feita(np.array([[10.0, 0.0, 0.0, 0.0, 0.0]]),
                      np.array([[10.0, 0.0, 0.0, 0.0, 0.0]]))[0] == 0.0
    print("  testes sintéticos: OK (short=queda; OFI sinal/peso/consumo; "
          "skew exclui o topo do numerador)")

def _indice_ns(ts_serie: np.ndarray) -> pd.DatetimeIndex:
    ser = pd.Series(pd.DatetimeIndex(ts_serie))
    return pd.DatetimeIndex(ser.sort_values().unique()).as_unit("ns")

def carrega(cur, dia: str, niveis: int = NIVEIS):  # noqa: PLR0914
    cur.execute("""
        select ts, lado, nivel, preco, volume
        from book
        where symbol=%s and ts >= %s::date and ts < %s::date + interval '1 day'
          and ((lado = 2 and nivel >= 0 and nivel < %s)
               or (lado = 1 and nivel >= 10 and nivel < 10 + %s))
        order by ts
    """, (SIMB, dia, dia, niveis, niveis))
    df = pd.DataFrame(cur.fetchall(), columns=["ts", "lado", "nivel", "preco", "volume"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(BRT)
    ts = _indice_ns(df["ts"].to_numpy())
    tot = len(ts)
    idx = np.searchsorted(ts.asi8, pd.DatetimeIndex(df["ts"]).as_unit("ns").asi8)
    idx = np.clip(idx, 0, tot - 1)
    off = np.where(df["lado"].to_numpy() == 2, df["nivel"].to_numpy(),
                   df["nivel"].to_numpy() - 10)
    n = len(ts)
    pb = np.full((n, niveis), np.nan)
    pa = np.full((n, niveis), np.nan)
    qb = np.zeros((n, niveis))
    qa = np.zeros((n, niveis))
    eh_bid = df["lado"].to_numpy() == 2
    pb[idx[eh_bid], off[eh_bid]] = df["preco"].to_numpy()[eh_bid]
    qb[idx[eh_bid], off[eh_bid]] = df["volume"].to_numpy()[eh_bid]
    pa[idx[~eh_bid], off[~eh_bid]] = df["preco"].to_numpy()[~eh_bid]
    qa[idx[~eh_bid], off[~eh_bid]] = df["volume"].to_numpy()[~eh_bid]
    return ts, pb, pa, qb, qa

def carrega_ticks(cur, dia: str):
    cur.execute("""
        select ts, last,
               case when (flags_tick & 96) = 96 then 0
                    when (flags_tick & 32) > 0 then 1
                    when (flags_tick & 64) > 0 then -1
                    else 0 end
        from tick
        where symbol=%s and ts >= %s::date and ts < %s::date + interval '1 day'
          and last is not null and volume > 0 and flags_tick > 0
        order by ts, time_msc
    """, (SIMB, dia, dia))
    rows = cur.fetchall()
    t = _indice_ns(np.array([r[0] for r in rows])).asi8
    preco = np.array([float(r[1]) for r in rows])
    lado = np.array([int(r[2]) for r in rows])
    o = np.argsort(t, kind="stable")
    t, preco, lado = t[o], preco[o], lado[o]
    return t, preco, lado

def mid_de(pb: np.ndarray, pa: np.ndarray) -> np.ndarray:
    return (pb[:, 0] + pa[:, 0]) / 2.0

def ofi_ponderado(pb0, pa0, qb0, qa0, pb1, pa1, qb1, qa1) -> np.ndarray:
    dwb = np.where(pb1 > pb0, qb1, np.where(pb1 == pb0, qb1 - qb0, -qb0))
    dwa = np.where(pa1 > pa0, -qa0, np.where(pa1 == pa0, qa1 - qa0, qa1))
    return (dwb - dwa) @ W / 1e3

def skew_feita(qb: np.ndarray, qa: np.ndarray) -> np.ndarray:
    tot = qb.sum(axis=1) + qa.sum(axis=1)
    num = qb[:, 1:].sum(axis=1) - qa[:, 1:].sum(axis=1)
    return np.where(tot > 0, num / np.where(tot > 0, tot, 1.0), 0.0)

def imbalance_l1(qb: np.ndarray, qa: np.ndarray) -> np.ndarray:
    tot = qb[:, 0] + qa[:, 0]
    return np.where(tot > 0, qb[:, 0] / np.where(tot > 0, tot, 1.0), 0.5)

def spread_ticks(pb: np.ndarray, pa: np.ndarray) -> np.ndarray:
    return np.where(pa[:, 0] - pb[:, 0] <= TICK + 1e-9, 0, 1)

def faixas_imbalance(imb: np.ndarray, n_faixas: int = 4) -> np.ndarray:
    bordas = np.quantile(imb, np.linspace(0, 1, n_faixas + 1)[1:-1])
    return np.nextafter(bordas, np.inf)

def rotula(sel: dict, bordas, rot: int = 1) -> np.ndarray:
    faixa = np.searchsorted(bordas, sel["imb"], side="right")
    c2 = 2 * sel["sp"].astype(int)
    if rot == 1:
        v = (sel["skew"] > 0).astype(int)
        return faixa * 4 + c2 + v
    if rot == 2:
        return faixa * 2 + sel["sp"].astype(int)
    v = np.where(sel["ofi"] > OFI_ZERO, 2, np.where(sel["ofi"] < -OFI_ZERO, 0, 1))
    return faixa * 6 + c2 + v

ROTACOES = {1: 2, 2: 1, 3: 3}
NOME_ROT = {1: "A/N/E (skew)", 2: "mapa L1", 3: "ofi multinível"}

def _espelho(rot_cod: np.ndarray, rot: int) -> np.ndarray:
    nv = ROTACOES[rot]
    per = 2 * nv
    faixa = rot_cod // per
    resto = rot_cod % per
    return (3 - faixa) * per + resto

def _dm_dia(d: dict, h: int) -> np.ndarray:
    return media_delta(d["mid"], np.arange(d["n"]), h, d["gaps"], d["ts"].asi8)

def treina(d_tr: dict, h: int, rot: int = 1) -> dict:  # noqa: PLR0914
    bordas = faixas_imbalance(d_tr["imb"])
    cod = rotula(d_tr, bordas, rot)
    n_est = 4 * 2 * ROTACOES[rot]
    dm = _dm_dia(d_tr, h)
    delta = float(np.mean(dm[np.isfinite(dm)]))
    x = dm - delta
    media, lo, hi, n = {}, {}, {}, {}
    for e in range(n_est):
        m, l, u, k = estat_por_estado(cod, x, n_est)[e]
        media[e], lo[e], hi[e], n[e] = m, l, u, k
    esp = _espelho(cod, rot)
    media_sim = {}
    for e in range(n_est):
        a = x[cod == e]
        b = x[esp == e]
        v = np.concatenate([a[np.isfinite(a)], -b[np.isfinite(b)]])
        media_sim[e] = float(np.mean(v)) if len(v) else float("nan")
    return {"bordas": bordas, "rot": cod, "delta": delta, "media": media,
            "lo": lo, "hi": hi, "n": n, "media_sim": media_sim,
            "esp": esp, "n_valid": int(np.isfinite(dm).sum())}

def teste(d_te: dict, tr: dict, h: int, rot: int = 1) -> dict:
    cod = rotula(d_te, tr["bordas"], rot)
    dm = _dm_dia(d_te, h)
    est = estat_por_estado(cod, dm - tr["delta"], 4 * 2 * ROTACOES[rot])
    return {"rot": cod, "dm": dm, "delta": tr["delta"], "est": est}

def kwargs_do_dia(cur, dia: str) -> dict:
    ts, pb, pa, qb, qa = carrega(cur, dia)
    dt = np.diff(ts.asi8) / 1e9
    g = np.zeros(len(ts))
    g[1:] = dt
    gaps = g > GAP_S
    mid = mid_de(pb, pa)
    ofi = np.zeros(len(ts))
    ofi[1:] = ofi_ponderado(pb[:-1], pa[:-1], qb[:-1], qa[:-1],
                            pb[1:], pa[1:], qb[1:], qa[1:])
    ofi[gaps] = 0.0
    return {"ts": ts, "mid": mid, "ofi": ofi, "gaps": gaps,
            "imb": imbalance_l1(qb, qa), "sp": spread_ticks(pb, pa),
            "skew": skew_feita(qb, qa), "n": len(ts)}

def media_delta(mid: np.ndarray, idx: np.ndarray, h_s: float, gaps: np.ndarray,
                ts_ns: np.ndarray) -> np.ndarray:
    alvo = ts_ns[idx] + int(h_s * 1e9)
    j = np.searchsorted(ts_ns, alvo, side="left")
    j = np.clip(j, 0, len(ts_ns) - 1)
    cruza = np.zeros(len(idx), dtype=bool)
    pref = np.concatenate([[0], np.cumsum(gaps)])
    cruza = (pref[j + 1] - pref[idx]) > 0
    out = mid[j] - mid[idx]
    out[cruza] = np.nan
    return out

def ic95(x: np.ndarray) -> tuple[float, float, float]:
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return float("nan"), float("nan"), float("nan")
    m = float(np.mean(x))
    s = float(np.std(x, ddof=1) / math.sqrt(len(x)))
    return m, m - 1.96 * s, m + 1.96 * s

def estat_por_estado(rot: np.ndarray, delta: np.ndarray, n_est: int) -> dict:
    out = {}
    for e in range(n_est):
        x = delta[rot == e]
        x = x[np.isfinite(x)]
        out[e] = ic95(x) + (len(x),)
    return out

def print_tabela(tr: dict, te: dict, h: int) -> None:
    n_est = 4 * 2 * 2
    print()
    print(f"  TABELA DE ESTADOS — horizonte {h} s  (Δ treino SIMETRIZADO | teste OOS)")
    print("  " + "-" * 96)
    print(f"  {'est':>4s} {'faixa':>5s} {'sp':>2s} {'skew':>4s} | "
          f"{'n_tr':>7s} {'D_tr':>7s} | {'n_te':>6s} {'D_te':>7s} "
          f"{'IC95_te':>15s} | {'bruto_D':>8s} {'t':>6s}")
    print("  " + "-" * 96)
    rows = {r[0]: r for r in _linhas(tr, te, n_est)}
    for e in range(n_est):
        f, resto = e // 4, e % 4
        sp, sk = resto // 2, resto % 2
        ntr = int(tr["n"][e] + tr["n"][int(tr["esp"][e])])
        mte, tlo, thi, nte = te["est"][e]
        mte, tlo, thi = mte + te["delta"], tlo + te["delta"], thi + te["delta"]
        r = rows.get(e)
        bruto = f"{r[3]:+8.2f} {r[5]:+6.2f}" if r else f"{'-':>8s} {'-':>6s}"
        print(f"  {e:>4d} {f:>5d} {sp:>2d} {'+' if sk else '-':>4s} | "
              f"{ntr:>7d} {tr['media_sim'][e]:+7.2f} | {nte:>6d} {mte:+7.2f} "
              f"[{tlo:+5.1f},{thi:+6.1f}] | {bruto}")
    print("  " + "-" * 96)
    print("  bruto_D = Δ_te na DIREÇÃO escolhida no TREINO (lado congelado); "
          "Δ_te já vem COM o delta de centragem do treino.")

def _divergencia_espelho(tr: dict, te: dict, n_est: int) -> None:
    div = [abs(tr["media_sim"][e] - tr["media_sim"][tr["esp"][e]])
           for e in range(n_est // 2)
           if np.isfinite(tr["media_sim"][e])
           and np.isfinite(tr["media_sim"][tr["esp"][e]])]
    print(f"  treino: discrepância |Δ_sim(e) - Δ_sim(esp(e))| p50 = "
          f"{np.median(div):.2f} pts")
    pares = [(te["est"][e][0], te["est"][tr["esp"][e]][0]) for e in range(n_est)]
    a = [x for x, y in pares if np.isfinite(x) and np.isfinite(y)]
    b = [y for x, y in pares if np.isfinite(x) and np.isfinite(y)]
    if len(a) > 2:
        corr = float(np.corrcoef(a, b)[0, 1])
        print(f"  teste : corr(Δ_e, Δ_esp_e) = {corr:+.2f}  "
              f"(< 0 = simetria respeitada OOS; > 0 = o 'efeito' é drift)")

def _lado_do_treino(msim: float) -> int:
    return 0 if not np.isfinite(msim) else (1 if msim > 0 else -1)

def _linhas(tr: dict, te: dict, n_est: int) -> list:
    out = []
    for e in range(n_est):
        lado = _lado_do_treino(tr["media_sim"][e])
        if not lado:
            continue
        m, lo, hi, n = te["est"][e]
        if n < 2:
            continue
        bruto = (m + te["delta"]) * lado
        se = (hi - lo) / (2 * 1.96) if np.isfinite(lo) else float("nan")
        t = bruto / se if se > 0 else float("nan")
        out.append((e, lado, n, bruto, bruto - CUSTO, t))
    return out

def lista_bruta(tr: dict, te: dict, n_est: int) -> list:
    return [r for r in _linhas(tr, te, n_est) if r[3] > CUSTO and r[5] >= Z_FILTRO]

def veredito_conjunto(trs: dict, tes: dict) -> None:
    print()
    print("=" * 100)
    hs = sorted(tes)
    print(f"VEREDITO FINAL — estado por estado, bruto OOS nos horizontes {hs} "
          f"(lado do treino)")
    print("=" * 100)
    print(f"  {'est':>4s} {'lado':>5s} {'n15':>6s} {'br15':>7s} {'t15':>6s} "
          f"{'n30':>6s} {'br30':>7s} {'t30':>6s}  pagam")
    ambos = []
    POR_H = {h: {r[0]: r for r in _linhas(trs[1], tes[h][1], 16)} for h in hs}
    for e in range(16):
        lado = _lado_do_treino(trs[1]["media_sim"][e])
        if not lado:
            continue
        r15, r30 = POR_H[hs[0]][e], POR_H[hs[-1]][e]
        ok = all(POR_H[h][e][4] > 0 for h in hs)
        if ok:
            ambos.append(e)
        print(f"  {e:>4d} {'LONG' if lado > 0 else 'SHORT':>5s} "
              f"{r15[2]:>6d} {r15[3]:+7.2f} {r15[5]:+6.2f} "
              f"{r30[2]:>6d} {r30[3]:+7.2f} {r30[5]:+6.2f}  "
              f"{'SIM' if ok else 'nao'}")
    print(f"  -> {len(ambos)} de 16 estados pagam 2,56 BRUTOS em TODOS os "
          f"horizontes {hs}.")
    for e in ambos:
        lado = _lado_do_treino(trs[1]["media_sim"][e])
        print(f"     est{e} {'LONG' if lado > 0 else 'SHORT'}: " +
              "  ".join(f"{h}s {POR_H[h][e][3]:+.2f} (t {POR_H[h][e][5]:+.1f}, "
                        f"n={POR_H[h][e][2]}, liq {POR_H[h][e][4]:+.2f})" for h in hs))

def veredito(tr: dict, te: dict, n_est: int) -> None:
    print()
    print("=" * 100)
    print("VEREDITO — quantos estados (A/N/E) pagam 2,56 pts BRUTOS fora da amostra")
    print("=" * 100)
    rows = _linhas(tr, te, n_est)
    print(f"  {'est':>4s} {'lado':>5s} {'n_oos':>6s} {'bruto':>7s} {'liquido':>8s} "
          f"{'t':>6s} {'paga?':>6s}")
    pagam = [r for r in rows if r[4] > 0]
    for e, lado, n, bruto, liq, t in rows:
        print(f"  {e:>4d} {'LONG' if lado > 0 else 'SHORT':>5s} {n:>6d} "
              f"{bruto:+7.2f} {liq:+8.2f} {t:+6.2f} {'SIM' if liq > 0 else 'nao':>6s}")
    print(f"  -> {len(pagam)} de {len(rows)} estados vivos com bruto > 2,56 no OOS.")
    for e, lado, n, bruto, liq, t in pagam:
        marca = "" if abs(t) >= Z_FILTRO else "  (|t|<2: não se distingue de zero)"
        print(f"     est{e} ({'LONG' if lado > 0 else 'SHORT'}) n={n} "
              f"bruto {bruto:+.2f} t={t:+.2f}{marca}")
    sig = [r for r in pagam if abs(r[5]) >= Z_FILTRO]
    print(f"  -> dos {len(pagam)}, {len(sig)} têm |t| >= {Z_FILTRO:.0f} em "
          f"{'ambos os horizontes' if len({r[0] for r in sig}) == len(sig) else 'pelo menos um horizonte'}: "
          f"{sorted({r[0] for r in sig})}")

def veredito_variantes(h: int, trs: dict, tes: dict) -> None:
    print()
    print(f"  VEREDITO por critério — horizonte {h} s")
    print(f"  {'família':>11s}   {'nominal':>10s} {'t>=2':>10s} {'t>=2 1lado':>10s}"
          f"   ids (nominal)")
    for fam, key, nv in (("A / N / E", 1, 2), ("mapa L1", 2, 1), ("ofi", 3, 3)):
        rows = _linhas(trs[key], tes[key], 4 * 2 * nv)

        def _n(crit):
            return sum(1 for r in rows
                       if r[3] > CUSTO
                       and (crit == "nominal" or r[5] >= Z_FILTRO)
                       and (crit != "1lado" or r[1] > 0))
        nom = [r[0] for r in rows if r[3] > CUSTO]
        c1 = f"{_n('nominal')}/{len(rows)}"
        c2 = f"{_n('t>=2')}/{len(rows)}"
        c3 = f"{_n('1lado')}/{len(rows)}"
        print(f"  {fam:>11s}   {c1:>10s} {c2:>10s} {c3:>10s}   {nom}")

def simula(d_te: dict, rot_cod: np.ndarray, entradas: dict, h: int,
           cooldown_s: float = COOLDOWN_S) -> list:
    ts_ns = d_te["ts"].asi8
    mid = d_te["mid"]
    pref = np.concatenate([[0], np.cumsum(d_te["gaps"])])
    n = len(ts_ns)
    trades = []
    ocupado = -1
    for i in range(n):
        if i <= ocupado:
            continue
        e = int(rot_cod[i])
        d = entradas.get(e, 0)
        if d == 0:
            continue
        j = int(np.searchsorted(ts_ns, ts_ns[i] + int(h * 1e9), side="left"))
        if j >= n or (pref[j + 1] - pref[i]) > 0:
            continue
        p0 = float(mid[i])
        caminho = (mid[i:j + 1] - p0) * d
        bruto = float(caminho[-1])
        trades.append({"ts": ts_ns[i], "lado": d, "bruto": bruto,
                       "mfe": float(caminho.max()), "mae": float(caminho.min())})
        ocupado = int(np.searchsorted(ts_ns, ts_ns[i] + int(cooldown_s * 1e9),
                                      side="right")) - 1
    return trades

def resumo_trades(trades: list) -> dict:
    if not trades:
        return {"n": 0}
    br = np.array([t["bruto"] for t in trades])
    mfe = np.array([t["mfe"] for t in trades])
    mae = np.array([t["mae"] for t in trades])
    liq = br - CUSTO
    return {"n": len(br), "pagam_bruto": float(np.mean(br > CUSTO)) * 100,
            "bruto": float(br.mean()),
            "ep": float(br.std(ddof=1) / math.sqrt(len(br))),
            "liq_total": float(liq.sum()), "liq_op": float(liq.mean()),
            "mfe": float(np.median(mfe)), "mae": float(np.median(mae)),
            "mae_p05": float(np.percentile(mae, 5))}

def entrada_multipla(tr: dict, n_est: int, t_min: float) -> dict:
    out = {}
    for e in range(n_est):
        lado = _lado_do_treino(tr["media_sim"][e])
        if not lado:
            continue
        m = tr["media_sim"][e] * lado
        lo, hi, n = tr["lo"][e], tr["hi"][e], tr["n"][e]
        se = (hi - lo) / (2 * 1.96) if np.isfinite(lo) else float("nan")
        t = m / se if se > 0 else 0.0
        if m > CUSTO and t >= t_min and n >= N_MIN_ESTADO:
            out[e] = lado
    return out

def imprime_simulacao(d_tr: dict, d_te: dict, tr: dict, h: int, n_est: int) -> None:
    print()
    print(f"  SIMULAÇÃO uma_posicao_por_vez, cooldown {COOLDOWN_S:.0f}s, saída no "
          f"horizonte fixo {h}s, entrada e saída no mid (MFE/MAE na janela)")
    rot_te = tr["rot"]
    for nome, t_min in (("efeito", 0.0), ("efeito+t>=2", Z_FILTRO)):
        conj = entrada_multipla(tr, n_est, t_min)
        print(f"    [seleção {nome}] {len(conj)} estados: " +
              (", ".join(f"est{e}={'L' if d > 0 else 'S'}" for e, d in conj.items())
               if conj else "— nenhum"))
        for fase, d, rot_cod in (("treino", d_tr, tr["rot"]),
                                 ("teste (OOS)", d_te, rot_te)):
            r = resumo_trades(simula(d, rot_cod, conj, h))
            if r["n"] == 0:
                print(f"      {fase:>11s}: nenhum trade")
                continue
            print(f"      {fase:>11s}: n={r['n']:>4d}  bruto/op {r['bruto']:+6.2f} "
                  f"±{1.96 * r['ep']:.2f}  liq/op {r['liq_op']:+6.2f}  "
                  f"liq total {r['liq_total']:+8.1f}  pagam_bruto {r['pagam_bruto']:.0f}%  "
                  f"mfe_p50 {r['mfe']:+.0f}  mae_p50 {r['mae']:+.0f}  "
                  f"mae_p05 {r['mae_p05']:+.0f}")

def _drift(cur, dia: str) -> None:
    ts, pb, pa, _qb, _qa = carrega(cur, dia)
    mid = mid_de(pb, pa)
    lo, hi = float(np.nanmin(mid)), float(np.nanmax(mid))
    ini, fim = float(mid[0]), float(mid[-1])
    print(f"  drift {dia}: open {ini:.0f}  close {fim:.0f}  "
          f"({fim - ini:+.0f} pts)  faixa {lo:.0f}..{hi:.0f} = {hi - lo:.0f} pts")

def _conferencia_tick(cur, dia: str, d_do_dia: dict) -> None:
    t, preco, _lado = carrega_ticks(cur, dia)
    ts = d_do_dia["ts"].asi8
    i = np.searchsorted(ts, t, side="right") - 1
    ok = i >= 0
    j = np.clip(i, 0, len(ts) - 1)
    mid = d_do_dia["mid"]
    dentro = np.abs(preco - mid[j]) <= TICK
    frac = 100 * float(np.mean(dentro[ok]))
    med = float(np.median(np.abs(preco[ok] - mid[j][ok])))
    print(f"  conferência book x tick {dia}: {int(ok.sum()):,} ticks, "
          f"{frac:.1f}% com |last - mid| <= 1 tick  (mediana {med:.1f} pts)")

def principal() -> int:  # noqa: PLR0915
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", required=True,
                    help=f"dia de TREINO (YYYY-MM-DD, nominal {DIA_TR_NOMINAL}); "
                         f"teste = {DIA_TE_NOMINAL}")
    ap.add_argument("--horizontes", default=",".join(str(h) for h in HORIZONTES))
    args = ap.parse_args()
    hs = [int(x) for x in args.horizontes.split(",")]
    print("=" * 100)
    print(f"MARKOV MULTINÍVEL — treino {args.data} -> teste {DIA_TE_NOMINAL}")
    print(f"custo {CUSTO:.2f} pts (emol+registro, corretagem zero) | "
          f"OFI L1..L5 w=1/(k+1) | skew = L2..5 (topo fora do numerador)")
    print("=" * 100)
    _teste_short_e_ofi()

    con = psycopg.connect(os.environ["DSN"])
    cur = con.cursor()
    print(f"\ncarregando treino {args.data}…", flush=True)
    d_tr = kwargs_do_dia(cur, args.data)
    print(f"  {d_tr['n']:,} snapshots, {int(d_tr['gaps'].sum())} buracos > "
          f"{GAP_S:.0f}s", flush=True)
    print(f"carregando teste {DIA_TE_NOMINAL}…", flush=True)
    d_te = kwargs_do_dia(cur, DIA_TE_NOMINAL)
    print(f"  {d_te['n']:,} snapshots, {int(d_te['gaps'].sum())} buracos > "
          f"{GAP_S:.0f}s", flush=True)
    _drift(cur, args.data)
    _drift(cur, DIA_TE_NOMINAL)
    _conferencia_tick(cur, args.data, d_tr)
    _conferencia_tick(cur, DIA_TE_NOMINAL, d_te)
    cur.close()
    con.close()

    tes: dict = {}
    for h in hs:
        print()
        print("=" * 100)
        print(f"HORIZONTE {h} s")
        print("=" * 100)
        trs = {k: treina(d_tr, h, k) for k in (1, 2, 3)}
        tes[h] = {k: teste(d_te, trs[k], h, k) for k in (1, 2, 3)}
        tr1, te1 = trs[1], tes[h][1]
        print(f"  bordas de imbalance (quantis do TREINO): "
              f"{[round(float(b), 4) for b in tr1['bordas']]}")
        print(f"  delta de centragem (média do TREINO em {h}s): {tr1['delta']:+.3f} pts")
        _divergencia_espelho(tr1, te1, 16)
        print_tabela(tr1, te1, h)
        cand = lista_bruta(tr1, te1, 16)
        print()
        print(f"  ESTADOS A/N/E QUE SUPERAM {CUSTO:.2f} BRUTO E |t| >= "
              f"{Z_FILTRO:.0f} (OOS): {len(cand)}")
        for c in cand:
            e = c[0]
            m, lo, hi, n = te1["est"][e]
            print(f"    est{e:>2d} {'LONG' if c[1] > 0 else 'SHORT':>5s}  "
                  f"OOS bruto {c[3]:+.2f}  liq {c[4]:+.2f}  n={n}  "
                  f"IC95 [{(lo + te1['delta']):+.1f},{(hi + te1['delta']):+.1f}]  "
                  f"t={c[5]:+.2f}  Δ_tr_sim={tr1['media_sim'][e]:+.2f}")
        imprime_simulacao(d_tr, d_te, tr1, h, 16)
        veredito_variantes(h, trs, tes[h])

    veredito_conjunto(trs, tes)
    print()
    print("=" * 100)
    return 0

if __name__ == "__main__":
    raise SystemExit(principal())

