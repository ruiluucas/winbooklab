# ETAPA 6 — Plano técnico de instrumentação

**Data:** 20/11/2026 · **Status:** aguardando aprovação · **Coletor NÃO modificado**

---

## 0. O que já foi feito (sem tocar no coletor)

| item | status |
|---|---|
| Auditoria do caminho do `t_recv_ns` | **concluída — causa raiz identificada** |
| Relatório automático de qualidade | **pronto e rodando** (`research/etapa6_qualidade.py`) |
| Registro dos negativos no PLACAR | **feito** (11 hipóteses + 5 regras permanentes) |
| Coletor modificado | **NÃO** — aguardando aprovação |

---

## 1. Onde a informação se perde

### 1.1 Causa raiz — encontrada

O `t_recv_ns` **é capturado corretamente**. Perde-se no INSERT.

| etapa | arquivo:linha | `t_recv_ns` presente? |
|---|---|---|
| 1. MT5 responde | (dentro do Wine) | — |
| 2. Leitura da ponte | `adaptadores/mt5.py:99` | ✅ `t_recv_ns=_agora_ns()` |
| 3. Objeto de domínio | `dominio/mercado.py:83` | ✅ campo existe |
| 4. Adapter p/ gravador | `adaptadores/postgres.py:109` | ✅ `self.t_recv_ns = t.t_recv_ns` |
| 5. **INSERT** | **`banco.py:35-36`** | ❌ **AUSENTE** |

```python
# banco.py:35-36 — o INSERT atual
"tick": ("INSERT INTO tick (ts,symbol,time_msc,bid,ask,last,volume,"
         "lado_inferido,versao) VALUES %s"),
#                               ↑ t_recv_ns não está aqui
```

```python
# banco.py:152-156 — a tupla até carrega o valor, mas o INSERT o ignora
def empurra_tick(self, tk):
    self._empurra_arquivo([
        (tk.ts, tk.sym, tk.time_msc, tk.bid, tk.ask, tk.last, tk.volume,
         tk.lado, self.versao)      # 9 valores para 9 colunas — coerente, mas sem t_recv_ns
    ])
```

**A coluna existe na tabela** (`core/sql/01-schema.sql:31`) mas nunca é preenchida.

### 1.2 Segundo problema — `book` não tem o campo

| tabela | `t_recv_ns` |
|---|---|
| `tick` | coluna existe, valor nunca gravado |
| **`book`** | **coluna não existe** |

O `Snapshot` de domínio **tem** o campo (`mercado.py:27`, preenchido em
`mt5.py:85`), mas nem o schema nem o INSERT o carregam. Sem ele, não há como
medir latência do book — e o book é o que define o spread e a liquidez.

### 1.3 Terceiro problema — não há timestamp na ponte

Hoje o `ts` é gerado em `mt5.py:85/96` com `datetime.now(BRT)`, **depois** que o
RPyC já retornou. Não existe marca de quando o MT5 de fato respondeu nem de
quando a ponte recebeu.

**A cadeia real é:**

```
MT5 (Wine)                Ponte Python (Wine)          Coletor (Linux)       Postgres
   t_mt5  ──── RPyC ────▶  t_ponte  ──── TCP ────▶  t_recv  ──── INSERT ───▶ t_commit
     ?                      ?                       agora(BRT)              ?
```

Só `t_recv` existe. Os outros três são desconhecidos.

### 1.4 O que o MT5 entrega que já ignoramos

`symbol_info_tick()` devolve, além de bid/ask/last/volume:
- `time` — horário do último tick **em segundos** (não ms)
- `time_msc` — horário em ms (já gravamos)
- `volume_real` — volume real (já gravamos)
- `flags` — flags do tick
- `bid`/`ask`/`last` **do último negócio**, não do instante da chamada

**`[LIMITAÇÃO IMPORTANTE]`** `symbol_info_tick` devolve o **último tick disponível**,
não um fluxo. Cada chamada é um *polling*. Se dois ticks ocorrerem entre duas
chamadas, **um é perdido**. Isso não é instrumentação — é arquitetura de coleta.

---

## 2. Plano de instrumentação — 4 marcas temporais

### 2.1 Campo proposto

| campo | tipo | onde é gerado | formato |
|---|---|---|---|
| `t_mt5_ms` | bigint | `tick.time_msc` do MT5 | hora do servidor, ms |
| `t_ponte_ns` | bigint | na ponte, ao serializar | `time.time_ns()`, monotônico |
| `t_recv_ns` | bigint | no coletor, ao receber | `time.time_ns()`, monotônico |
| `t_commit_ns` | bigint | após o `COPY`/`INSERT` | `time.time_ns()` |

**Preservação obrigatória:** `time_msc`, `bid`, `ask`, `last`, `volume`,
`volume_real`, `flags` cru ficam **intactos**. Nada é sobrescrito.

### 2.2 O problema dos relógios

**Nunca comparar `time.time_ns()` com `time_msc` diretamente** — são relógios
diferentes, de máquinas diferentes, em fusos diferentes (já erramos nisso: o
`time_msc` está 180 min adiantado porque é hora do servidor).

| comparação | válida? | como fazer |
|---|---|---|
| `t_ponte_ns` − `t_recv_ns` | ✅ sim | mesmo relógio monotônico? **não** — ver abaixo |
| `t_recv_ns` − `t_commit_ns` | ✅ sim | mesmo processo, mesmo `clock_gettime` |
| `t_mt5_ms` − `t_ponte_ns` | ❌ **não** | relógios distintos, máquinas distintas |
| `ts` (BRT) − `time_msc` | ⚠️ só fuso | 180 min constante, não latência |

**`[PROBLEMA]` A ponte roda dentro do Wine, em outra máquina/namespace.**
`time.time_ns()` da ponte e do coletor **não são o mesmo relógio.** Para medir
atraso entre eles é preciso ou (a) sincronizar via NTP e registrar o *offset*
medido, ou (b) fazer um *ping* RPyC de ida e volta e usar metade como estimativa.

**Recomendação:** implementar (b) — medir RTT da ponte a cada N segundos, gravar
em tabela separada `instrumentacao`, e reportar a latência como
`RTT/2 ± variância`. É honesto e não exige privilégio de root.

### 2.3 Schema proposto

```sql
-- tick: 4 colunas novas, todas NULLABLE (não quebra dado antigo)
ALTER TABLE tick ADD COLUMN IF NOT EXISTS t_ponte_ns  bigint;
ALTER TABLE tick ADD COLUMN IF NOT EXISTS t_commit_ns bigint;
ALTER TABLE tick ADD COLUMN IF NOT EXISTS rtt_ponte_ns bigint;
ALTER TABLE tick ADD COLUMN IF NOT EXISTS flags_tick  integer;
-- t_recv_ns e time_msc já existem

-- book: mesmas colunas + t_recv_ns que hoje falta
ALTER TABLE book ADD COLUMN IF NOT EXISTS t_recv_ns   bigint;
ALTER TABLE book ADD COLUMN IF NOT EXISTS t_ponte_ns  bigint;
ALTER TABLE book ADD COLUMN IF NOT EXISTS t_commit_ns bigint;
ALTER TABLE book ADD COLUMN IF NOT EXISTS rtt_ponte_ns bigint;

-- tabela de saúde da instrumentação (1 linha por minuto)
CREATE TABLE IF NOT EXISTS instrumentacao (
  ts             timestamptz NOT NULL,
  symbol         text NOT NULL,
  rtt_ponte_ns   bigint,        -- RTT medido no minuto
  rtt_p50_ns     bigint,
  rtt_p99_ns     bigint,
  offset_relogio_ns bigint,     -- estimativa de diferença de relógio
  ticks_no_minuto integer,
  snaps_no_minuto integer,
  gaps_acima_1s  integer,
  versao         text,
  PRIMARY KEY (ts, symbol)
);
```

**Nada disso altera dado existente.** Todas as colunas são `NULLABLE`; linhas
antigas ficam com `NULL`, que é a verdade (não sabíamos).

### 2.4 Mudanças de código — mínimas e cirúrgicas

| arquivo | mudança | linhas |
|---|---|---|
| `banco.py:35-36` | adicionar `t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns,flags_tick` ao INSERT | 1 |
| `banco.py:152-156` | incluir os valores na tupla | 1 |
| `banco.py:147-150` | idem para `empurra_book` | 1 |
| `mt5.py:88-99` | capturar `flags` e `t_ponte_ns` | ~3 |
| `mt5_cliente.py:209-213` | medir RTT ao redor de `_chama` | ~3 |
| `core/sql/01-schema.sql` | bloco DDL acima | +20 |

**Total: ~30 linhas.** Não é refatoração; é completar o que já estava projetado.

---

## 3. Reconstrução da execução — o que é possível e o que não é

### 3.1 Os preços disponíveis

| preço | existe? | fonte |
|---|---|---|
| mid teórico | ✅ | (bid+ask)/2 do snapshot |
| last negociado | ✅ | `tick.last` |
| bid disponível | ✅ | `book.lado=2, nivel=0` |
| ask disponível | ✅ | `book.lado=1, nivel=0` |
| preço de entrada | ⚠️ **estimável, não observado** | ver 3.2 |
| preço de saída | ⚠️ idem | |
| slippage | ⚠️ **estimável** | diferença entre esperado e obtido |
| latência | ❌ **não medida hoje** | `t_recv_ns` vazio |
| custos totais | ⚠️ **assumidos** | 7,6–22,6 pts, sem base medida |

### 3.2 Por que "o preço passou pelo nível" não é execução

Você já apontou isso, e é o erro mais comum em backtest de microestrutura.

**Cenário do erro:**
```
t=0   book: bid 171000 / ask 171005     sinal de compra
t=1   book: bid 171005 / ask 171010
      → "o preço passou por 171005, então comprei a 171005"
```
**Falso.** Para comprar a 171005 era preciso que houvesse **venda a mercado
disponível naquele instante**, e a fila de 171005 tinha volume finito. Se a
ordem chega depois, encontra 171010.

### 3.3 Modelo de execução proposto (3 níveis de honestidade)

| nível | modelo | o que assume | uso |
|---|---|---|---|
| **L0 — otimista** | entra no mid, sai no mid | liquidez infinita, zero spread | **proibido** para P&L |
| **L1 — cruzamento** | compra paga `ask`, venda recebe `bid`; sai pelo lado oposto | liquidez infinita no topo | limite superior |
| **L2 — varredura** | consome níveis do ladder até completar o volume; preço médio ponderado | usa o book real | realista |
| **L3 — fila** | assume posição na fila (precisa de `book_delta_v2`) | modela reposição | experimental |

**Recomendação: L2 como padrão.** O ladder de 5 níveis já está no banco.

### 3.4 Fórmulas de L2

```
Entrada em compra no instante t, volume Q:
  percorre ask[0], ask[1], ... acumulando volume até Q
  preco_entrada = Σ(preço_i × volume_i) / Σvolume_i
  se Σvolume < Q  ->  execução PARCIAL (registra quanto passou)

Slipapge_entrada = preco_entrada − ask[0]     (≥ 0 sempre)
```

**Latência:** sem `t_recv_ns` preenchido, a única latência que existe hoje é a
do snapshot (mediana 101 ms). Um modelo honesto hoje seria:

```
executa no primeiro snapshot com ts >= t_sinal + latencia_assumida
```
E declarar `latencia_assumida` como **parâmetro**, não como fato.

### 3.5 O que NÃO dá para simular hoje

| item | por quê |
|---|---|
| fila real (posição na ordem) | sem identificador de ordem |
| cancelamento vs execução | `book_delta_v2` não distingue (Etapa 4) |
| slippage real | sem latência medida |
| execução parcial por prioridade de fila | sem dado de ordem |

---

## 4. Relatório de qualidade — já implementado

`research/etapa6_qualidade.py`. Roda sem modificar nada.

**Resultado atual (5 sessões):**

| sessão | ticks | snaps | %tick | %book | gap max | fora grade | %recv | veredito |
|---|---|---|---|---|---|---|---|---|
| 16/11 | 219.863 | 169.183 | 85% | 86% | 1049 s | 0 | 0% | restrição |
| 17/11 | 107.450 | 79.699 | **27%** | **41%** | 1848 s | 0 | 0% | restrição |
| 18/11 | 116.421 | 83.152 | **44%** | 44% | 2590 s | **128** | 0% | restrição |
| 19/11 | 69.629 | 4.882 | **8%** | **42%** | 21.528 s | 0 | 0% | restrição |
| 20/11 | 78 | 0 | 19% | 0% | 64 s | 0 | 0% | restrição |

**Nenhuma sessão passa.** A restrição comum a todas: `t_recv_ns` = 0%.

### 4.1 O gap de 21.528 s em 19/11

5,9 horas sem tick. Confirma o que já sabíamos: o book morreu e a fita seguiu
por outro caminho, ou a coleta parou de fato.

### 4.2 Testes de integridade propostos (para o CI)

| teste | o que verifica |
|---|---|
| `test_t_recv_preenchido` | todo tick novo tem `t_recv_ns > 0` |
| `test_monotonicidade` | `t_recv_ns` nunca decresce no mesmo processo |
| `test_book_tem_recv` | todo snapshot novo tem `t_recv_ns` |
| `test_grade_de_5` | `last % 5 == 0` (falha se aparecer meio ponto) |
| `test_book_simetrico` | ambos os lados têm níveis 0–4 |
| `test_spread_nao_cruzado` | `ask > bid` em todo snapshot |
| `test_versao_presente` | toda linha nova tem `versao` não-nulo |
| `test_schema_completo` | nº de colunas no INSERT == nº de valores |

O último é o que teria pegado o bug do `t_recv_ns` na origem.

---

## 5. Sequência de implementação proposta

| fase | o que | bloqueia o quê |
|---|---|---|
| **F1** | DDL + INSERT completo + teste `test_schema_completo` | habilita medir latência |
| **F2** | `flags`, `t_ponte_ns`, `RTT` e tabela `instrumentacao` | habilita latência ponta-a-ponta |
| **F3** | simulador L2 sobre o ladder | habilita P&L honesto |
| **F4** | testes de integridade no CI | impede regressão |
| **F5** | 10 sessões de coleta | **só então** reavaliar hipóteses |

**F1 é 1 linha de SQL + 1 de Python.** É o que destrava tudo.

---

## 6. Riscos e pontos de decisão

| risco | mitigação |
|---|---|
| Alterar o INSERT quebra o coletor em produção | `t_recv_ns` é NULLABLE; tupla passa de 9→14 valores numa única ordem; teste de schema no CI |
| RTT da ponte medido errado (Wine) | registrar offset junto; não usar para afirmar latência absoluta |
| `symbol_info_tick` é polling, não stream | **declarar isso em qualquer análise futura** — perda de tick entre chamadas é estrutural |
| Custo continua assumido após instrumentar | F2 mede latência, **não** custo de corretagem. Custo de B3 é tabelado e precisa ser parametrizado separadamente |

---

## 7. O que preciso de você para prosseguir

1. **Aprovar o DDL (seção 2.3)** — todas as colunas NULLABLE, dado antigo intacto.
2. **Aprovar a mudança do INSERT (F1)** — é a única que toca código de produção.
3. **Decidir sobre o modelo de execução** — sugiro **L2 (varredura do ladder)** como
   padrão e guardar L1 como limite superior.
4. **Confirmar que posso adicionar os testes de integridade** ao CI.

Nada foi modificado. O coletor está como estava.

---

## 8. Artefatos desta etapa

| arquivo | conteúdo |
|---|---|
| `research/etapa6_qualidade.py` | relatório de qualidade (pronto) |
| `~/Projetos/quant-lab/PLACAR.md` | negativos + 5 regras permanentes (registrado) |
| `research/ETAPA6_PLANO_INSTRUMENTACAO.md` | este plano |
