"""A regra da v2 na série nova — a comparação que faltava.

POR QUE ESTE SCRIPT
    `rastreador_na_serie.py` mostrou que o RastreadorMicroestrutura (produção)
    não dispara a exaustão nenhuma vez em 556 mil ticks. Mas os 762 eventos
    da v2 não saíram dele: saíram de `motor_v2_microestrutura.gatilho_exaustao`,
    que é uma regra DIFERENTE.

    Sem rodar as duas sobre o mesmo dado, "a exaustão não dispara" é ambíguo:
    pode ser a regra da v2 não valer mais, ou pode ser que só a implementação
    de produção nunca a execute. Este script responde qual dos dois.

AS DUAS REGRAS, LADO A LADO
    produção (microestrutura.exaustao)
        base = volume da janela de 30 s antes de expirar
        exige queda <= 50% dessa base
        exige distância <= 15 pts de POC/VAH/VAL
        exige OFI contra

    v2 (motor_v2_microestrutura.gatilho_exaustao)
        base = MÁXIMO do agr_2s (janela de 2 s) nos 5 passos anteriores
        exige queda <= 50% desse máximo
        NÃO exige zona
        ARMA no sinal, e só DISPARA quando a fila oposta cresce E aparece
        agressão contrária; desarma em 300 s

Uso:
    python research/exaustao_regra_v2.py
"""
from __future__ import annotations

import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ.parent / "core" / "python"))
sys.path.insert(0, str(RAIZ))

import polars as pl  # noqa: E402

from exaustao_serie_nova import _book_no_ms, carrega  # noqa: E402

DESACELERA = 0.5          # mesmo valor da v2
JANELA_CURTA_S = 2.0      # mesmo valor da v2
JANELA_ARMADA_S = 300.0   # a v2 desarma em 300 s
PASSOS_MAX = 5            # a v2 compara com o max dos 5 passos anteriores


def serie_por_segundo(ticks: list[dict], book: dict) -> pl.DataFrame:
    """Agrega tick e book em barras de 1 s — a base que a v2 usava."""
    linhas = []
    atual_s = None
    vc = vv = 0.0
    preco_ult = 0.0
    ms_ini = 0
    qbid = qask = 0.0

    for t in ticks:
        s = int(t["t"])
        if atual_s is None:
            atual_s = s
            ms_ini = int(t["t"] * 1000)
        if s != atual_s:
            j = _book_no_ms(book, ms_ini)
            if j:
                qbid = sum(v for l, _n, _p, v in j if l == 2)
                qask = sum(v for l, _n, _p, v in j if l == 1)
            linhas.append({"ts": atual_s, "vol_compra": vc, "vol_venda": vv,
                           "mid": preco_ult, "qbid0": qbid, "qask0": qask})
            atual_s, vc, vv = s, 0.0, 0.0
            ms_ini = int(t["t"] * 1000)
        if t["lado"] > 0:
            vc += t["vol"]
        elif t["lado"] < 0:
            vv += t["vol"]
        preco_ult = (t["bid"] + t["ask"]) / 2.0

    if atual_s is not None:
        linhas.append({"ts": atual_s, "vol_compra": vc, "vol_venda": vv,
                       "mid": preco_ult, "qbid0": qbid, "qask0": qask})

    df = pl.DataFrame(linhas)
    w = int(JANELA_CURTA_S)
    return df.with_columns([
        pl.col("vol_compra").rolling_sum(w, min_samples=1).alias("agr_2s_c"),
        pl.col("vol_venda").rolling_sum(w, min_samples=1).alias("agr_2s_v"),
    ]).with_columns(
        (pl.col("agr_2s_c") + pl.col("agr_2s_v")).alias("agr_2s"))


def gatilho_v2(df: pl.DataFrame) -> list[dict]:
    """Transcrição fiel de `motor_v2_microestrutura.gatilho_exaustao`."""
    ev: list[dict] = []
    armado = None
    agg = df["agr_2s"].to_list()
    agc = df["agr_2s_c"].to_list()
    agv = df["agr_2s_v"].to_list()
    qb = df["qbid0"].to_list()
    qa = df["qask0"].to_list()
    mid = df["mid"].to_list()
    ts = df["ts"].to_list()

    for i in range(6, len(df)):
        max_c = max(agc[max(0, i - PASSOS_MAX):i])
        max_v = max(agv[max(0, i - PASSOS_MAX):i])
        if agc[i] < DESACELERA * max_c:
            if armado is None:
                armado = (i, 1, qb[i])          # alta exausta -> short
        elif agv[i] < DESACELERA * max_v:
            if armado is None:
                armado = (i, -1, qa[i])         # baixa exausta -> long

        if armado is not None:
            i0, lado, q0 = armado
            fila = qa[i] if lado == -1 else qb[i]
            contra = (agv[i] > agc[i]) if lado == -1 else (agc[i] > agv[i])
            if fila > q0 and contra:
                ev.append({"ts": ts[i], "lado": lado, "mid": mid[i],
                           "gatilho": "exaustao"})
                armado = None
            elif ts[i] - ts[i0] > JANELA_ARMADA_S:
                armado = None
    return ev


def main() -> int:
    dia = sys.argv[1] if len(sys.argv) > 1 else "2026-12-01"
    ticks, book = carrega(dia)
    print(f"{dia}: {len(ticks)} ticks")

    df = serie_por_segundo(ticks, book)
    print(f"barras de 1 s: {df.height}")

    ev = gatilho_v2(df)
    print(f"\nREGRA DA v2 (motor_v2_microestrutura):")
    print(f"  disparos brutos: {len(ev)}")
    if ev:
        c = Counter("alta" if e["lado"] == 1 else "baixa" for e in ev)
        print(f"  alta={c.get('alta', 0)} baixa={c.get('baixa', 0)}")
        aceitos, livre = [], -1e9
        for e in ev:
            if e["ts"] < livre:
                continue
            aceitos.append(e)
            livre = e["ts"] + 240
        print(f"  apos uma-posicao-por-vez (240 s): {len(aceitos)}")
        print("\n  primeiros:")
        for e in aceitos[:8]:
            h = datetime.fromtimestamp(e["ts"]).strftime("%H:%M:%S")
            print(f"    {h}  lado={e['lado']:+d}  mid={e['mid']:.0f}")
    else:
        print("  ZERO tambem na regra da v2 — a seca de agressao nao ocorre "
              "neste dia em barras de 1 s.")

    if not ev:
        return 0

    # ---------------- alpha da regra da v2 na serie nova --------------------
    import random
    import statistics as st

    from exaustao_serie_nova import resultado

    aceitos, livre = [], -1e9
    for e in ev:
        if e["ts"] < livre:
            continue
        aceitos.append(e)
        livre = e["ts"] + 240

    # indice do tick em cada evento
    ts_ticks = [t["t"] for t in ticks]
    import bisect
    rng = random.Random(7)
    barreira, horiz = 50.0, 240.0

    ret, ctrl, dri = [], [], []
    for e in aceitos:
        k = bisect.bisect_left(ts_ticks, e["ts"])
        if k >= len(ticks) - 1:
            continue
        evt = {"i": k, "t": ticks[k]["t"], "bid": ticks[k]["bid"],
               "ask": ticks[k]["ask"]}
        d = -e["lado"]          # lado=+1 (alta exausta) -> short
        r = resultado(ticks, evt, barreira, horiz, d)
        c = resultado(ticks, evt, barreira, horiz, -d)
        j = rng.randrange(len(ticks) - 2)
        falso = {"i": j, "t": ticks[j]["t"], "bid": ticks[j]["bid"],
                 "ask": ticks[j]["ask"]}
        f = resultado(ticks, falso, barreira, horiz, d)
        if r is None or c is None or f is None:
            continue
        ret.append(r); ctrl.append(c); dri.append(f)

    if not ret:
        print("sem retorno calculavel")
        return 0

    ac = [x - y for x, y in zip(ret, ctrl)]
    ad = [x - y for x, y in zip(ret, dri)]

    def _t(a):
        if len(a) < 2:
            return float("nan")
        sd = st.stdev(a)
        return st.mean(a) / (sd / math.sqrt(len(a))) if sd else float("nan")

    print("\nALPHA da regra da v2 na SERIE NOVA (1 dia, 1 posicao por vez):")
    print(f"  n = {len(ret)}")
    print(f"  retorno bruto : {st.mean(ret):+7.2f} pts")
    print(f"  alpha vs ctrl : {st.mean(ac):+7.2f} pts  (t={_t(ac):+.2f})")
    print(f"  alpha vs drift: {st.mean(ad):+7.2f} pts  (t={_t(ad):+.2f})")
    print(f"  sd            : {st.stdev(ret):7.2f} pts")
    for rot, x in [("meio spread (2,5)", 2.5), ("custo total (7,56)", 7.56)]:
        print(f"  alpha_ctrl - {rot:22} = {st.mean(ac)-x:+7.2f} pts")

    print("\nVEREDITO: 1 dia, 16 operacoes. Nao ha t por cluster possivel.")
    print("          Numero de DIAGNOSTICO, nao evidencia de edge.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
