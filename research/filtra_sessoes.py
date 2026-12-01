"""Filtro de sessao: cobertura minima + trade que atravessa buraco.

AS DUAS REGRAS (pedido do Rui)
    1. CAPTURA MINUSCULA NAO E SESSAO. Uma sessao com 8% ou 27% de cobertura
       nao representa o pregao: os percentis de alvo/stop saem de um punhado de
       pernadas. Sessao entra na medicao so com >= COB_MIN do pregao coberto.

    2. TRADE NAO PODE ATRAVESSAR BURACO. Se o intervalo [entrada, saida] toca
       um intervalo sem captura, nao houve mercado observado ali — o trade nao
       e executavel e sai, mesmo que a sessao seja boa.

       Isto NAO e o mesmo que "gap de preco". Preco que salta continua sendo
       mercado real; o que invalida e a AUSENCIA DE DADO.

PREGao
    10:00-17:00 BRT. Fora disso o WIN tem liquidez residual (after-market) e o
    A9 nao foi desenhado para operar ali — medido em 19/11: os 13 trades
    aconteceram entre 16:55 e 19:30.

SAIDA
    JSON com sessoes aceitas/recusadas e trades validos, para o grafico.
"""
import json
import os
import sys
from datetime import datetime

import psycopg  # psycopg3 (02/12/2026), era psycopg2

COB_MIN = float(sys.argv[2]) if len(sys.argv) > 2 else 90.0
TOL_BURACO = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0
PREGAO = (10 * 60, 17 * 60)   # minutos do dia

cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()

dados = json.loads(open(sys.argv[1]).read())
trades = dados["trades"]
dias = sorted({t["sessao_id"] for t in trades})

# ---- 1. buracos e cobertura por dia ----
buracos, cobertura = {}, {}
for dia in dias:
    cur.execute(
        """
        with d as (
          select ts, lag(ts) over (order by ts) antes from book
          where symbol='WINZ26' and ts >= %s and ts < %s::date + 1
        )
        select antes, ts, extract(epoch from (ts - antes))
        from d where antes is not null and extract(epoch from (ts - antes)) > %s
        """,
        (dia, dia, TOL_BURACO),
    )
    buracos[dia] = [(a, b) for a, b, _ in cur.fetchall()]

    cur.execute(
        """
        select count(distinct (extract(hour from ts)*60 + extract(minute from ts))::int)
        from book where symbol='WINZ26' and ts >= %s and ts < %s::date + 1
          and extract(hour from ts) >= 10 and extract(hour from ts) < 17
        """,
        (dia, dia),
    )
    cobertos = cur.fetchone()[0]
    total = PREGAO[1] - PREGAO[0]
    cobertura[dia] = 100.0 * cobertos / total

# ---- 2. classifica sessoes e trades ----
aceitas = [d for d in dias if cobertura[d] >= COB_MIN]
recusadas = [d for d in dias if cobertura[d] < COB_MIN]

def cruza(dia, t0, t1):
    for a, b in buracos[dia]:
        if t0 <= b and t1 >= a:
            return True
    return False

def fora_pregao(t):
    h = int(t["ts_entrada"][11:13]) * 60 + int(t["ts_entrada"][14:16])
    return not (PREGAO[0] <= h < PREGAO[1])

validos, invalidos = [], []
for t in trades:
    dia = t["sessao_id"]
    if dia not in aceitas:
        invalidos.append({**t, "motivo": "sessao_cobertura_baixa"})
        continue
    if not t.get("ts_entrada") or not t.get("ts_saida"):
        invalidos.append({**t, "motivo": "sem_ts"})
        continue
    t0 = datetime.fromisoformat(t["ts_entrada"])
    t1 = datetime.fromisoformat(t["ts_saida"])
    if cruza(dia, t0, t1):
        invalidos.append({**t, "motivo": "atravessa_buraco"})
    elif fora_pregao(t):
        invalidos.append({**t, "motivo": "fora_do_pregao"})
    else:
        validos.append(t)

# ---- 3. relatorio ----
print(f"criterio: cobertura >= {COB_MIN:.0f}% do pregao | buraco > {TOL_BURACO:.0f}s\n")
print(f"{'dia':12s} {'cobertura':>10s} {'sessao':>8s} {'n':>4s} {'pts':>9s} {'pts/op':>8s}")
print("-" * 60)
for dia in dias:
    v = [t for t in validos if t["sessao_id"] == dia]
    pts = sum(t["pontos_liquidos"] for t in v)
    ok = "ACEITA" if dia in aceitas else "recusada"
    print(f"{dia:12s} {cobertura[dia]:>9.0f}% {ok:>8s} {len(v):>4d} {pts:>9.1f} "
          f"{pts/max(1,len(v)):>+8.2f}")

tv = sum(t["pontos_liquidos"] for t in validos)
ti = sum(t["pontos_liquidos"] for t in trades)
print("-" * 60)
print(f"{'TOTAL':12s} {'':>10s} {'':>8s} {len(validos):>4d} {tv:>9.1f} "
      f"{tv/max(1,len(validos)):>+8.2f}")

print(f"\nsessoes aceitas  : {len(aceitas)} de {len(dias)}")
print(f"sessoes recusadas: {recusadas}")
print(f"\ncom tudo   : {ti:+8.1f} pts em {len(trades)} trades")
print(f"so o valido: {tv:+8.1f} pts em {len(validos)} trades")

from collections import Counter
mot = Counter(t["motivo"] for t in invalidos)
print("\nmotivos de exclusao:")
for m, n in mot.most_common():
    print(f"  {m:26s} {n:>3d}")

json.dump({
    "cobertura": cobertura, "aceitas": aceitas, "recusadas": recusadas,
    "validos": validos, "invalidos": invalidos,
    "total_valido": tv, "total_tudo": ti,
}, open(sys.argv[4], "w"))
print(f"\nescrito {sys.argv[4]}")
cn.close()
