"""Blocos continuos de captura: usa o que foi gravado, descarta o minusculo.

O QUE ESTAVA ERRADO ANTES
    Eu inventei um criterio de "cobertura >= X% do pregao" e descartei DIA
    INTEIRO. O pedido e outro: um dia que gravou 3 h tem 3 h de dado valido —
    jogar fora e desperdicar o que existe.

    O que NAO vale e:
      - bloco minusculo (poucos minutos soltos): nao da zona nem percentil
      - trade que atravessa intervalo sem captura: nao houve mercado observado

    Entao o corte e por BLOCO, nao por dia.

DEFINICAO
    BLOCo = trecho continuo com captura, separado por buraco > TOL.
    Bloco entra se durar >= MIN_BLOCO minutos.
    Trade entra se (a) inteiro dentro de um bloco valido, e (b) dentro do pregao
    ou nao — configuro; por padrao exige 10:00-17:00 porque o A9 foi medido ali.
"""
import json
import os
import sys
from datetime import datetime, timedelta

import psycopg  # psycopg3 (02/12/2026), era psycopg2

MIN_BLOCO = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0   # minutos
TOL = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0          # segundos
PREGAO = (10 * 60, 17 * 60)

cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()

trades = json.loads(open(sys.argv[1]).read())["trades"]
dias = sorted({t["sessao_id"] for t in trades})

# ---- 1. blocos continuos de captura ----
blocos = {}
for dia in dias:
    cur.execute(
        """
        select ts from book where symbol='WINZ26'
          and ts >= %s and ts < %s::date + 1 order by ts
        """,
        (dia, dia),
    )
    ts = [r[0] for r in cur.fetchall()]
    if not ts:
        blocos[dia] = []
        continue
    out, ini, ant = [], ts[0], ts[0]
    for t in ts[1:]:
        if (t - ant).total_seconds() > TOL:
            out.append((ini, ant))
            ini = t
        ant = t
    out.append((ini, ant))
    blocos[dia] = out

# ---- 2. seleciona blocos longos ----
validos_bloco = {}
for dia in dias:
    ok = [(a, b) for a, b in blocos[dia]
          if (b - a).total_seconds() >= MIN_BLOCO * 60]
    validos_bloco[dia] = ok

# ---- 3. trades ----
def dentro(t, blocos_dia):
    for a, b in blocos_dia:
        if a <= t <= b:
            return True
    return False

validos, invalidos = [], []
for t in trades:
    dia = t["sessao_id"]
    if not t.get("ts_entrada") or not t.get("ts_saida"):
        invalidos.append({**t, "motivo": "sem_ts"})
        continue
    t0 = datetime.fromisoformat(t["ts_entrada"])
    t1 = datetime.fromisoformat(t["ts_saida"])

    # (a) tem que estar inteiro dentro de UM bloco valido
    em_bloco = any(a <= t0 and t1 <= b for a, b in validos_bloco[dia])
    if not em_bloco:
        invalidos.append({**t, "motivo": "fora_de_bloco"})
        continue
    # (b) pregao
    h0 = t0.hour * 60 + t0.minute
    h1 = t1.hour * 60 + t1.minute
    if not (PREGAO[0] <= h0 < PREGAO[1] and PREGAO[0] <= h1 <= PREGAO[1]):
        invalidos.append({**t, "motivo": "fora_do_pregao"})
        continue
    validos.append(t)

# ---- 4. relatorio ----
print(f"bloco minimo: {MIN_BLOCO:.0f} min | buraco > {TOL:.0f}s | pregao 10h-17h\n")
print(f"{'dia':12s} {'blocos':>7s} {'horas validas':>14s} {'n':>4s} {'pts':>9s} {'pts/op':>8s}")
print("-" * 66)
for dia in dias:
    vb = validos_bloco[dia]
    horas = sum((b - a).total_seconds() for a, b in vb) / 3600
    v = [t for t in validos if t["sessao_id"] == dia]
    pts = sum(t["pontos_liquidos"] for t in v)
    print(f"{dia:12s} {len(vb):>7d} {horas:>13.1f}h {len(v):>4d} {pts:>9.1f} "
          f"{pts/max(1,len(v)):>+8.2f}")

tv = sum(t["pontos_liquidos"] for t in validos)
ti = sum(t["pontos_liquidos"] for t in trades)
print("-" * 66)
print(f"{'TOTAL':12s} {'':>7s} {'':>14s} {len(validos):>4d} {tv:>9.1f} "
      f"{tv/max(1,len(validos)):>+8.2f}")
print(f"\ncom tudo   : {ti:+8.1f} pts em {len(trades)} trades")
print(f"so valido  : {tv:+8.1f} pts em {len(validos)} trades")
print(f"descartado : {ti-tv:+8.1f} pts em {len(invalidos)} trades")

from collections import Counter
print("\nmotivos:")
for m, n in Counter(x["motivo"] for x in invalidos).most_common():
    print(f"  {m:22s} {n:>3d}")

# blocos descartados (curtos), para conferir
print("\nblocos descartados por curtos:")
for dia in dias:
    curtos = [(a, b) for a, b in blocos[dia]
              if (b - a).total_seconds() < MIN_BLOCO * 60]
    if curtos:
        print(f"  {dia}: {len(curtos)} blocos, "
              f"{sum((b-a).total_seconds() for a,b in curtos)/60:.0f} min no total")

json.dump({
    "min_bloco_min": MIN_BLOCO,
    "blocos": {d: [[str(a), str(b)] for a, b in v] for d, v in validos_bloco.items()},
    "validos": validos, "invalidos": invalidos,
    "total_valido": tv, "total_tudo": ti,
}, open(sys.argv[4], "w"))
print(f"\nescrito {sys.argv[4]}")
cn.close()
