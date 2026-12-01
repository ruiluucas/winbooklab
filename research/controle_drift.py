#!/usr/bin/env python3
"""controle_drift.py — o resultado de ±50/180 é sinal ou é o dia ter subido?

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/controle_drift.py --dia 2026-11-26 --hora-ini 09:00 --hora-fim 16:10

POR QUE ESTE SCRIPT EXISTE
    Com barreira ±50 e horizonte 180 s no dia 26/11, a absorção de compra deu
    +19,19 bruto e +11,69 líquido, com n=350 e precisão 0,646. Parece achado.

    Mas o dia 26 subiu 3.965 pts. Qualquer compra feita ao acaso num dia de
    alta bate +50 antes de −50 com frequência alta. A pergunta que separa as
    duas coisas é: qual seria o resultado de comprar em INSTANTES ALEATÓRIOS
    do mesmo dia?

    Se a absorção der o mesmo que o aleatório, o "achado" é o drift do dia —
    e o modelo não descobriu nada sobre absorção.

O CONTROLE
    Para cada evento de absorção, sorteia N instantes do MESMO dia e mede a
    MESMA barreira na MESMA direção. Compara:
      - alpha  = média(evento) − média(controle aleatório)   ← o sinal
      - drift  = média(controle aleatório)                    ← o dia
    Semente fixa para ser reproduzível.
"""
from __future__ import annotations

import argparse
import os
import random
from datetime import datetime, timedelta, timezone

import numpy as np
import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.getenv("WBL_RESEARCH_DSN") or \
    "postgresql://postgres:wbl_local_570402@127.0.0.1:5435/mercado"
SIMB = "WINZ26"
BRT = timezone(timedelta(hours=-3))
CUSTO = 7.5
N_CONTROLE = 20
SEMENTE = 20261126

BURACOS = {"2026-11-26": ("09:27", "09:35")}


def conecta():
    return psycopg.connect(DSN)


def carrega_mid(cur, dia: str):
    """Mid por segundo, UM snapshot por segundo."""
    cur.execute("""
        with s as (
          select ts,
                 max(case when lado=2 then preco end) bid,
                 min(case when lado=1 then preco end) ask,
                 row_number() over (partition by date_trunc('second', ts)
                                    order by ts desc) rn
          from book where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day' group by ts)
        select date_trunc('second', ts) t, (bid+ask)/2.0
        from s where rn=1 and bid is not null and ask is not null order by 1
    """, (SIMB, dia, dia))
    return [(r[0], float(r[1])) for r in cur.fetchall()]


def resultado_barreira(precos, i0, direcao, alvo, stop, horizonte_s):
    """Percorre o mid até bater alvo, stop ou estourar o tempo. Em pontos."""
    if i0 >= len(precos):
        return None
    t0, p0 = precos[i0]
    fim = t0 + timedelta(seconds=horizonte_s)
    for i in range(i0, len(precos)):
        t, p = precos[i]
        if t > fim:
            return (p - p0) * direcao
        mov = (p - p0) * direcao
        if mov >= alvo:
            return alvo
        if mov <= stop:
            return stop
    return (precos[-1][1] - p0) * direcao


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dia", default="2026-11-26")
    ap.add_argument("--hora-ini", default="09:00")
    ap.add_argument("--hora-fim", default="16:10")
    ap.add_argument("--alvo", type=float, default=50.0)
    ap.add_argument("--stop", type=float, default=-50.0)
    ap.add_argument("--horizonte", type=int, default=180)
    ap.add_argument("--n-controle", type=int, default=N_CONTROLE)
    a = ap.parse_args()

    cur = conecta().cursor()
    mids = carrega_mid(cur, a.dia)
    if not mids:
        print("sem dado")
        return 1

    h_ini = datetime.strptime(f"{a.dia} {a.hora_ini}", "%Y-%m-%d %H:%M").replace(tzinfo=BRT)
    h_fim = datetime.strptime(f"{a.dia} {a.hora_fim}", "%Y-%m-%d %H:%M").replace(tzinfo=BRT)
    jan = BURACOS.get(a.dia)
    buraco = None
    if jan:
        buraco = (datetime.strptime(f"{a.dia} {jan[0]}", "%Y-%m-%d %H:%M").replace(tzinfo=BRT),
                  datetime.strptime(f"{a.dia} {jan[1]}", "%Y-%m-%d %H:%M").replace(tzinfo=BRT))

    validos = []
    for i, (t, _) in enumerate(mids):
        if not (h_ini <= t < h_fim):
            continue
        if buraco and buraco[0] <= t < buraco[1]:
            continue
        validos.append(i)
    if not validos:
        print("nenhum instante válido")
        return 1

    rng = random.Random(SEMENTE)
    print("=" * 70)
    print(f"CONTROLE DE DRIFT — {a.dia} · barreira {a.alvo:+.0f}/{a.stop:+.0f}"
          f" · horizonte {a.horizonte}s")
    print("=" * 70)
    print(f"instantes válidos: {len(validos):,}")
    print(f"controles por evento: {a.n_controle} | semente: {SEMENTE}")

    for direcao, nome in ((1, "LONG"), (-1, "SHORT")):
        vals = []
        for _ in range(min(2000, len(validos))):
            i = rng.choice(validos)
            r = resultado_barreira(mids, i, direcao, a.alvo, a.stop, a.horizonte)
            if r is not None:
                vals.append(r)
        arr = np.array(vals)
        liq = arr.mean() - CUSTO
        print(f"\n  {nome} ALEATÓRIO (n={len(arr):,})")
        print(f"    bruto médio ... {arr.mean():+8.2f} pts")
        print(f"    líquido ...... {liq:+8.2f} pts")
        print(f"    acerto ....... {(arr > 0).mean()*100:6.1f}%")

    print("\n" + "=" * 70)
    print("COMO LER")
    print("=" * 70)
    print("  Se o ALEATÓRIO do mesmo dia der bruto parecido com o da absorção,")
    print("  o resultado anterior era o dia ter subido — não o detector.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
