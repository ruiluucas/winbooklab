# Checklist de coleta — a partir de 23/11

**Motivo:** os 3 dias atuais dão n_eff ≈ 116. Para detectar um edge de 7,6 pts
com 80% de poder são necessários ~21 dias. **Mais horas no mesmo dia não
resolvem** — a autocorrelação intra-dia é 0,989.

---

## Regra de ouro

> **Menos horas por dia, mais dias.**

| plano | n_eff estimado |
|---|---|
| 28 h em 6 dias | ~180 |
| **1-2 h/dia em 21-28 dias** | **~600-900** |

Coletar **10:00-12:00** (a manhã que você mencionou é a melhor escolha: liquidez
alta, sem o ruído do meio-dia e sem a distorção do fechamento).

---

## Antes de abrir o mercado (segunda, antes das 10:00)

```bash
cd ~/Projetos/winbooklab

# 1. MT5 aberto no Lutris (terminal64.exe rodando)
# 2. Subir a stack
./scripts/start.sh --no-app      # sobe mt5 + db + core
./scripts/start.sh --status      # conferir os 3 serviços
```

- [ ] `mt5` running (healthcheck em :8001)
- [ ] `db` running (TimescaleDB :5435)
- [ ] `core` running (WebSocket :8765)

## Validação nos primeiros 2 minutos

- [ ] `versao` nas linhas novas **não é nula** (o commit `81fe6b4` gravou versão
      em cada linha — se ainda vier nulo, o coletor rodando é o antigo)
- [ ] **book E tick chegando juntos** — é o critério que matou o dia 19/11

```bash
docker exec wbl-db psql -U postgres -d mercado -c "
with b as (select distinct date_trunc('second', ts) s from book
           where symbol='WINZ26' and ts > now() - interval '2 min'),
     t as (select distinct date_trunc('second', ts) s from tick
           where symbol='WINZ26' and ts > now() - interval '2 min')
select (select count(*) from b) seg_book,
       (select count(*) from t) seg_tick,
       (select count(*) from b join t using (s)) seg_ambos;"
```

- [ ] `seg_ambos` ≥ 90% de `seg_book`
- [ ] spread mediano próximo de 5 (se vier negativo ou 0, o bug de agregação
      voltou)

## Durante a coleta (10:00-12:00)

- [ ] Não mexer na máquina além do necessário (o MT5 via Wine é sensível)
- [ ] Registrar hora de início e fim

## Depois (12:00)

```bash
./scripts/stop.sh
```

Depois exportar e verificar:

```bash
export WBL_RESEARCH_DSN="postgresql://postgres:...@127.0.0.1:5435/mercado"
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python research/exporta_replay.py \
    --dias <dia> --bloco-min 30
```

- [ ] Book cruzado = **0%** (o exportador já corrige, mas confira)
- [ ] Trades reancorados (os que têm book no instante)
- [ ] Cobertura do bloco ≥ 90%

---

## O que fazer a cada 5 dias de coleta

```bash
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python research/etapa12_teto.py
```

Ler só duas coisas:

| métrica | o que significa |
|---|---|
| **R²** | se continuar **negativo**, order flow de 1 s segue sem sinal linear |
| **n_eff** | quando chegar a ~600, há poder para testar 7,6 pts |

**Regra de abandono:** se em **20 dias** o R² continuar ≤ 0 e o IC de rank
seguir dentro de ±0,02, a linha de order flow de 1 s no WIN está encerrada por
construção — e aí migrar para:

1. correlação e lead/lag com ativo correlato (dólar, EWZ, futuro de índice)
2. base IBOV/WIN e calendário
3. opções só se o spread de 35% for resolvido

---

## Se o MT5 não abrir segunda

Não force. Registre o motivo e repita no dia seguinte. Coleta perdida não se
recupera — e coletar com o feed degradado é pior que não coletar, como o dia
19/11 mostrou (821 snapshots de book em 7 h, 74% after-market).
