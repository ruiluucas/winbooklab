# ETAPA 6 — Implementação da instrumentação (entrega)

**Data:** 20/11/2026 · **Status:** implementado e verificado · **Validação de campo:** pendente (próxima sessão)

---

## 0. Escopo respeitado

| autorizado | feito |
|---|---|
| DDL com colunas nullable | ✅ |
| Preservar dados históricos | ✅ 513.441 ticks + 3.369.155 linhas de book intactos |
| Corrigir INSERT de tick (`t_recv_ns`) | ✅ |
| Instrumentar book com timestamps próprios | ✅ 4 colunas novas |
| Testes de integridade no CI | ✅ 26 testes novos |

| proibido | respeitado |
|---|---|
| Refatorar o coletor | ✅ `coletor.py` intocado |
| Trocar o mecanismo de captura | ✅ `mt5_cliente.py`, `adaptadores/mt5.py` intocados |
| Alterar lógica de reconexão | ✅ `infra/wiring.py` intocado |
| Alterar a estratégia | ✅ `estrategia.py` intocado |

```bash
$ git diff --stat -- core/python/winbookcore/coletor.py \
    core/python/winbookcore/infra/wiring.py \
    core/python/winbookcore/mt5_cliente.py \
    core/python/winbookcore/adaptadores/mt5.py \
    core/python/winbookcore/estrategia.py
(vazio)
```

---

## 1. Diff completo

```
 core/python/winbookcore/adaptadores/postgres.py |  7 ++-
 core/python/winbookcore/banco.py                | 77 ++++++++++++++++++++-----
 core/python/winbookcore/dominio/mercado.py      | 12 ++++
 core/sql/01-schema.sql                          | 26 ++++++++-
 core/tests/test_gravador.py                     |  9 ++-
 5 files changed, 112 insertions(+), 19 deletions(-)
+ core/tests/test_schema_insert.py (novo, 10.8 KB)
```

### 1.1 `dominio/mercado.py` — campos com default 0

```python
# Tick
t_recv_ns: int = 0
t_ponte_ns: int = 0      # relogio da PONTE (Wine) ao serializar o tick
t_commit_ns: int = 0     # relogio do COLETOR apos o commit do lote
rtt_ponte_ns: int = 0    # RTT da ultima medicao de ida-e-volta da ponte
flags_tick: int = 0      # `flags` cru do MT5, nao interpretado

# Snapshot
t_ponte_ns: int = 0
t_commit_ns: int = 0
rtt_ponte_ns: int = 0
```

**`0 = não medido`.** Coletor antigo e dado histórico ficam em 0/NULL — que é a
verdade. Nunca inventar valor.

### 1.2 `adaptadores/postgres.py` — transporte

`_TickParaGravador` ganhou os 4 campos em `__slots__` e no `__init__`.
Nenhuma outra mudança.

### 1.3 `banco.py` — o núcleo

**INSERT de tick** (a correção do bug):
```python
# antes — 9 colunas, sem t_recv_ns
"tick": ("INSERT INTO tick (ts,symbol,time_msc,bid,ask,last,volume,"
         "lado_inferido,versao) VALUES %s"),
# depois — 14 colunas
"tick": ("INSERT INTO tick (ts,symbol,time_msc,bid,ask,last,volume,"
         "lado_inferido,versao,t_recv_ns,t_ponte_ns,t_commit_ns,"
         "rtt_ponte_ns,flags_tick) VALUES %s"),
```

**INSERT de book:** 7 → 11 colunas (`t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns`).

**Triagem por largura em `_grava`** — o ponto mais perigoso:
```python
# antes: livros = len 7 · ticks = len 9
# depois:
livros = [r for r in arq if len(r) == 11]
ticks  = [r for r in arq if len(r) == 14]
```
Se isto não mudasse junto, **toda linha desapareceria em silêncio** — o mesmo
padrão de falha do `t_recv_ns`.

**DDL idempotente:** 8 `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` + tabela
`instrumentacao`.

### 1.4 `01-schema.sql` — schema canônico

Mesmas colunas nos `CREATE TABLE` de `tick` e `book`, com o comentário da regra
de relógios (relógios diferentes nunca se subtraem).

---

## 2. Migração aplicada

```sql
ALTER TABLE tick ADD COLUMN IF NOT EXISTS t_ponte_ns   bigint;
ALTER TABLE tick ADD COLUMN IF NOT EXISTS t_commit_ns  bigint;
ALTER TABLE tick ADD COLUMN IF NOT EXISTS rtt_ponte_ns bigint;
ALTER TABLE tick ADD COLUMN IF NOT EXISTS flags_tick   integer;
ALTER TABLE book ADD COLUMN IF NOT EXISTS t_recv_ns    bigint;
ALTER TABLE book ADD COLUMN IF NOT EXISTS t_ponte_ns   bigint;
ALTER TABLE book ADD COLUMN IF NOT EXISTS t_commit_ns  bigint;
ALTER TABLE book ADD COLUMN IF NOT EXISTS rtt_ponte_ns bigint;
CREATE TABLE IF NOT EXISTS instrumentacao (...);
```

**Schema final:**

| tabela | colunas |
|---|---|
| `tick` | ts, symbol, time_msc, bid, ask, last, volume, lado_inferido, t_recv_ns, versao, **t_ponte_ns**, **t_commit_ns**, **rtt_ponte_ns**, **flags_tick** |
| `book` | ts, symbol, lado, nivel, preco, volume, versao, **t_recv_ns**, **t_ponte_ns**, **t_commit_ns**, **rtt_ponte_ns** |
| `instrumentacao` | ts, symbol, rtt_ponte_ns, rtt_p50_ns, rtt_p99_ns, offset_relogio_ns, ticks_no_minuto, snaps_no_minuto, gaps_acima_1s, versao |

**Registro da migração:** durante a aplicação, um `ALTER` ficou bloqueado por
uma consulta minha anterior (`pg_stat_activity` mostrou `wait_event = Lock`).
Cancelei a consulta com `pg_cancel_backend` e reapliquei com
`SET lock_timeout='5s'`. **Nenhuma transação foi abortada e nenhum dado foi
perdido** — confirmado pela contagem posterior.

---

## 3. Testes executados

### 3.1 Testes novos — 26 em `core/tests/test_schema_insert.py`

| grupo | testes | o que garante |
|---|---|---|
| schema × tupla | 3 | nº de colunas do INSERT == largura da tupla |
| coluna presente | 13 | toda coluna pedida está no INSERT |
| sem duplicata/vazia | 2 | vírgula sobrando não passa |
| cadeia completa | 3 | domínio → adapter → INSERT, ponta a ponta |
| defaults | 2 | coletor antigo grava 0 = não medido |
| triagem por largura | 2 | `_grava` conhece as larguras reais |
| valores na tupla | 2 | o VALOR chega, não só a coluna |

```bash
$ ../.venv/bin/python -m pytest tests/test_schema_insert.py -q
26 passed in 0.04s
```

### 3.2 Dois testes antigos corrigidos

`tests/test_gravador.py` construía tuplas à mão com largura antiga
(7 para book, 9 para tick). Como a triagem mudou, elas sumiam. Atualizei os
helpers `_linhas_de_book` e o tick inline em
`test_decisao_malformada_nao_derruba_as_linhas_de_tick`, com comentário
explicando o acoplamento.

**Esses testes são exatamente os que deveriam pegar esse tipo de erro** — e
pegaram.

### 3.3 Suíte completa

```bash
$ ../.venv/bin/python -m pytest tests -q
3 failed, 174 passed, 9 skipped
```

| antes das mudanças | depois |
|---|---|
| 5 failed, 172 passed | **3 failed, 174 passed** |

**As 3 falhas restantes são pré-existentes e ambientais:**
`ModuleNotFoundError: No module named 'pydantic'` no venv — atingem
`test_boot.py` (2) e `test_queda_fluxo.py` (1). **Não têm relação com esta
entrega** e não toquei nesses arquivos.

Ganho líquido: **+2 testes que passam** (os dois de `test_gravador` que eu
consertei ao alinhar a largura).

---

## 4. Teste de ida e volta

`research/etapa6_ida_volta.py` — grava e lê contra o Postgres real, usando um
symbol próprio (`TESTE_IDAVOLTA`) que é removido no fim.

| campo | gravado | lido | |
|---|---|---|---|
| `t_recv_ns` | 1.763.651.234.567.890.001 | idêntico | ✅ |
| `t_ponte_ns` | 1.763.651.234.567.890.002 | idêntico | ✅ |
| `t_commit_ns` | 1.763.651.234.567.890.003 | idêntico | ✅ |
| `rtt_ponte_ns` | 1.763.651.234.567.890.004 | idêntico | ✅ |
| `flags_tick` | 6 | idêntico | ✅ |

Valores **distintos e adjacentes** de propósito: se uma coluna fosse trocada por
outra, a comparação pegaria.

**Book:** 2 níveis gravados, 4 campos preenchidos em ambas as linhas, valores
idênticos. ✅

**Tabela `instrumentacao`:** rtt, p50, p99, offset, ticks, snaps, gaps — todos
idênticos. ✅

```
VEREDITO: TUDO OK
```

---

## 5. Dados antigos intactos

| tabela | linhas | instrumentação |
|---|---|---|
| `tick` WINZ26 | **513.441** | `t_recv_ns` NULL em 513.441 · `t_ponte_ns` NULL em 513.441 |
| `book` WINZ26 | **3.369.155** | `t_recv_ns` NULL em todas |

**NULL = não medido.** É a informação correta: o dado é anterior à
instrumentação.

### 5.1 Uma contagem que precisei explicar

O relatório anterior dizia `book = 3.369.215`; hoje diz `3.369.155`. **Diferença
de 60 linhas.** Investiguei antes de aceitar:

```sql
select count(*) from book;                          -- 3.369.215  (tabela INTEIRA)
select count(*) from book where symbol='WINZ26';    -- 3.369.155
select symbol, count(*) from book where symbol like 'TESTE%' group by 1;
--  TESTE_INTEG_1795123993 | 30
--  TESTE_INTEG_1795123969 | 30
```

Os 60 são linhas de teste de integração **de 19/11**, pré-existentes, de outro
symbol. O número 3.369.215 era o total da tabela, não do WINZ26. **Nada
desapareceu.** A soma por dia fecha exatamente: 1.691.830 + 796.985 + 831.520 +
48.820 = **3.369.155**.

---

## 6. Confirmação: lógica de captura inalterada

| arquivo | o que faz | mudou? |
|---|---|---|
| `coletor.py` | laço de coleta | **não** |
| `mt5_cliente.py` | cliente RPyC, `tick()`, `book()` | **não** |
| `adaptadores/mt5.py` | leitura do MT5, `_agora_ns()` | **não** |
| `infra/wiring.py` | reconexão, vigia, religamento | **não** |
| `estrategia.py` | A9, zigzag, zonas | **não** |

O que mudou é **só a gravação**: o dado que já era capturado agora também é
persistido. Nenhum caminho de leitura do MT5 foi tocado.

**Consequência:** a próxima sessão coleta com o mesmo comportamento de antes,
mas gravando campos que antes eram descartados.

---

## 7. Separação que fica registrada

A partir daqui, quatro coisas distintas, nunca misturadas num mesmo número:

| camada | pergunta que responde | onde se mede |
|---|---|---|
| **1. Qualidade da captura** | o dado chegou, completo e no horário? | `etapa6_qualidade.py`: cobertura, gaps, `t_recv_ns`, versão |
| **2. Qualidade da reconstrução** | o book/tick reconstruído corresponde ao mercado? | spread, simetria de lados, grade de preço, alinhamento tick↔book |
| **3. Qualidade da simulação de execução** | o preço que eu digo que paguei é o que se pagaria? | L1 vs L2, slippage, latência, volume disponível |
| **4. Rentabilidade da estratégia** | dá lucro? | só depois de 1–3 estarem resolvidos |

**Regra:** uma conclusão da camada 4 nunca vale se a camada 1 falhou. Foi
exatamente o que aconteceu antes — o "delta prevê reversão" era camada 4
concluída sobre camada 1 (o `last`) que media a coisa errada.

---

## 8. O que NÃO foi feito (e está pendente)

| item | por quê |
|---|---|
| `t_ponte_ns` preenchido de verdade | exige mudança na ponte — **fora do escopo autorizado** |
| Medição de RTT | idem, e a ponte está fora (mercado fechado) |
| Coleta de `flags_tick` | o coletor precisa ler o campo do MT5 — **próxima etapa** |
| `t_commit_ns` por linha | hoje é por lote; granularidade a decidir |
| Validação de campo | **próxima sessão do mercado**, como combinado |

**Importante:** os campos existem e são graváveis, mas **ficarão em 0/NULL até
o coletor passar a preenchê-los**. Esta entrega é o encanamento, não a água.

---

## 9. Próximo passo

1. **Na próxima sessão:** confirmar que o INSERT não quebrou nada em produção
   (a suíte passa, mas o campo precisa ser validado ao vivo).
2. **Depois:** implementar `t_ponte_ns` e RTT na ponte (F2) — nova aprovação.
3. **Antes de qualquer conclusão nova:** `CopyTicks`/`CopyTicksRange` (item B).
   `symbol_info_tick` é polling: se dois ticks caem entre duas chamadas, um é
   perdido. Nenhum timestamp conserta tick perdido.
4. **Só então:** simulador L2 com latência, volume, consumo do ladder e
   preenchimento parcial.

---

## 10. Artefatos

| arquivo | conteúdo |
|---|---|
| `core/tests/test_schema_insert.py` | 26 testes novos |
| `research/etapa6_ida_volta.py` | teste de ida e volta |
| `research/etapa6_qualidade.py` | relatório por sessão |
| `research/ETAPA6_PLANO_INSTRUMENTACAO.md` | plano aprovado |
| `/tmp/diff_etapa6.txt` | diff completo |

```bash
cd ~/Projetos/winbooklab
export WBL_RESEARCH_DSN="postgresql://postgres:***@127.0.0.1:5435/mercado"

cd core && ../.venv/bin/python -m pytest tests/test_schema_insert.py -q
cd .. && ./.venv/bin/python research/etapa6_ida_volta.py
./.venv/bin/python research/etapa6_qualidade.py
```
