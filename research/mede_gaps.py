"""Mede GAP DE PRECOS dentro de cada trade: o preco pulou nivel sem negociar?

POR QUE ISSO INVALIDA O TRADE
    O backtest assume que a saida acontece no preco teorico do alvo/stop. Se o
    mercado pulou — de 173.100 para 172.980 sem negocio no meio — a execucao
    real teria sido no primeiro preco disponivel, nao no do gatilho. O
    resultado medido e otimista (ou pessimista) por um valor que nao existe.

    Gap aparece em: abertura, leilao, noticia, e mercado fino. O WIN tem
    tick de 5 pts e book raso; salto de 20+ pts entre negocios consecutivos
    ja e suspeito.

METODO
    Para cada trade, olho os ticks da fita entre ts_entrada e ts_saida. Ordeno
    os precos negociados. Gap = maior salto entre dois negocios consecutivos.
    Comparo com o tick do WIN (5 pts) e reporto:
      - gap_max: maior salto em pontos
      - saltos: quantos saltos passaram de LIMIAR
    Trade com gap_max acima do limiar e marcado para exclusao.
"""
import json
import sys
from datetime import datetime

import psycopg  # psycopg3 (02/12/2026), era psycopg2

LIMIAR = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0   # pts
TICK_WIN = 5.0

import os
cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()

dados = json.loads(open(sys.argv[1]).read())
trades = dados["trades"]

resultado = []
for t in trades:
    if not t.get("ts_entrada") or not t.get("ts_saida"):
        continue
    cur.execute(
        """
        select last from tick
        where symbol='WINZ26' and ts >= %s and ts <= %s
          and last is not null and last > 0
        order by ts, time_msc
        """,
        (t["ts_entrada"], t["ts_saida"]),
    )
    precos = [float(r[0]) for r in cur.fetchall()]

    if len(precos) < 2:
        # sem fita no intervalo: nao da para medir gap, mas tambem nao da para
        # afirmar que o preco andou. Marca separado.
        resultado.append({**t, "gap_max": None, "saltos": None, "n_ticks": len(precos),
                          "excluir": True, "motivo_exclusao": "sem_fita"})
        continue

    saltos = []
    gap_max = 0.0
    for a, b in zip(precos, precos[1:]):
        salto = abs(b - a)
        if salto > gap_max:
            gap_max = salto
        if salto > LIMIAR:
            saltos.append(salto)

    # O trade e excluido quando o movimento que ele VIVEU nao pode ter sido
    # executado continuamente — ou seja, houve salto acima do limiar dentro
    # do intervalo entre entrada e saida.
    excluir = gap_max > LIMIAR
    resultado.append({
        **t, "gap_max": round(gap_max, 1), "saltos": len(saltos),
        "n_ticks": len(precos), "excluir": excluir,
        "motivo_exclusao": "gap" if excluir else None,
    })

limpos = [r for r in resultado if not r["excluir"]]
sujos = [r for r in resultado if r["excluir"]]

print(f"limiar de gap: {LIMIAR:.0f} pts (tick WIN = {TICK_WIN:.0f})")
print(f"trades medidos: {len(resultado)}")
print(f"  sem gap : {len(limpos)}")
print(f"  excluidos: {len(sujos)}")
print()
for dia in sorted({r["sessao_id"] for r in resultado}):
    dl = [r for r in limpos if r["sessao_id"] == dia]
    ds = [r for r in sujos if r["sessao_id"] == dia]
    tl = sum(r["pontos_liquidos"] for r in dl)
    ts_ = sum(r["pontos_liquidos"] for r in ds)
    print(f"{dia}: {len(dl)} limpos ({tl:+.0f} pts) | {len(ds)} excluidos ({ts_:+.0f} pts)")

tot_l = sum(r["pontos_liquidos"] for r in limpos)
tot_a = sum(r["pontos_liquidos"] for r in resultado)
print()
print(f"total com tudo   : {tot_a:+8.1f} pts em {len(resultado)} trades")
print(f"total so limpos  : {tot_l:+8.1f} pts em {len(limpos)} trades")
print(f"diferenca        : {tot_l - tot_a:+.1f} pts")

json.dump({"limiar": LIMIAR, "trades": resultado}, open(sys.argv[3], "w"))
print(f"\nescrito {sys.argv[3]}")
cn.close()
