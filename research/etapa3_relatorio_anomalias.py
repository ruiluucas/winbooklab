"""RELATORIO DE ANOMALIAS — a janela de 18/11 com resolucao de 0,5 ponto.

Excluida da analise principal. Preservada aqui com identificacao completa.

DIAGNOSTICO CORRIGIDO
    A primeira leitura ("128 ticks com preco quebrado") estava INCOMPLETA.
    O problema nao esta no tick: esta na JANELA. Em 14:45:03-14:46:10 de
    18/11, as 169 linhas gravadas tem bid E ask com meio ponto. E o feed
    inteiro oscilando em resolucao de 0,5 ponto por ~67 segundos.

FONTE ... wbl-db / tick, WINZ26
GRAVADO . research/anomalias_20261120.csv
"""
import csv
import os
import sys

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
CSV = "/home/rui/Projetos/winbooklab/research/anomalias_20261120.csv"
INI = "2026-11-18 14:45:00-03"
FIM = "2026-11-18 14:46:15-03"

cn = psycopg.connect(DSN, connect_timeout=5)
cur = cn.cursor()

print("=" * 78)
print("RELATORIO DE ANOMALIAS — janela de resolucao 0,5 pt em 18/11")
print("=" * 78)

# ── extensao real da janela
cur.execute(f"""
  select
    count(*) total,
    count(*) filter (where bid <> round(bid)) bid_meio,
    count(*) filter (where ask <> round(ask)) ask_meio,
    count(*) filter (where last <> round(last)) last_meio,
    count(*) filter (where (bid::bigint %% 5) <> 0) bid_fora,
    count(*) filter (where (ask::bigint %% 5) <> 0) ask_fora,
    count(*) filter (where (last::bigint %% 5) <> 0) last_fora
  from tick where symbol=%s and ts between %s and %s""", (SYM, INI, FIM))
tot, bm, am, lm, bf, af, lf = cur.fetchone()
print(f"\nJANELA COMPLETA ({INI[11:16]} - {FIM[11:16]}, 18/11)")
print(f"  linhas.................. {tot}")
print(f"  bid com meio ponto...... {bm}  ({100*bm/tot:.0f}%)")
print(f"  ask com meio ponto...... {am}  ({100*am/tot:.0f}%)")
print(f"  last com meio ponto..... {lm}  ({100*lm/tot:.0f}%)")
print(f"  bid fora da grade de 5.. {bf}")
print(f"  ask fora da grade de 5.. {af}")
print(f"  last fora da grade de 5. {lf}")

print("""
  [DIAGNOSTICO] NAO sao 128 ticks pontuais com erro. E a JANELA INTEIRA:
                todo bid e ask tem fracao de 0,5 pt durante ~67 s.
                O feed reportou em sub-tick. Os 128 "last fora da grade"
                sao consequencia, nao causa.
  [CAUSA PROVAVEL] mudanca temporaria de resolucao no servidor/ponte MT5,
                ou leitura de instrumento com tick size diferente.
  [POR QUE IMPORTA] Nesse intervalo o spread calculado (ask-bid) continua
                valido (5,0), mas o PRECO absoluto nao casa com a grade do
                WIN. Qualquer referencia (POC/HVN) construida aqui fica
                deslocada meio ponto.""")

# ── os 128 last fora da grade
cur.execute(f"""
  select ts, time_msc, bid, ask, last, volume, lado_inferido
  from tick where symbol=%s and (last::bigint %% 5) <> 0 order by ts""", (SYM,))
linhas = cur.fetchall()
print(f"\n\nTICKS COM `last` FORA DA GRADE (excluidos da analise): {len(linhas)}")
if linhas:
    t0, t1 = linhas[0][0], linhas[-1][0]
    precos = [r[4] for r in linhas]
    print(f"  janela......: {t0:%H:%M:%S} .. {t1:%H:%M:%S} ({(t1-t0).total_seconds():.1f} s)")
    print(f"  faixa.......: {min(precos):.1f} .. {max(precos):.1f}")
    print(f"  volume......: {sum(r[5] for r in linhas):.0f} contratos")

    with open(CSV, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ts", "time_msc", "bid", "ask", "last", "volume",
                    "lado_inferido", "motivo", "tratamento"])
        for r in linhas:
            w.writerow([*r, "last_fora_grade_5",
                        "excluido da analise; janela preservada neste CSV"])
    print(f"  CSV.........: {CSV}")

# ── impacto
cur.execute(f"""
  select (ts at time zone '{TZ}')::date d, count(*), sum(volume)
  from tick where symbol=%s and (last::bigint %% 5)=0
    and (ts at time zone '{TZ}')::date in ('2026-11-16','2026-11-17','2026-11-18')
  group by 1 order by 1""", (SYM,))
print("\nIMPACTO SOBRE A AMOSTRA")
print(f"  {'dia':12s} {'ticks validos':>14s} {'volume valido':>14s}")
tot_n = tot_v = 0
for d, n, v in cur.fetchall():
    print(f"  {str(d):12s} {n:>14,} {int(v):>14,}")
    tot_n += n
    tot_v += v
print(f"  {'TOTAL':12s} {tot_n:>14,} {tot_v:>14,}")
print(f"\n  excluidos...: {len(linhas)} ticks ({100*len(linhas)/(tot_n+len(linhas)):.3f}%)")
print(f"  volume excluido: {sum(r[5] for r in linhas):.0f} de {tot_v+sum(r[5] for r in linhas):,} "
      f"({100*sum(r[5] for r in linhas)/(tot_v+sum(r[5] for r in linhas)):.3f}%)")

print("""
DECISAO DOCUMENTADA
    1. Os 128 ticks NAO sao corrigidos nem arredondados. Sao EXCLUIDOS pelo
       filtro `last % 5 = 0` e preservados no CSV.
    2. A JANELA INTEIRA (14:45:03-14:46:10) e marcada como contaminada por
       resolucao 0,5 pt. Se o book ou o delta do intervalo forem usados na
       Etapa 3, essa janela deve ser descartada tambem — o preco absoluto
       dela nao esta na grade do WIN.
    3. Impacto na amostra: 0,029% dos ticks. Desprezivel para o perfil diario,
       mas NAO desprezivel se o evento investigado for intraday naquele horario.
""")
cn.close()
