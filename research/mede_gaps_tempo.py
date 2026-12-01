"""Mede gap por PRECO *e* por TEMPO — e mostra que so preco estava errado.

O FURO DA VERSAO ANTERIOR
    Eu marcava gap quando `|preco_b - preco_a| > 20` entre dois negocios
    consecutivos, e QUALQUER salto contava. Mas um salto de 20 pts pode ser:

      (a) GAP de verdade  — dois negocios em 5 ms, preco pulou. Nao havia
          liquidez no meio; a execucao no preco teorico e ficcao.
      (b) MERCADO ANDANDO — dois negocios separados por 2 s, o preco subiu
          passo a passo e o ultimo negocio de cada segundo dista 20 pts do
          anterior. Nao houve salto: houve deslocamento continuo, so que a
          fita nao tem tick no meio porque ninguem negociou.

    Medir so por preco trata (b) como (a). Foi o que eu fiz.

DEFINICAO QUE VOU USAR
    GAP = salto de preco ACIMA do limiar que acontece em menos de JANELA_MS.
    Se o salto leva mais tempo que isso, o mercado teve tempo de andar e nao
    e gap — e movimento.

    JANELA_MS = 1000 por padrao: dois negocios a menos de 1 s de distancia com
    20+ pts de salto significa que o preco atravessou o nivel sem trade.
    Acima de 1 s, o preco pode ter negociado em niveis intermediarios que a
    fita nao registrou — mas entao nao e gap de liquidez, e resolucao da fita.

LIMIARES TESTADOS
    preco: 10/15/20/30/50 pts
    tempo: 100/250/500/1000/2000 ms
"""
import json
import os
import sys

import psycopg  # psycopg3 (02/12/2026), era psycopg2

cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()

dados = json.loads(open(sys.argv[1]).read())
trades = dados["trades"]

LIMIAR_P = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
JANELA_MS = float(sys.argv[3]) if len(sys.argv) > 3 else 1000.0
saida = sys.argv[4] if len(sys.argv) > 4 else "/tmp/gaps_tempo.json"

resultado = []
for t in trades:
    if not t.get("ts_entrada") or not t.get("ts_saida"):
        continue
    cur.execute(
        """
        select last, time_msc from tick
        where symbol='WINZ26' and ts >= %s and ts <= %s
          and last is not null and last > 0
        order by ts, time_msc
        """,
        (t["ts_entrada"], t["ts_saida"]),
    )
    linhas = cur.fetchall()
    if len(linhas) < 2:
        resultado.append({**t, "gap_p": None, "gap_ms": None, "n_ticks": len(linhas),
                          "excluir_p": True, "excluir_pt": True,
                          "motivo": "sem_fita"})
        continue

    gap_p = 0.0          # maior salto de preco, olhando so preco
    gap_pt = 0.0         # maior salto DENTRO da janela de tempo
    gap_ms_min = None
    for (pa, ta), (pb, tb) in zip(linhas, linhas[1:]):
        salto = abs(float(pb) - float(pa))
        dt_ms = (int(tb) - int(ta)) if ta and tb else 0
        if salto > gap_p:
            gap_p = salto
        if salto > gap_pt and dt_ms <= JANELA_MS:
            gap_pt = salto
            if gap_ms_min is None or dt_ms < gap_ms_min:
                gap_ms_min = dt_ms

    resultado.append({
        **t,
        "gap_p": round(gap_p, 1),
        "gap_pt": round(gap_pt, 1),
        "gap_ms": gap_ms_min,
        "n_ticks": len(linhas),
        "excluir_p": gap_p > LIMIAR_P,
        "excluir_pt": gap_pt > LIMIAR_P,
        "motivo": None,
    })

json.dump({"limiar_p": LIMIAR_P, "janela_ms": JANELA_MS, "trades": resultado},
          open(saida, "w"))

# ---- resumo ----
so_p = [r for r in resultado if r["excluir_p"]]
por_tempo = [r for r in resultado if r["excluir_pt"]]
nada = [r for r in resultado if not r["excluir_p"] and not r["excluir_pt"]]

print(f"limiar {LIMIAR_P:.0f} pts | janela {JANELA_MS:.0f} ms | {len(resultado)} trades")
print(f"  excluidos so por PRECO : {len(so_p)}")
print(f"  excluidos por PRECO+TEMPO: {len(por_tempo)}")
print(f"  limpos nos dois        : {len(nada)}")

# quantos que o preco marcava NAO eram gap de verdade
falso = [r for r in resultado if r["excluir_p"] and not r["excluir_pt"]]
print(f"\n  FALSOS GAPS (salto lento, mercado andando): {len(falso)}")
for r in falso[:6]:
    print(f"    {r['sessao_id']} {r['ts_entrada'][11:19]} gap_p={r['gap_p']:.0f}pts "
          f"mas gap_pt={r['gap_pt']:.0f} (>{JANELA_MS:.0f}ms)")

limpos = [r for r in resultado if not r["excluir_pt"]]
tot_l = sum(r["pontos_liquidos"] for r in limpos)
tot_t = sum(r["pontos_liquidos"] for r in resultado)
print(f"\ntotal com tudo       : {tot_t:+8.1f} pts em {len(resultado)}")
print(f"total sem gap real   : {tot_l:+8.1f} pts em {len(limpos)} ({tot_l/max(1,len(limpos)):+.2f}/op)")
cn.close()
