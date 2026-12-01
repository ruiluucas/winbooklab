"""Extrai o heatmap do book por dia: minuto x faixa de preco x volume x lado.

Tamanho importa: o book cru de um dia tem 83 mil snapshots e 641 precos
distintos (~831 mil linhas). Uma celula por linha daria dezenas de MB de SVG.
Agregar por minuto e por faixa de 5 pts devolve ~6 mil celulas, que ainda
mostram onde a liquidez estava — que e o que o bookmap comunica.

O mid do minuto e calculado ANTES de agrupar (subquery): `max()`/`min()` nao
podem aparecer dentro do `GROUP BY` que os usa.
"""
import json
import os
import sys

import psycopg  # psycopg3 (02/12/2026), era psycopg2

dia = sys.argv[1]
saida = sys.argv[2]

cn = psycopg.connect(os.environ["DSN"], connect_timeout=5)
cur = cn.cursor()
cur.execute(
    """
    with por_minuto as (
      select date_trunc('minute', ts) m,
             max(case when lado=2 then preco end) bid,
             min(case when lado=1 then preco end) ask,
             sum(case when lado=2 then volume else 0 end) vol_bid,
             sum(case when lado=1 then volume else 0 end) vol_ask
      from book
      where symbol='WINZ26' and ts >= %s and ts < %s::date + 1
      group by 1
    ),
    celulas as (
      select m,
             (floor(bid / 5) * 5)::int preco,
             vol_bid vol,
             'bid' lado
      from por_minuto where bid is not null and vol_bid > 0
      union all
      select m,
             (floor(ask / 5) * 5)::int preco,
             vol_ask vol,
             'ask' lado
      from por_minuto where ask is not null and vol_ask > 0
    )
    select to_char(m, 'HH24:MI:SS'), preco, vol, lado
    from celulas order by m, preco
    """,
    (dia, dia),
)
linhas = cur.fetchall()
json.dump(linhas, open(saida, "w"))
print(f"{dia}: {len(linhas)} celulas -> {saida}", flush=True)
cn.close()
