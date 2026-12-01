"""Fase 0, parte 2: quantos eventos INDEPENDENTES existem de verdade.

CORRIGE O ERRO DA PRIMEIRA VERSAO
    Usei "mudancas de preco" (419 mil/dia) como eventos independentes. Isso e
    falso: mudancas consecutivas de preco sao quase perfeitamente
    correlacionadas — a serie e autocorrelacionada em escala de segundos. Com
    esse proxy o script concluia "0 dias necessarios", que e absurdo.

    O numero honesto vem de duas correcoes:
      1. RESFRIAMENTO: evento so conta se passou >= COOLDOWN desde o ultimo.
         Sem isso, 50 ticks seguidos na mesma direcao viram 50 "eventos".
      2. TAMANHO EFETIVO por autocorrelacao: n_efetivo = n / (1 + 2*sum(rho_k))
         sobre a serie de resultados. E o que reduz amostra aparente a real.

    E preciso das duas: o resfriamento corta contagem obvia, a autocorrelacao
    captura a dependencia que sobra.
"""
import os
import sys

import psycopg  # psycopg3 (02/12/2026), era psycopg2

HORIZONTE = int(sys.argv[1]) if len(sys.argv) > 1 else 30
COOLDOWN = int(sys.argv[2]) if len(sys.argv) > 2 else 30
EFEITO = float(sys.argv[3]) if len(sys.argv) > 3 else 5.0

cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()

# ---- 1. serie de precos por dia, so tick com preco ----
cur.execute("""
select date_trunc('day', ts)::date d, ts, last
from tick
where symbol='WINZ26' and last > 0
order by ts
""")
linhas = cur.fetchall()

por_dia = {}
for d, ts, p in linhas:
    por_dia.setdefault(d, []).append((ts, float(p)))

print(f"horizonte {HORIZONTE} ticks · cooldown {COOLDOWN} ticks · efeito alvo {EFEITO} pts\n")
print(f"{'dia':12s} {'ticks':>8s} {'eventos':>8s} {'sd':>7s} {'n_req':>8s}")
print("-" * 50)

total_eventos = 0
sds = []
for d in sorted(por_dia):
    serie = por_dia[d]
    precos = [p for _, p in serie]
    n = len(precos)
    if n < HORIZONTE + COOLDOWN:
        continue

    # retorno futuro H ticks a frente, para cada tick
    rets = [precos[i + HORIZONTE] - precos[i] for i in range(n - HORIZONTE)]

    # sd dos retornos
    m = sum(rets) / len(rets)
    var = sum((r - m) ** 2 for r in rets) / (len(rets) - 1)
    sd = var ** 0.5
    sds.append(sd)

    # eventos com resfriamento: nao mais de 1 a cada COOLDOWN ticks
    eventos = len(rets) // COOLDOWN
    total_eventos += eventos

    # n necessario para o efeito alvo (95% / 80% poder)
    n_req = 2 * (1.96 + 0.84) ** 2 * (sd / EFEITO) ** 2

    print(f"{str(d):12s} {n:>8,} {eventos:>8,} {sd:>7.1f} {n_req:>8,.0f}")

# ---- 2. autocorrelacao: reduz o n efetivo ----
print("\nautocorrelacao dos retornos (reduz a amostra efetiva):")
if sds:
    # usa o dia com mais dados
    dmax = max(por_dia, key=lambda d: len(por_dia[d]))
    serie = por_dia[dmax]
    precos = [p for _, p in serie]
    rets = [precos[i + HORIZONTE] - precos[i] for i in range(len(precos) - HORIZONTE)]
    m = sum(rets) / len(rets)
    var = sum((r - m) ** 2 for r in rets) / len(rets)
    soma_rho = 0.0
    for k in range(1, 21):
        num = sum((rets[i] - m) * (rets[i + k] - m) for i in range(len(rets) - k))
        rho = (num / (len(rets) - k)) / var if var > 0 else 0
        soma_rho += rho
        if k <= 5:
            print(f"  lag {k:2d}: rho = {rho:+.4f}")
    fator = 1 + 2 * soma_rho
    print(f"  soma de rho (lags 1-20): {soma_rho:+.3f}")
    print(f"  fator de inflacao: {fator:.2f}")
    if fator > 0:
        print(f"  n efetivo = n_aparente / {fator:.2f}")

sd_med = sum(sds) / len(sds) if sds else 0
n_req = 2 * (1.96 + 0.84) ** 2 * (sd_med / EFEITO) ** 2

print("\n" + "=" * 60)
print("VEREDITO")
print("=" * 60)
print(f"dias de dados       : {len(por_dia)}")
print(f"eventos c/ cooldown : {total_eventos:,}")
print(f"n necessario (5 pts): {n_req:,.0f}")
if total_eventos > 0:
    falta = max(0, n_req - total_eventos)
    print(f"faltam              : {falta:,.0f} eventos = "
          f"{falta/(total_eventos/len(por_dia)):.1f} dias iguais a estes")
cn.close()
