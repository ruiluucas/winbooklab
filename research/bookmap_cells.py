"""Extrai as celulas do bookmap: (segundo, nivel de preco, lado, volume).

DIFERENCA PARA `heat_dia.py`
    Aquele agregava por MINUTO — util para ver densidade horaria, inutil para
    ver parede de liquidez. Aqui o bin e 1 SEGUNDO x 2,5 pts (meio tick do
    WIN), e o valor e o volume MAXIMO do nivel naquele segundo.

    Maximo, nao soma: uma parede de 600 contratos parada por 40 s e uma parede;
    somando, ela viraria 24.000 e qualquer nivel com giro comum a esmagaria na
    escala de cor.

CUSTO MEDIDO
    16/11: 271.278 celulas em 1,5 s. E o mesmo dado que o app desenha ao vivo.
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
    with nivel as (
      select date_trunc('second', ts) s, preco, lado, volume
      from book
      where symbol='WINZ26' and ts >= %s and ts < %s::date + 1
    )
    select extract(hour from s)*3600 + extract(minute from s)*60 + extract(second from s),
           (floor(preco/2.5)*2.5)::numeric(12,1),
           lado,
           max(volume)
    from nivel
    group by 1,2,3
    order by 1,2
    """,
    (dia, dia),
)
linhas = []
for t, preco, lado, vol in cur.fetchall():
    linhas.append([float(t), float(preco), int(lado), float(vol or 0)])
json.dump(linhas, open(saida, "w"))
print(f"{dia}: {len(linhas)} celulas -> {saida}", flush=True)
cn.close()
