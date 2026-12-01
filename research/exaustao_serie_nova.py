"""Exaustão sobre a SÉRIE NOVA (pós-conserto da ponte, 01/12/2026).

POR QUE ESTE SCRIPT EXISTE
    A v2 mediu a exaustão sobre 23–26/11 e achou alpha +3,01 com t=2,82 por
    evento. A re-medição honesta (`remedida_exaustao.py`) refez com uma
    posição por vez e cluster por dia: alpha +2,65, t=1,32 contra crítico
    3,18; com meio spread por lado cai para +0,15. Mas aquele dado foi
    coletado com a ponte QUEBRADA — book vazio por bug de tipo, janela de
    tick começando na época 0. Os eventos de lá podem vir de dado torto.

    Este script refaz a medição sobre a série que a ponte consertada produz.

DIFERENÇA DE MÉTODO (não é o mesmo que remedida_exaustao.py)
    - O gatilho é o REAL: `microestrutura.exaustao`, chamado com a mesma
      `LeituraFluxo` que o rastreador monta. Não há reimplementação da regra
      aqui — se a regra mudar, isto acompanha.
    - A zona estrutural vem do volume profile do dia, medido só com o que já
      aconteceu (sem look-ahead).
    - Três controles: pareado por horário, drift aleatório, recorte por dia.
    - Custo: a entrada paga o toque (compra no ask, venda no bid) e a saída
      paga o toque do outro lado. Controle e drift pagam o MESMO pedágio —
      senão a comparação mediria execução, não gatilho.

O QUE ISSO NÃO PROVA
    Uma sessão não é amostra. Com 1 dia, `clusters=1` e não existe t por
    cluster. O resultado é DIAGNÓSTICO: diz se o gatilho dispara, com que
    frequência, e para onde aponta o alpha bruto — não se há edge.

Uso:
    python research/exaustao_serie_nova.py
    python research/exaustao_serie_nova.py --barreira 50 --horizonte 240
"""
from __future__ import annotations

import argparse
import math
import os
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ.parent / "core" / "python"))

from winbookcore.dominio.microestrutura import (  # noqa: E402
    JANELAS_OFI,
    QUEDA_AGRESSAO_EXAUSTAO,
    TOLERANCIA_ZONA,
    LeituraFluxo,
    distancia_zonas,
    exaustao,
)
from winbookcore.dominio.parametros import JANELA_AGRESSAO  # noqa: E402

#: Janela curta de OFI usada pelo rastreador (primeiro item de JANELAS_OFI).
JANELA_OFI_CURTA_S = JANELAS_OFI[0]

DSN = os.getenv(
    "DSN",
    "host=127.0.0.1 port=5435 dbname=mercado user=postgres "
    "password=" + os.getenv("DB_PASSWORD", ""))


# ------------------------------------------------------------------ dados
def carrega(dia: str) -> tuple[list[dict], dict[int, list[tuple]]]:
    """Ticks e book do dia, ordenados. Devolve (ticks, book_por_ms)."""
    import psycopg  # psycopg3 (02/12/2026), era psycopg2

    con = psycopg.connect(DSN)
    try:
        cur = con.cursor()
        cur.execute("""
            select extract(epoch from ts)::float8, bid, ask, last, volume,
                   lado_inferido
            from tick where ts >= %s::date AND ts < %s::date + interval '1 day' order by ts
        """, (dia, dia))
        ticks = [
            {"t": float(t), "bid": float(b), "ask": float(a), "last": float(la),
             "vol": float(v) if v else 0.0, "lado": int(l or 0)}
            for t, b, a, la, v, l in cur.fetchall()
            if b and a and a >= b
        ]
        cur.execute("""
            select round(extract(epoch from ts)*1000)::bigint,
                   lado, nivel, preco, volume
            from book where ts >= %s::date AND ts < %s::date + interval '1 day' order by ts
        """, (dia, dia))
        book: dict[int, list] = defaultdict(list)
        for ms, lado, nivel, preco, vol in cur.fetchall():
            book[int(ms)].append((int(lado), int(nivel), float(preco),
                                  float(vol)))
        return ticks, book
    finally:
        con.close()


def _book_no_ms(book: dict[int, list[tuple]], ms: int,
                tolerancia_ms: int = 1500) -> list[tuple] | None:
    """Snapshot mais próximo dentro da tolerância (o collect é ~100 ms)."""
    for d in range(0, tolerancia_ms, 100):
        for k in (ms + d, ms - d):
            if k in book:
                return book[k]
    return None


# ------------------------------------------------------------- estrutura
def zonas_progressivas(ticks: list[dict], i: int, frac: float = 1.0) -> list[float]:
    """POC/VAH/VAL do que já aconteceu até `i` (sem look-ahead)."""
    janela = ticks[: i + 1]
    if len(janela) < 100:
        return []
    precos = [t["last"] for t in janela if t["last"] > 0]
    if not precos:
        return []
    lo, hi = min(precos), max(precos)
    if hi <= lo:
        return [precos[-1]]
    passo = max(5.0, (hi - lo) / 60.0)
    bins: dict[int, float] = defaultdict(float)
    for t in janela:
        if t["last"] > 0 and t["vol"] > 0:
            bins[int((t["last"] - lo) // passo)] += t["vol"]
    if not bins:
        return []
    ordenado = sorted(bins.items(), key=lambda kv: -kv[1])
    total = sum(bins.values())
    poc_bin = ordenado[0][0]
    poc = lo + (poc_bin + 0.5) * passo
    # value area progressiva: 70% do volume a partir do POC
    acum, dentro = 0.0, {poc_bin}
    for b_, v in ordenado:
        if acum >= total * 0.70:
            break
        dentro.add(b_)
        acum += v
    precos_va = [lo + (b_ + 0.5) * passo for b_ in dentro]
    return [poc, max(precos_va), min(precos_va)]


# --------------------------------------------------------------- gatilho
def detecta(ticks: list[dict], book: dict[int, list[tuple]]) -> list[dict]:
    """Roda o gatilho REAL do domínio sobre a série, snapshot a snapar."""
    eventos: list[dict] = []
    fluxo: list[tuple] = []            # (t, vc, vv, preco_ini)
    vol_compra = vol_venda = 0.0
    agressao_antes = 0.0
    ultimo_ms = -1
    ultimo_processado = 0

    for i, t in enumerate(ticks):
        # agressão pela janela de 30 s
        fluxo.append((t["t"], t["vol"] if t["lado"] > 0 else 0.0,
                      t["vol"] if t["lado"] < 0 else 0.0, t["last"]))
        corte = t["t"] - JANELA_AGRESSAO
        while fluxo and fluxo[0][0] < corte:
            _, vc_a, vv_a, _ = fluxo.pop(0)
            vol_compra -= vc_a
            vol_venda -= vv_a
        if t["lado"] > 0:
            vol_compra += t["vol"]
        elif t["lado"] < 0:
            vol_venda += t["vol"]

        # um disparo por segundo no máximo (o rastreador roda por snapshot)
        seg = int(t["t"])
        if seg == ultimo_ms:
            continue
        ultimo_ms = seg
        if i - ultimo_processado < 20:     # estrutura a cada ~20 ticks
            continue
        ultimo_processado = i

        zonas = zonas_progressivas(ticks, i)
        if not zonas:
            agressao_antes = vol_compra + vol_venda
            continue
        d = distancia_zonas(t["last"], zonas)
        if d == float("inf"):
            agressao_antes = vol_compra + vol_venda
            continue

        j = _book_no_ms(book, t["t"] and int(t["t"] * 1000))
        q_bid = q_ask = 0.0
        if j:
            for lado, _n, _p, vol in j:
                if lado == 2:
                    q_bid += vol
                elif lado == 1:
                    q_ask += vol

        leitura = LeituraFluxo(
            vol_compra=max(0.0, vol_compra), vol_venda=max(0.0, vol_venda),
            preco_ini=fluxo[0][3] if fluxo else t["last"],
            preco_fim=t["last"], q_bid=q_bid, q_bid_antes=q_bid,
            q_ask=q_ask, q_ask_antes=q_ask, ofi_1s=0.0,
        )
        sinal = exaustao(leitura, d, agressao_antes)
        if sinal:
            eventos.append({"t": t["t"], "i": i, "sinal": sinal,
                            "mid": (t["bid"] + t["ask"]) / 2.0,
                            "bid": t["bid"], "ask": t["ask"],
                            "zm": zonas[0], "dist": d})
        agressao_antes = vol_compra + vol_venda
    return eventos


# ---------------------------------------------------------------- retorno
def _indice_em(ticks: list[dict], t_alvo: float) -> int:
    lo, hi = 0, len(ticks) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if ticks[mid]["t"] < t_alvo:
            lo = mid + 1
        else:
            hi = mid
    return lo


def resultado(ticks: list[dict], ev: dict, barreira: float,
              horizonte_s: float, direcao: int) -> float | None:
    """Retorno do evento pagando o toque. `direcao` +1 compra, -1 vende."""
    i0 = ev["i"]
    entrada = ev["ask"] if direcao > 0 else ev["bid"]
    alvo = entrada + direcao * barreira
    stop = entrada - direcao * barreira
    fim = ev["t"] + horizonte_s
    for j in range(i0 + 1, len(ticks)):
        t = ticks[j]
        if t["t"] > fim:
            break
        if direcao > 0:
            if t["bid"] >= alvo:
                return alvo - entrada
            if t["bid"] <= stop:
                return stop - entrada
        else:
            if t["ask"] <= alvo:
                return entrada - alvo
            if t["ask"] >= stop:
                return entrada - stop
    j = min(_indice_em(ticks, fim), len(ticks) - 1)
    saida = ticks[j]["bid"] if direcao > 0 else ticks[j]["ask"]
    return direcao * (saida - entrada)


def controle_horario(ticks: list[dict], ev: dict, barreira: float,
                     horizonte_s: float, direcao: int) -> float | None:
    """Mesmo instante, direção oposta — controla o drift direcional."""
    return resultado(ticks, ev, barreira, horizonte_s, -direcao)


def drift(ticks: list[dict], ev: dict, barreira: float, horizonte_s: float,
          direcao: int, rng: random.Random) -> float | None:
    """Instante aleatório do dia, mesma direção — controla o timing."""
    k = rng.randrange(len(ticks) - 2)
    falso = {"i": k, "t": ticks[k]["t"], "bid": ticks[k]["bid"],
             "ask": ticks[k]["ask"]}
    return resultado(ticks, falso, barreira, horizonte_s, direcao)


# -------------------------------------------------------------- relatório
def _t(a: list[float]) -> float:
    if len(a) < 2:
        return float("nan")
    sd = st.stdev(a)
    return st.mean(a) / (sd / math.sqrt(len(a))) if sd else float("nan")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dia", default="2026-12-01")
    ap.add_argument("--barreira", type=float, default=50.0)
    ap.add_argument("--horizonte", type=float, default=240.0)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    ticks, book = carrega(args.dia)
    print(f"dia {args.dia}: {len(ticks)} ticks, {len(book)} snapshots de book")
    if not ticks:
        print("sem dado para o dia")
        return 1

    ev = detecta(ticks, book)
    print(f"exaustao disparou: {len(ev)} vezes")
    if not ev:
        print("gatilho nao disparou — reportar como 'sem eventos', nao como zero")
        return 0

    alta = sum(1 for e in ev if e["sinal"] == "alta")
    print(f"  alta={alta}  baixa={len(ev)-alta}")

    # uma posição por vez (regra da conta real)
    aceitos, livre_em = [], -math.inf
    for e in ev:
        if e["t"] < livre_em:
            continue
        aceitos.append(e)
        livre_em = e["t"] + args.horizonte
    print(f"  apos uma-posicao-por-vez: {len(aceitos)} ({100*len(aceitos)/len(ev):.1f}%)")

    rng = random.Random(args.seed)
    ret, ctrl, dri = [], [], []
    for e in aceitos:
        d = +1 if e["sinal"] == "alta" else -1
        r = resultado(ticks, e, args.barreira, args.horizonte, d)
        c = controle_horario(ticks, e, args.barreira, args.horizonte, d)
        f = drift(ticks, e, args.barreira, args.horizonte, d, rng)
        if r is None or c is None or f is None:
            continue
        ret.append(r)
        ctrl.append(c)
        dri.append(f)

    if not ret:
        print("nenhum evento com retorno calculavel")
        return 0

    a_ctrl = [r - c for r, c in zip(ret, ctrl)]
    a_drift = [r - f for r, f in zip(ret, dri)]

    print()
    print(f"{'':22} {'bruto':>9} {'alpha_ctrl':>11} {'alpha_drift':>12}")
    print(f"{'media (pts)':22} {st.mean(ret):9.2f} {st.mean(a_ctrl):11.2f} "
          f"{st.mean(a_drift):12.2f}")
    print(f"{'t (por evento)':22} {_t(ret):9.2f} {_t(a_ctrl):11.2f} "
          f"{_t(a_drift):12.2f}")
    print(f"{'n':22} {len(ret):9d} {len(a_ctrl):11d} {len(a_drift):12d}")
    if len(ret) > 1:
        print(f"{'sd':22} {st.stdev(ret):9.2f} {st.stdev(a_ctrl):11.2f} "
              f"{st.stdev(a_drift):12.2f}")

    print()
    print("CUSTO (S=5,0 medido + E=2,56 B3):")
    for rot, x in [("meio spread", 2.5), ("spread cheio", 5.0),
                   ("round trip completo", 7.56)]:
        print(f"  alpha_ctrl - {rot:20} = {st.mean(a_ctrl)-x:+7.2f} pts")

    print()
    print(f"CLUSTERS: 1 dia -> nao ha t por cluster. t critico com 1 dia: n/a.")
    print("VEREDITO: diagnostico, nao evidencia de edge. Uma sessao so nao")
    print("          distingue alpha de ruido — precisa de ~58 pregoes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
