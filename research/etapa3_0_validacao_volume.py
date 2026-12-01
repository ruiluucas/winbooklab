"""VALIDACAO CRUZADA DO VOLUME — o volume do tick bate com o consumo do book?

A pergunta: `volume_real` do MT5 e volume NEGOCIADO de fato, ou e o tamanho
do lote/minimo teorico?

POR QUE 'volume >= 1' NAO PROVA NADA
    Se o coletor gravasse `volume` (minimo teorico) em vez de `volume_real`,
    todo tick teria volume >= 1 igualmente. O valor sozinho nao distingue.

DESENHO EFICIENTE
    Junta tick e book em pandas (nao em SQL linha a linha). Para cada tick,
    pega o snapshot imediatamente anterior e compara o volume negociado com
    a profundidade daquele lado do topo.

FONTE ... wbl-db, tick + book, WINZ26
JANELA .. 2026-11-16 .. 2026-11-18
"""
import os
import sys

import pandas as pd
import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
DIAS = ("2026-11-16", "2026-11-17", "2026-11-18")

cn = psycopg.connect(DSN, connect_timeout=5)

print("=" * 78)
print("VALIDACAO CRUZADA DO VOLUME — tick vs consumo do book")
print("=" * 78)

# ───────────────────────────────────────────────────────────── TICK
tick = pd.read_sql(f"""
  select ts, last as preco, volume, lado_inferido
  from tick
  where symbol = %(sym)s and volume > 0 and last::bigint %% 5 = 0
    and (ts at time zone '{TZ}')::date in %(dias)s
  order by ts""", cn, params={"sym": SYM, "dias": DIAS})
tick["dia"] = tick["ts"].dt.tz_convert(TZ).dt.date
print(f"\nticks carregados: {len(tick):,}")

print("\n[1] Escala e forma da distribuicao do volume")
g = tick.groupby("dia")["volume"].agg(["count", "sum", "mean", "std", "min", "max"])
g["cv"] = g["std"] / g["mean"]
print(g.to_string(float_format=lambda x: f"{x:,.2f}" if abs(x) >= 1 else f"{x:.3f}"))
print("""
  [LEITURA] CV alto (>0.8) e faixa 1..milhares = distribuicao de TAMANHO DE
            NEGOCIO. Se fosse lote/minimo teorico, o volume seria quase
            constante (CV ~ 0) e teria 1 ou 2 valores distintos.""")

print("\n[1b] Quantos valores distintos de volume existem?")
nd = tick["volume"].nunique()
print(f"  valores distintos: {nd}  (lote fixo daria 1 ou 2)")
top = tick["volume"].value_counts().head(5)
print(f"  mais frequentes: {dict(top.astype(int))}")

# ───────────────────────────────────────────────────────────── BOOK (topo)
book = pd.read_sql(f"""
  select ts,
    max(volume) filter (where lado=2 and nivel=0) as vbid,
    max(volume) filter (where lado=1 and nivel=0) as vask,
    max(preco)  filter (where lado=2 and nivel=0) as pbid,
    min(preco)  filter (where lado=1 and nivel=0) as pask
  from book
  where symbol = %(sym)s and (ts at time zone '{TZ}')::date in %(dias)s
  group by ts order by ts""", cn, params={"sym": SYM, "dias": DIAS})
book["dia"] = book["ts"].dt.tz_convert(TZ).dt.date
print(f"\nsnapshots carregados: {len(book):,}")

# ───────────────────────────────────────────────────────────── merge_asof
# para cada tick, o snapshot mais recente com ts <= ts do tick (sem look-ahead)
tick = tick.sort_values("ts")
book = book.sort_values("ts")
m = pd.merge_asof(tick, book[["ts", "vbid", "vask", "pbid", "pask"]],
                  on="ts", direction="backward", tolerance=pd.Timedelta("2s"))
m = m.dropna(subset=["vbid", "vask"])
print(f"ticks com book anterior (<=2s): {len(m):,} de {len(tick):,}")

# volume executado contra o lado que consumiu
m["liquidez"] = None
m.loc[m["lado_inferido"] < 0, "liquidez"] = m.loc[m["lado_inferido"] < 0, "vbid"]
m.loc[m["lado_inferido"] > 0, "liquidez"] = m.loc[m["lado_inferido"] > 0, "vask"]
m = m.dropna(subset=["liquidez"])
m = m[m["liquidez"] > 0]

print("\n[2] O volume de UM negocio excede a profundidade do topo visivel?")
print("    Se o volume fosse o tamanho do lote exibido, quase nunca excederia.")
print("    Exceder e NORMAL para negocio grande — a ordem varre varios niveis.")
m["excede"] = m["volume"] > m["liquidez"]
print(f"  {'dia':12s} {'ticks':>9s} {'excede':>9s} {'%':>7s} {'vol medio':>10s} {'liq media':>10s}")
for d, sub in m.groupby("dia"):
    print(f"  {str(d):12s} {len(sub):>9,} {int(sub['excede'].sum()):>9,} "
          f"{100*sub['excede'].mean():>6.1f}% {sub['volume'].mean():>10.2f} "
          f"{sub['liquidez'].mean():>10.1f}")

print("\n[2b] Razao volume / liquidez (percentil)")
for d, sub in m.groupby("dia"):
    r = (sub["volume"] / sub["liquidez"]).quantile([0.5, 0.9, 0.99])
    print(f"  {d}: p50={r.loc[0.5]:.2f}  p90={r.loc[0.9]:.2f}  p99={r.loc[0.99]:.2f}")

print("\n[2c] Quando o negocio cai EXATAMENTE no preco do topo do book:")
no_topo = m[((m["lado_inferido"] < 0) & (m["preco"] == m["pbid"])) |
            ((m["lado_inferido"] > 0) & (m["preco"] == m["pask"]))]
print(f"  {len(no_topo):,} negocios ({100*len(no_topo)/len(m):.1f}% do total)")
print(f"  volume medio nesse caso: {no_topo['volume'].mean():.2f}")
print(f"  liquidez media no topo:  {no_topo['liquidez'].mean():.1f}")
print(f"  razao media vol/liq:     {(no_topo['volume']/no_topo['liquidez']).mean():.3f}")

# ───────────────────────────────────────────────────────────── consistencia global
print("\n[3] Consistencia global: volume negociado vs quanto o book poderia servir")
print("    (soma do volume de todos os ticks vs soma da liquidez do topo por snapshot)")
for d in DIAS:
    sub = m[m["dia"] == d]
    if not len(sub):
        continue
    print(f"  {d}: vol negociado capturado={sub['volume'].sum():>10,.0f}  "
          f"n={len(sub):,}")

print("\n[4] Regra de geracao do lado_inferido — CONFIRMAR e declarar CIRCULARIDADE")
print("""
  [FATO] `lado_inferido` e calculado no COLETOR por `lado_inferido(last, bid, ask)`:
         last == ask -> +1 ; last == bid -> -1 ; caso contrario -> 0.
  [CIRCULARIDADE] Comparar `lado_inferido` com "last esta no ask/bid" NAO e
         validacao independente — e a MESMA regra. A coerencia de 100% medida
         na Etapa 1 era tautologica por construcao.
  [O QUE ISSO NAO PROVA] A regra assume que todo negocio no ask e comprador.
         Isso e a convencao Lee-Ready simplificada, e erra em negocios grandes
         que varrem varios niveis, e em ordens ocultas. Nao temos como medir
         o erro sem dado de ordem (nao temos).
  [CLASSIFICACAO CORRETA] Agressao ESTIMADA. Nunca "medida".
""")

cn.close()
