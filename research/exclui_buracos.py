"""Exclui trades que atravessam BURACO DE CAPTURA.

A DISTINCAO QUE IMPORTA (correcao do Rui)
    Gap de PRECO  = o mercado andou. E dado real; o trade vale.
    Gap de TEMPO  = a captura falhou (maquina desligou, conexao caiu, mercado
                    fechou). Nao houve mercado ali para operar: o trade nao e
                    executavel e contamina qualquer media.

    Eu havia tratado os dois como a mesma coisa, e ainda por cima com o eixo
    errado: media `time_msc` achando que era hora do negocio, quando e hora de
    AMOSTRAGEM (~101 ms fixos de polling). Tempo entre ticks nao diz nada.

O QUE ESTE SCRIPT FAZ
    1. Acha os buracos da captura na tabela `book` (o dado mais frequente):
       intervalo entre snapshots consecutivos maior que TOLERANCIA.
    2. Um trade e INVALIDO se o intervalo [ts_entrada, ts_saida] cruza um
       buraco, ou se comeca/termina dentro de um.
    3. Reporta o resultado com e sem os invalidos.

TOLERANCIA
    60 s por padrao. O coletor le o book a ~10 Hz; 60 s sem UMA leitura em
    pregao nao e lentidao, e falha. Abaixo disso entram micro-travadas do
    processo, que nao invalidam o preco (o book nao mudou de verdade).
"""
import json
import os
import sys
from datetime import datetime

import psycopg  # psycopg3 (02/12/2026), era psycopg2

TOL = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0

cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()

# ---- 1. buracos da captura ----
cur.execute(
    """
    with d as (
      select ts, lag(ts) over (order by ts) antes
      from book where symbol='WINZ26'
    )
    select antes, ts, extract(epoch from (ts - antes))
    from d where antes is not null and extract(epoch from (ts - antes)) > %s
    order by ts
    """,
    (TOL,),
)
buracos = [(a, b, float(dur)) for a, b, dur in cur.fetchall()]
print(f"buracos de captura (> {TOL:.0f}s): {len(buracos)}")
for a, b, dur in buracos:
    if dur > 300:   # so mostra os grandes
        print(f"  {a:%d/%m %H:%M:%S} -> {b:%H:%M:%S}  ({dur/60:.0f} min)")

# ---- 2. trades ----
dados = json.loads(open(sys.argv[1]).read())
trades = dados["trades"]

def cruza_gap(t0, t1):
    """O intervalo do trade toca algum buraco?"""
    for a, b, _ in buracos:
        # sobreposicao de intervalos
        if t0 <= b and t1 >= a:
            return True
    return False

validos, invalidos = [], []
for t in trades:
    if not t.get("ts_entrada") or not t.get("ts_saida"):
        invalidos.append({**t, "motivo_invalido": "sem_ts"})
        continue
    t0 = datetime.fromisoformat(t["ts_entrada"])
    t1 = datetime.fromisoformat(t["ts_saida"])
    if cruza_gap(t0, t1):
        invalidos.append({**t, "motivo_invalido": "buraco_captura"})
    else:
        validos.append(t)

# ---- 3. resultado ----
print(f"\ntrades: {len(trades)}")
print(f"  validos  : {len(validos)}")
print(f"  invalidos: {len(invalidos)}")

print(f"\n{'dia':12s} {'n val':>6s} {'pts val':>9s} {'pts/op':>8s} | {'n inv':>6s} {'pts inv':>9s}")
print("-" * 68)
for dia in sorted({t["sessao_id"] for t in trades}):
    vl = [t for t in validos if t["sessao_id"] == dia]
    iv = [t for t in invalidos if t["sessao_id"] == dia]
    pl = sum(t["pontos_liquidos"] for t in vl)
    pi = sum(t["pontos_liquidos"] for t in iv)
    ppo = pl / len(vl) if vl else 0
    print(f"{dia:12s} {len(vl):>6d} {pl:>9.1f} {ppo:>+8.2f} | {len(iv):>6d} {pi:>9.1f}")

tv = sum(t["pontos_liquidos"] for t in validos)
ti = sum(t["pontos_liquidos"] for t in trades)
print("-" * 68)
print(f"{'TOTAL':12s} {len(validos):>6d} {tv:>9.1f} {tv/max(1,len(validos)):>+8.2f} | "
      f"{len(invalidos):>6d} {ti-tv:>9.1f}")
print(f"\ncom tudo: {ti:+.1f} pts em {len(trades)} trades")
print(f"so validos: {tv:+.1f} pts em {len(validos)} trades")

json.dump({"tolerancia_s": TOL, "validos": validos, "invalidos": invalidos,
           "buracos": [[str(a), str(b), d] for a, b, d in buracos]},
          open(sys.argv[3], "w"))
print(f"\nescrito {sys.argv[3]}")
cn.close()
