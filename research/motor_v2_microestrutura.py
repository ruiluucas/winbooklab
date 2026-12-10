#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import psycopg

DSN = os.getenv("WBL_RESEARCH_DSN") or \
    "postgresql://postgres:wbl_local_570402@127.0.0.1:5435/mercado"
SIMB = "WINZ26"
BRT = timezone(timedelta(hours=-3))
from winbookcore.dominio.parametros import CUSTO  # noqa: E402
TICK = 5.0

BURACOS = {
    "2026-11-24": ("09:47", "10:31"),
    "2026-11-26": ("09:27", "09:35"),
}

JANELA_AGRESSAO_S = 2.0
JANELA_Z_S = 15 * 60
Z_ALTO = 2.0
IMPACTO_BAIXO_PCT = 35
IMPACTO_ALTO_PCT = 70
RELOAD_POSITIVO = 0.0
DESACELERA = 0.5

TOL_ESTRUTURA = 50.0

COOLDOWN_FAIXA = 35.0
COOLDOWN_S = 180.0
COOLDOWN_AFROUXA = 50.0

ALVO_PTS = 50.0
STOP_TECNICO = 25.0
HORIZONTE_S = 240
N_CONTROLE = 30
SEMENTE = 20261126

def conecta():
    return psycopg.connect(DSN)

def carrega_ticks(cur, dia: str) -> pd.DataFrame:
    cur.execute("""
        select ts, last, volume,
               case when (flags_tick & 96) = 96 then 0
                    when (flags_tick & 32) > 0 then 1
                    when (flags_tick & 64) > 0 then -1
                    else 0 end lado
        from tick
        where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day' and last is not null and volume > 0
        order by ts, time_msc
    """, (SIMB, dia, dia))
    df = pd.DataFrame(cur.fetchall(), columns=["ts", "last", "volume", "lado"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(BRT)
    return df

def carrega_book(cur, dia: str) -> pd.DataFrame:
    cur.execute("""
        select ts, lado, nivel, preco, volume
        from book where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day'
          and ((lado = 2 and nivel between 0 and 9)
               or (lado = 1 and nivel between 10 and 19))
        order by ts
    """, (SIMB, dia, dia))
    df = pd.DataFrame(cur.fetchall(),
                      columns=["ts", "lado", "nivel", "preco", "volume"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(BRT)
    df["volume"] = df["volume"].astype(float)
    return df

def recorta_buraco(df: pd.DataFrame, dia: str) -> pd.DataFrame:
    if dia not in BURACOS:
        return df
    h0, h1 = BURACOS[dia]
    ini = pd.Timestamp(f"{dia} {h0}", tz=BRT)
    fim = pd.Timestamp(f"{dia} {h1}", tz=BRT)
    return df[~((df["ts"] >= ini) & (df["ts"] < fim)).to_numpy()]

def monta_sensores(ticks: pd.DataFrame, book_pivot: pd.DataFrame) -> pd.DataFrame:
    b = book_pivot.sort_index()

    b["bid"] = b["bid0"]
    b["ask"] = b["ask0"]
    b["mid"] = (b["bid"] + b["ask"]) / 2.0
    b["spread"] = b["ask"] - b["bid"]

    dpb, dpa = b["bid"].diff(), b["ask"].diff()
    dqb, dqa = b["qbid0"].diff(), b["qask0"].diff()
    qb1, qa1 = b["qbid0"].shift(1), b["qask0"].shift(1)
    dwb = np.where(dpb > 0, b["qbid0"], np.where(dpb == 0, dqb, -qb1))
    dwa = np.where(dpa > 0, -qa1, np.where(dpa == 0, dqa, b["qask0"]))
    ofi = pd.Series(dwb - dwa, index=b.index)
    prof = ((b["qbid0"] + b["qask0"]) / 2.0).replace(0, np.nan)
    b["ofi_norm"] = (ofi / prof).replace([np.inf, -np.inf], np.nan)

    tot0 = (b["qbid0"] + b["qask0"]).replace(0, np.nan)
    imb = b["qbid0"] / tot0
    micro = imb * b["ask"] + (1 - imb) * b["bid"]
    b["delta_microprice"] = micro - b["mid"]

    t = ticks.set_index("ts")
    comp = t.loc[t["lado"] > 0, "volume"].resample("1s").sum()
    vend = t.loc[t["lado"] < 0, "volume"].resample("1s").sum()
    idx_seg = b.index.floor("s")
    b["vol_compra"] = pd.Series(comp.reindex(idx_seg).to_numpy(),
                                index=b.index).fillna(0.0)
    b["vol_venda"] = pd.Series(vend.reindex(idx_seg).to_numpy(),
                               index=b.index).fillna(0.0)
    b["vol_agressor"] = b["vol_compra"] + b["vol_venda"]

    w = int(JANELA_AGRESSAO_S)
    b["agr_2s_c"] = b["vol_compra"].rolling(w, min_periods=1).sum()
    b["agr_2s_v"] = b["vol_venda"].rolling(w, min_periods=1).sum()
    b["agr_2s"] = b["agr_2s_c"] + b["agr_2s_v"]

    n = int(JANELA_Z_S)
    med = b["agr_2s"].rolling(n, min_periods=60).median()
    desvio = (b["agr_2s"] - med).abs()
    mad = desvio.rolling(n, min_periods=60).median()
    b["z_agressao"] = ((b["agr_2s"] - med) / (1.4826 * mad.replace(0, np.nan)))

    dp = b["mid"].diff().abs()
    dp_jan = dp.rolling(w, min_periods=1).sum()
    agr = b["agr_2s"].replace(0, np.nan)
    b["impacto_preco"] = ((dp_jan / agr) * 100.0).fillna(0.0)

    dq_ask = (b[["qask0", "qask1", "qask2"]].sum(axis=1)).diff()
    dq_bid = (b[["qbid0", "qbid1", "qbid2"]].sum(axis=1)).diff()
    b["reload_ask"] = (dq_ask + b["vol_compra"]).fillna(0.0)
    b["reload_bid"] = (dq_bid + b["vol_venda"]).fillna(0.0)

    tp = (ticks["last"] * ticks["volume"]).cumsum()
    vv = ticks["volume"].cumsum()
    vwap = (tp / vv).to_numpy()
    vw = pd.Series(vwap, index=ticks["ts"])
    vw.index = vw.index.floor("s")
    vw = vw[~vw.index.duplicated(keep="last")]
    b["vwap"] = vw.reindex(b.index.floor("s")).to_numpy()

    return b[["mid", "bid", "ask", "spread", "ofi_norm", "delta_microprice",
              "vol_compra", "vol_venda", "agr_2s", "agr_2s_c", "agr_2s_v",
              "z_agressao", "impacto_preco", "reload_ask", "reload_bid",
              "qbid0", "qask0", "vwap"]]

def pivot_book(book: pd.DataFrame) -> pd.DataFrame:
    b = book.copy()
    b["n"] = np.where(b["lado"] == 2, b["nivel"], b["nivel"] - 10)
    b = b[b["n"] <= 2]
    preco = b.pivot_table(index="ts", columns=["lado", "n"], values="preco",
                          aggfunc="max")
    vol = b.pivot_table(index="ts", columns=["lado", "n"], values="volume",
                        aggfunc="sum")
    out = pd.DataFrame(index=preco.index)
    for k in range(3):
        out[f"bid{k}"] = preco.get((2, k))
        out[f"qbid{k}"] = vol.get((2, k), 0.0)
        out[f"ask{k}"] = preco.get((1, k))
        out[f"qask{k}"] = vol.get((1, k), 0.0)
    out = out.dropna(subset=["bid0", "ask0"]).sort_index()
    out = out[out["ask0"] > out["bid0"]]
    return out.fillna(0.0)

def estruturas(ticks: pd.DataFrame):
    preco = np.round(ticks["last"].to_numpy() / TICK) * TICK
    h = pd.Series(ticks["volume"].to_numpy()).groupby(preco).sum().sort_index()
    idx = list(h.index)
    poc_i = int(np.argmax(h.to_numpy()))
    alvo = 0.70 * h.sum()
    lo = hi = poc_i
    acum = float(h.iloc[poc_i])
    while acum < alvo and (lo > 0 or hi < len(idx) - 1):
        ab = float(h.iloc[lo - 1]) if lo > 0 else -1.0
        ac = float(h.iloc[hi + 1]) if hi < len(idx) - 1 else -1.0
        if ac >= ab:
            hi += 1
            acum += ac
        else:
            lo -= 1
            acum += ab
    return float(idx[poc_i]), float(idx[hi]), float(idx[lo])

def _value_area(h: dict[float, float]) -> tuple[float, float, float] | None:
    if not h:
        return None
    idx = sorted(h)
    vols = [h[p] for p in idx]
    poc_i = int(np.argmax(vols))
    alvo = 0.70 * sum(vols)
    lo = hi = poc_i
    acum = vols[poc_i]
    while acum < alvo and (lo > 0 or hi < len(idx) - 1):
        ab = vols[lo - 1] if lo > 0 else -1.0
        ac = vols[hi + 1] if hi < len(idx) - 1 else -1.0
        if ac >= ab:
            hi += 1
            acum += ac
        else:
            lo -= 1
            acum += ab
    return float(idx[poc_i]), float(idx[hi]), float(idx[lo])

def estruturas_progressivas(ticks: pd.DataFrame):
    preco = np.round(ticks["last"].to_numpy() / TICK) * TICK
    vol = ticks["volume"].to_numpy()

    hist: dict[float, float] = {}
    pocs = np.empty(len(preco), dtype=float)
    vahs = np.empty(len(preco), dtype=float)
    vals = np.empty(len(preco), dtype=float)

    for i in range(len(preco)):
        p = float(preco[i])
        hist[p] = hist.get(p, 0.0) + float(vol[i])
        r = _value_area(hist)
        pocs[i], vahs[i], vals[i] = r if r is not None else (np.nan,) * 3

    idx = ticks.index
    return (pd.Series(pocs, index=idx), pd.Series(vahs, index=idx),
            pd.Series(vals, index=idx))

def percentil_progressivo(serie: pd.Series, pct: float,
                          min_obs: int = 300) -> pd.Series:
    v = serie.replace([np.inf, -np.inf], np.nan).to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    vivos: list[float] = []
    for i, x in enumerate(v):
        if np.isfinite(x) and x > 0:
            vivos.append(float(x))
        if len(vivos) >= min_obs:
            out[i] = float(np.percentile(vivos, pct))
    return pd.Series(out, index=serie.index)

def gatilho_absorcao(s: pd.DataFrame, poc, vah, val, lim_imp_baixo):
    def _no_instante(x, i):
        if hasattr(x, "iloc") and len(getattr(x, "values", ())) == len(s):
            return float(x.iloc[i])
        return float(x)

    ev = []
    armado_c = armado_v = None
    for i in range(len(s)):
        r = s.iloc[i]
        if not np.isfinite(r["z_agressao"]):
            continue
        _poc, _vah, _val = _no_instante(poc, i), _no_instante(vah, i), _no_instante(val, i)
        if not (np.isfinite(_poc) and np.isfinite(_vah) and np.isfinite(_val)):
            continue
        perto = min(abs(r["mid"] - _vah), abs(r["mid"] - _val),
                    abs(r["mid"] - _poc)) <= TOL_ESTRUTURA
        if not perto:
            armado_c = armado_v = None
            continue
        z_alto = r["z_agressao"] >= Z_ALTO
        _lim_b = _no_instante(lim_imp_baixo, i)
        imp_baixo = np.isfinite(_lim_b) and r["impacto_preco"] <= _lim_b

        if z_alto and imp_baixo and r["agr_2s_c"] > r["agr_2s_v"] \
                and r["reload_ask"] > RELOAD_POSITIVO:
            if armado_c is None:
                armado_c = (i, r["agr_2s_c"])
        if z_alto and imp_baixo and r["agr_2s_v"] > r["agr_2s_c"] \
                and r["reload_bid"] > RELOAD_POSITIVO:
            if armado_v is None:
                armado_v = (i, r["agr_2s_v"])

        if armado_c is not None:
            i0, pico = armado_c
            if r["agr_2s_c"] <= DESACELERA * pico and r["delta_microprice"] < 0:
                ev.append({"ts": s.index[i], "lado": 1, "mid": r["mid"],
                           "gatilho": "absorcao", "i": i})
                armado_c = None
        if armado_v is not None:
            i0, pico = armado_v
            if r["agr_2s_v"] <= DESACELERA * pico and r["delta_microprice"] > 0:
                ev.append({"ts": s.index[i], "lado": -1, "mid": r["mid"],
                           "gatilho": "absorcao", "i": i})
                armado_v = None
    return ev

def gatilho_sweep(s: pd.DataFrame, poc, vah, val, lim_imp_alto):
    def _no_instante(x, i):
        if hasattr(x, "iloc") and len(getattr(x, "values", ())) == len(s):
            return float(x.iloc[i])
        return float(x)

    ev = []
    fora_desde = None
    for i in range(len(s)):
        r = s.iloc[i]
        mid = r["mid"]
        _vah, _val = _no_instante(vah, i), _no_instante(val, i)
        if not (np.isfinite(_vah) and np.isfinite(_val)):
            continue
        _lim_a = _no_instante(lim_imp_alto, i)
        imp_alto = np.isfinite(_lim_a) and r["impacto_preco"] >= _lim_a
        if fora_desde is None:
            if mid > _vah and imp_alto:
                fora_desde = (i, 1, mid)
            elif mid < _val and imp_alto:
                fora_desde = (i, -1, mid)
        else:
            i0, lado, p0 = fora_desde
            if (lado == 1 and mid <= _vah) or (lado == -1 and mid >= _val):
                ev.append({"ts": s.index[i], "lado": -lado, "mid": mid,
                           "gatilho": "sweep", "i": i})
                fora_desde = None
            elif (s.index[i] - s.index[i0]).total_seconds() > 600:
                fora_desde = None
    return ev

def gatilho_exaustao(s: pd.DataFrame):
    ev = []
    armado = None
    for i in range(6, len(s)):
        r = s.iloc[i]
        if not np.isfinite(r["z_agressao"]):
            continue
        if r["agr_2s_c"] < DESACELERA * s["agr_2s_c"].iloc[max(0, i - 5):i].max():
            if armado is None:
                armado = (i, 1, r["qbid0"])
        elif r["agr_2s_v"] < DESACELERA * s["agr_2s_v"].iloc[max(0, i - 5):i].max():
            if armado is None:
                armado = (i, -1, r["qask0"])
        if armado is not None:
            i0, lado, q0 = armado
            fila = r["qask0"] if lado == -1 else r["qbid0"]
            contra = r["agr_2s_v"] > r["agr_2s_c"] if lado == -1 \
                else r["agr_2s_c"] > r["agr_2s_v"]
            if fila > q0 and contra:
                ev.append({"ts": s.index[i], "lado": lado, "mid": r["mid"],
                           "gatilho": "exaustao", "i": i})
                armado = None
            elif (s.index[i] - s.index[i0]).total_seconds() > 300:
                armado = None
    return ev

def trava_espacial(ev: list) -> list:
    saida = []
    ultimos = []
    for e in ev:
        bloqueado = False
        for ts0, px0 in ultimos:
            dt = (e["ts"] - ts0).total_seconds()
            if dt > COOLDOWN_S:
                continue
            if abs(e["mid"] - px0) > COOLDOWN_AFROUXA:
                continue
            if abs(e["mid"] - px0) <= COOLDOWN_FAIXA:
                bloqueado = True
                break
        if not bloqueado:
            saida.append(e)
            ultimos.append((e["ts"], e["mid"]))
            ultimos = [u for u in ultimos
                       if (e["ts"] - u[0]).total_seconds() <= COOLDOWN_S]
    return saida

def mede(precos: pd.DataFrame, i0: int, direcao: int, poc, vwap,
         alvo=ALVO_PTS, stop=STOP_TECNICO) -> float | None:
    if i0 >= len(precos):
        return None
    ts = precos.index
    t0 = ts[i0]
    p0 = precos["mid"].iloc[i0]
    fim = t0 + timedelta(seconds=HORIZONTE_S)
    i_fim = ts.searchsorted(fim, side="right")
    if i_fim <= i0:
        return 0.0
    mov = (precos["mid"].iloc[i0:i_fim].to_numpy() - p0) * direcao
    bateu_alvo = np.flatnonzero(mov >= alvo)
    bateu_stop = np.flatnonzero(mov <= -stop)
    ia = bateu_alvo[0] if len(bateu_alvo) else None
    is_ = bateu_stop[0] if len(bateu_stop) else None
    if ia is not None and (is_ is None or ia < is_):
        return float(alvo)
    if is_ is not None:
        return float(-stop)
    return float(mov[-1])

def controle(precos: pd.DataFrame, indice_ts, direcao, poc, vwap, rng, n):
    vals = []
    idx = list(precos.index)
    for ts0 in indice_ts:
        alvo_t = ts0
        for _ in range(n):
            jit = rng.randint(-120, 120)
            t = alvo_t + timedelta(seconds=jit)
            i = precos.index.searchsorted(t)
            if i >= len(precos):
                continue
            r = mede(precos, i, direcao, poc, vwap)
            if r is not None:
                vals.append(r)
    return vals

def main() -> int:  # noqa: PLR0912, PLR0915
    global ALVO_PTS, STOP_TECNICO, HORIZONTE_S
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="2026-11-23,2026-11-24,2026-11-25,2026-11-26")
    ap.add_argument("--hora-ini", default="09:00")
    ap.add_argument("--hora-fim", default="16:10")
    ap.add_argument("--json", default="")
    ap.add_argument("--alvo", type=float, default=ALVO_PTS,
                    help=f"barreira de alvo em pts (padrão {ALVO_PTS})")
    ap.add_argument("--stop", type=float, default=STOP_TECNICO,
                    help=f"barreira de stop em pts (padrão {STOP_TECNICO})")
    ap.add_argument("--horizonte", type=int, default=HORIZONTE_S,
                    help=f"horizonte máximo em segundos (padrão {HORIZONTE_S})")
    a = ap.parse_args()
    ALVO_PTS, STOP_TECNICO, HORIZONTE_S = a.alvo, a.stop, a.horizonte
    dias = [d.strip() for d in a.dias.split(",") if d.strip()]

    import random
    rng = random.Random(SEMENTE)

    print("=" * 78)
    print("MOTOR v2 — SENSORES NORMALIZADOS + 3 MÁQUINAS DE ESTADO")
    print(f"barreira: alvo +{ALVO_PTS:.0f} / stop técnico −{STOP_TECNICO:.0f} "
          f"/ horizonte {HORIZONTE_S}s / custo {CUSTO}")
    print(f"cooldown: ±{COOLDOWN_FAIXA:.0f} pts por {COOLDOWN_S:.0f}s "
          f"(afrouxa em >{COOLDOWN_AFROUXA:.0f})")
    print("=" * 78)

    cur = conecta().cursor()
    todos = []
    for dia in dias:
        tk = carrega_ticks(cur, dia)
        bk = carrega_book(cur, dia)
        if tk.empty or bk.empty:
            print(f"\n{dia}: sem dados")
            continue
        n0t, n0b = len(tk), len(bk)
        tk = recorta_buraco(tk, dia)
        bk = recorta_buraco(bk, dia)
        corte_t, corte_b = n0t - len(tk), n0b - len(bk)

        h_ini = pd.Timestamp(f"{dia} {a.hora_ini}", tz=BRT)
        h_fim = pd.Timestamp(f"{dia} {a.hora_fim}", tz=BRT)
        tk = tk[(tk["ts"] >= h_ini) & (tk["ts"] < h_fim)]
        bk = bk[(bk["ts"] >= h_ini) & (bk["ts"] < h_fim)]
        if tk.empty or bk.empty:
            print(f"\n{dia}: vazio no recorte")
            continue

        piv = pivot_book(bk)
        s = monta_sensores(tk, piv)

        poc, vah, val = estruturas(tk)
        vwap_fim = (float(s["vwap"].dropna().iloc[-1])
                    if s["vwap"].notna().any() else poc)
        poc_t, vah_t, val_t = estruturas_progressivas(tk)
        s["poc_t"], s["vah_t"], s["val_t"] = poc_t, vah_t, val_t
        s["lim_baixo_t"] = percentil_progressivo(s["impacto_preco"],
                                                 IMPACTO_BAIXO_PCT)
        s["lim_alto_t"] = percentil_progressivo(s["impacto_preco"],
                                               IMPACTO_ALTO_PCT)

        imp = s["impacto_preco"].replace([np.inf, -np.inf], np.nan).dropna()
        imp = imp[imp > 0]
        lim_baixo = float(np.percentile(imp, IMPACTO_BAIXO_PCT)) if len(imp) else 0.0
        lim_alto = float(np.percentile(imp, IMPACTO_ALTO_PCT)) if len(imp) else 0.0

        print(f"\n{dia}: {len(tk):,} ticks | {len(piv):,} segundos de book "
              f"| buraco: −{corte_t:,} ticks")
        print(f"  POC {poc:,.0f} · VAH {vah:,.0f} · VAL {val:,.0f} · "
              f"VWAP {vwap_fim:,.0f}")
        print(f"  impacto_preco: baixo≤{lim_baixo:.2f} alto≥{lim_alto:.2f}")

        ev = []
        ev += gatilho_absorcao(s, s["poc_t"], s["vah_t"], s["val_t"],
                               s["lim_baixo_t"])
        ev += gatilho_sweep(s, s["poc_t"], s["vah_t"], s["val_t"],
                            s["lim_alto_t"])
        ev += gatilho_exaustao(s)
        for e in ev:
            e["dia"] = dia
        antes = len(ev)
        ev = trava_espacial(sorted(ev, key=lambda x: x["ts"]))
        print(f"  gatilhos: {antes} brutos → {len(ev)} após trava espacial")

        if not ev:
            continue

        idx_validos = list(range(len(s)))
        linhas = []
        for e in ev:
            r = mede(s, e["i"], e["lado"], poc, vwap_fim)
            if r is None:
                continue
            ctr = controle(s, [e["ts"]], e["lado"], poc, vwap_fim, rng, N_CONTROLE)
            aleat = []
            for _ in range(20):
                i_r = rng.choice(idx_validos)
                v = mede(s, i_r, e["lado"], poc, vwap_fim)
                if v is not None:
                    aleat.append(v)
            linhas.append({**e, "ret": r,
                           "ctrl": float(np.mean(ctr)) if ctr else np.nan,
                           "ctrl_aleat": float(np.mean(aleat)) if aleat else np.nan})
        todos += linhas
        print(f"  medidos: {len(linhas)}")

    if not todos:
        print("\nnenhum evento medido")
        return 1

    df = pd.DataFrame(todos)
    print("\n" + "=" * 78)
    print("TABELA COMPARATIVA POR GATILHO (4 dias, custo 7,5 pts)")
    print("=" * 78)
    print(f"{'gatilho':<12}{'n':>5}{'acerto':>8}{'bruto':>9}{'líquido':>9}"
          f"{'ctrl bruto':>12}{'ALPHA':>9}{'t':>7}")
    print("-" * 78)
    resumo = {}
    for g in ("absorcao", "sweep", "exaustao"):
        sub = df[df["gatilho"] == g]
        if sub.empty:
            print(f"{g:<12}{0:>5}  sem eventos")
            continue
        r = sub["ret"].to_numpy()
        c = sub["ctrl"].to_numpy()
        ok = np.isfinite(c)
        alpha = (r[ok] - c[ok])
        t = float(alpha.mean() / (alpha.std(ddof=1) / np.sqrt(len(alpha)))) \
            if len(alpha) > 2 and alpha.std(ddof=1) > 0 else np.nan
        print(f"{g:<12}{len(sub):>5}{(r > 0).mean()*100:>7.1f}%"
              f"{r.mean():>+9.2f}{r.mean()-CUSTO:>+9.2f}"
              f"{c[ok].mean():>+12.2f}{alpha.mean():>+9.2f}{t:>+7.2f}")
        resumo[g] = {"n": len(sub), "bruto": float(r.mean()),
                     "liq": float(r.mean() - CUSTO),
                     "ctrl": float(c[ok].mean()),
                     "alpha": float(alpha.mean()), "t": t}

    print("-" * 78)
    print("ALPHA = bruto do gatilho − bruto do controle pareado por horário.")
    print("Se ALPHA ≈ 0, o gatilho não acrescenta nada ao horário.")

    print("\n" + "=" * 78)
    print("RECORTE POR DIA — o alpha sobrevive em cada dia separado?")
    print("=" * 78)
    print(f"{'gatilho':<11}{'dia':<12}{'lado':<7}{'n':>4}{'bruto':>9}"
          f"{'ctrl':>8}{'ALPHA':>9}")
    print("-" * 78)
    for g in ("absorcao", "sweep", "exaustao"):
        for dia in sorted(df[df["gatilho"] == g]["dia"].unique()):
            dd = df[(df["gatilho"] == g) & (df["dia"] == dia)]
            for lado, nome_lado in ((1, "LONG"), (-1, "SHORT")):
                sl = dd[dd["lado"] == lado]
                c = sl["ctrl"].dropna()
                if len(sl) < 8 or not len(c):
                    continue
                r = sl["ret"].to_numpy()
                print(f"{g:<11}{dia[-5:]:<12}{nome_lado:<7}{len(sl):>4}"
                      f"{r.mean():>+9.2f}{c.mean():>+8.2f}"
                      f"{r.mean()-c.mean():>+9.2f}")
        print("-" * 78)

    print("\n" + "=" * 78)
    print("CONTROLE DE DRIFT — mesma direção, instantes aleatórios do mesmo dia")
    print("=" * 78)
    print(f"{'gatilho':<12}{'lado':<8}{'n':>5}{'acerto':>8}{'bruto':>9}"
          f"{'aleatór':>10}{'ALPHA drift':>13}")
    print("-" * 78)
    for g in ("absorcao", "sweep", "exaustao"):
        sub = df[df["gatilho"] == g]
        if sub.empty:
            continue
        for lado, nome_lado in ((1, "LONG"), (-1, "SHORT")):
            sl = sub[sub["lado"] == lado]
            if len(sl) < 5:
                continue
            aleat = sl["ctrl_aleat"].dropna().to_numpy()
            if not len(aleat):
                continue
            r = sl["ret"].to_numpy()
            print(f"{g:<12}{nome_lado:<8}{len(sl):>5}"
                  f"{(r > 0).mean()*100:>7.1f}%{r.mean():>+9.2f}"
                  f"{aleat.mean():>+10.2f}{r.mean()-aleat.mean():>+13.2f}")
    if a.json:
        import json
        json.dump(resumo, open(a.json, "w"), indent=1)
        print(f"\nsalvo em {a.json}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
