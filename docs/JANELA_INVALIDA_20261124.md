# Dia 24/11/2026 — janela inválida declarada

**Motivo:** bateria do notebook acabou. A máquina dormiu e o MT5/bridge caiu.

## Buraco conhecido (EXCLUIR das análises)

| Campo | Valor |
|---|---|
| Último tick antes | `2026-11-24 09:47:57.137 -03` |
| Primeiro tick depois | `2026-11-24 10:30:50.708 -03` |
| Duração | **42 min 53 s** |
| Book | mesma janela (09:47:58 → 10:30:50) |

Evidência no log do `wbl-core`:
- `10:25:27` core reinicia;
- `10:25:28` `ponte fora: conexao 127.0.0.1:18812: Connection refused` (MT5 caído);
- `10:30:36` `sinal 15 recebido` (encerramento);
- `10:30:47` sobe de novo e volta a coletar.

**Causa raiz:** queda de energia (bateria), não bug de software.

## Dados válidos de hoje (24/11)

Filtro SQL usado:

```sql
WHERE ts::date = current_date
  AND (ts < '2026-11-24 09:48' OR ts >= '2026-11-24 10:30')
```

| Hora | Ticks | Volume | min | max | média | com flag |
|---|---|---|---|---|---|---|
| 09:00 | 292.846 | 967.141 | 165.220 | 167.020 | 165.977,0 | 292.846 |
| 10:00 | 245.315 | 855.780 | 166.425 | 168.330 | 167.361,0 | 245.315 |
| 11:00 | 523.294 | 1.856.514 | 167.445 | 168.920 | 168.054,6 | 523.294 |
| 12:00 (até 12:08) | 79.387 | 282.414 | 167.680 | 168.410 | 168.050,3 | 79.387 |

- **tick total:** 1.140.842
- **book total:** 954.570
- **flags_tick:** 100% preenchido (nenhum zero) — agressão nativa ativa o dia inteiro.

## Regra operacional

Manter o notebook **na tomada** durante a coleta. Se cair, declarar a janela aqui
antes de qualquer análise — não preencher nem interpolar.
