from __future__ import annotations

import datetime
import os
import random
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

DIA = "2026-12-08"
CUSTO = float(CUSTO_SEM_SPREAD)
SEMENTE = 20261208
N_ALEATORIO = 3000

def contexto(ticks: pd.DataFrame) -> dict:
    preco = ticks["last"].to_numpy(dtype=float)
    return {
        "abertura": float(preco[0]),
        "maxima": float(preco.max()),
        "minima": float(preco.min()),
        "fechamento": float(preco[-1]),
        "variacao": float(preco[-1] - preco[0]),
        "amplitude": float(preco.max() - preco.min()),
        "n_ticks": int(len(preco)),
        "inicio": ticks["ts"].iloc[0],
        "fim": ticks["ts"].iloc[-1],
    }

def drift_aleatorio(s: pd.DataFrame, n: int = N_ALEATORIO,
                    semente: int = SEMENTE) -> dict:
    rng = random.Random(semente)
    idx = list(range(len(s) - 1))
    out: dict[str, dict] = {}
    for direcao, nome in ((1, "long"), (-1, "short")):
        vals = []
        for _ in range(n):
            i = rng.choice(idx)
            r = M.mede(s, i, direcao, None, None)
            if r is not None:
                vals.append(r)
        out[nome] = {
            "n": len(vals),
            "media": float(np.mean(vals)) if vals else 0.0,
            "mediana": float(np.median(vals)) if vals else 0.0,
            "sd": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0,
        }
    return out

def gatilho(s: pd.DataFrame, variante: str) -> list[dict]:
    if variante not in ("cont", "rev"):
        raise ValueError(f"variante inválida: {variante}")

    ev: list[dict] = []
    armado = None
    agr_c = s["agr_2s_c"].to_numpy()
    agr_v = s["agr_2s_v"].to_numpy()

    for i in range(6, len(s)):
        if not np.isfinite(s["z_agressao"].iloc[i]):
            continue

        seca_compra = agr_c[i] < M.DESACELERA * agr_c[max(0, i - 5):i].max()
        seca_venda = agr_v[i] < M.DESACELERA * agr_v[max(0, i - 5):i].max()
        if armado is None:
            if seca_compra:
                armado = (i, "compra")
            elif seca_venda:
                armado = (i, "venda")

        if armado is None:
            continue

        i0, secou = armado
        r = s.iloc[i]
        c, v = agr_c[i], agr_v[i]

        lado_fila = -1 if secou == "compra" else 1
        fila = float(r["qask0"]) if lado_fila == -1 else float(r["qbid0"])
        fila0 = float(s["qask0"].iloc[i0]) if lado_fila == -1 \
            else float(s["qbid0"].iloc[i0])
        fila_cresceu = fila > fila0

        if variante == "cont":
            agride = (c > v) if secou == "compra" else (v > c)
            direcao = 1 if secou == "compra" else -1
        else:
            agride = (v > c) if secou == "compra" else (c > v)
            direcao = -1 if secou == "compra" else 1

        if fila_cresceu and agride:
            pico = float(s["agr_2s"].iloc[max(0, i - 5):i].max())
            ev.append({"ts": s.index[i], "i": i, "mid": float(r["mid"]),
                       "direcao": direcao, "secou": secou,
                       "pico_agr": pico})
            armado = None
        elif (s.index[i] - s.index[i0]).total_seconds() > 300:
            armado = None
    return ev

def _uma_por_vez(s: pd.DataFrame, ev: list[dict]) -> list[dict]:
    saida: list[dict] = []
    ocupado_ate = None
    for e in ev:
        if ocupado_ate is not None and e["ts"] <= ocupado_ate:
            continue
        r = M.mede(s, e["i"], e["direcao"], None, None)
        if r is None:
            continue
        fim = e["ts"] + datetime.timedelta(seconds=M.HORIZONTE_S)
        i_fim = s.index.searchsorted(fim, side="right")
        if i_fim > e["i"]:
            mov = (s["mid"].iloc[e["i"]:i_fim].to_numpy() - e["mid"]) * e["direcao"]
            ia = np.flatnonzero(mov >= M.ALVO_PTS)
            is_ = np.flatnonzero(mov <= -M.STOP_TECNICO)
            k = None
            if len(ia) and (not len(is_) or ia[0] < is_[0]):
                k = int(ia[0])
            elif len(is_):
                k = int(is_[0])
            idx_saida = e["i"] + (k if k is not None else len(mov) - 1)
            ocupado_ate = s.index[min(idx_saida, len(s) - 1)]
        saida.append({**e, "bruto": float(r)})
    return saida

def _resumo(tr: list[dict], drift: dict | None) -> dict:
    if not tr:
        return {"n": 0}
    br = [t["bruto"] for t in tr]
    liq = [x - CUSTO for x in br]
    ac = sum(1 for x in liq if x > 0)
    alpha = None
    if drift:
        base = statistics.fmean(
            drift["long"]["media"] if t["direcao"] > 0 else drift["short"]["media"]
            for t in tr)
        alpha = statistics.fmean(br) - base
    return {
        "n": len(tr),
        "bruto_op": statistics.fmean(br),
        "liq_op": statistics.fmean(liq),
        "liq_total": sum(liq),
        "acerto": 100.0 * ac / len(liq),
        "alpha": alpha,
    }

def _linha(nome: str, r: dict) -> str:
    if not r or not r.get("n"):
        return f"  {nome:26s}  n=  0"
    a = "—" if r["alpha"] is None else f"{r['alpha']:+6.2f}"
    return (f"  {nome:26s}  n={r['n']:3d}  bruto={r['bruto_op']:+7.2f}"
            f"  liq={r['liq_op']:+7.2f}  acerto={r['acerto']:5.1f}%  alpha={a}")

def principal() -> int:
    print(f"carregando {DIA}…", flush=True)
    cur = M.conecta().cursor()
    ticks = M.carrega_ticks(cur, DIA)
    book = M.carrega_book(cur, DIA)
    if book.empty or book["lado"].nunique() < 2:
        raise SystemExit("book sem os DOIS lados — ver test_book_mapeamento_lados")

    s = M.monta_sensores(ticks, M.pivot_book(book))
    print(f"  ticks {len(ticks):,} | sensores {len(s):,}", flush=True)

    ctx = contexto(ticks)
    print()
    print("=" * 78)
    print("1. CONTEXTO DIRECIONAL DE 08/12")
    print("=" * 78)
    print(f"  janela     : {ctx['inicio']:%H:%M:%S} -> {ctx['fim']:%H:%M:%S}"
          f"  ({ctx['n_ticks']:,} ticks)")
    print(f"  abertura   : {ctx['abertura']:.0f}")
    print(f"  maxima     : {ctx['maxima']:.0f}")
    print(f"  minima     : {ctx['minima']:.0f}")
    print(f"  fechamento : {ctx['fechamento']:.0f}")
    print(f"  variacao   : {ctx['variacao']:+.0f} pts   amplitude {ctx['amplitude']:.0f} pts")

    print("\n  DRIFT PASSIVO (entradas aleatórias, 240 s, mesmo horário)")
    drift = drift_aleatorio(s)
    for lado in ("long", "short"):
        d = drift[lado]
        print(f"    {lado:5s}  n={d['n']:4d}  media={d['media']:+7.2f} pts"
              f"  mediana={d['mediana']:+7.2f}  sd={d['sd']:6.2f}")

    print()
    print("=" * 78)
    print(f"2. A/B — CONT vs REV   (alvo {M.ALVO_PTS:.0f} / stop "
          f"{M.STOP_TECNICO:.0f} / {M.HORIZONTE_S}s / custo {CUSTO:.2f})")
    print("=" * 78)

    resultado = {}
    for variante in ("cont", "rev"):
        ev = gatilho(s, variante)
        ev = M.trava_espacial(ev)
        tr = _uma_por_vez(s, ev)
        resultado[variante] = {"ev": ev, "tr": tr}

    for variante, nome in (("cont", "V2-Cont (código hoje)"),
                           ("rev", "V2-Rev (comentários)")):
        tr = resultado[variante]["tr"]
        print(f"\n  ── {nome} ──")
        print(_linha("GERAL", _resumo(tr, drift)))
        for d, rot in ((1, "Long (direcao +1)"), (-1, "Short (direcao -1)")):
            print(_linha(rot, _resumo([t for t in tr if t["direcao"] == d], drift)))
        for piso in (1500, 2300):
            print(_linha(f"pico_agr >= {piso}",
                         _resumo([t for t in tr if t["pico_agr"] >= piso], drift)))

    print()
    print("=" * 78)
    print("3. LEITURA")
    print("=" * 78)
    print("  alpha = bruto/op menos o drift ALEATÓRIO do mesmo lado.")
    print("  Positivo = a estratégia bate o dia; ~0 = é só o dia andando.")
    print("  Um dia não decide: isto separa CONTINUAÇÃO de REVERSÃO, não aprova.")
    return 0

if __name__ == "__main__":
    raise SystemExit(principal())
