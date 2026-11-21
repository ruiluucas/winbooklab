# Fase 1 — Relatório de execução

**Data:** 21/11/2026 · **Commit:** `dee67de`

---

## Placar

| tarefa | status | evidência |
|---|---|---|
| **1. Virada de dia** | ✅ feito | 6 testes novos, todos passando |
| **2. Hot path O(1)** | ✅ feito | 3 `del [0]` eliminados |
| **3. Unificar `estrategia.py`** | ⚠️ **PARADO** | divergência real de lógica — ver abaixo |
| **4. Instrumentação** | ✅ feito | RTT medido: 979 ns / 2.011 ns |
| **5. Schema + compressão** | ✅ feito | 98,6% / 98,9% de redução |

**Testes:** Python **180 passed / 3 failed** (era 174/3; as 3 são `pydantic_core`, pré-existentes) · TypeScript **127/127**, `tsc` limpo.

---

## Tarefa 3 — por que parei

**A premissa da tarefa não se confirmou.** O pedido dizia "faça `estrategia.py`
importar as funções puras de `dominio/a9.py`". Isso só é seguro se as duas
implementações forem iguais. **Não são.**

```python
# estrategia.py:47-49          # a9.py:38-40
tend = 0                       tend = 1
...
if tend >= 0:                  if tend > 0:
```

Medido no fixture `mids_dia_completo.json` (83.114 mids), rodando lado a lado
com o JS de referência:

| versão | pernadas | p60 | p30 |
|---|---|---|---|
| **JS** (`estrategia.js`) | **245** | 100,0 | 70,0 |
| **legado** (`estrategia.py`) | **245** ✅ | 100,0 | 70,0 |
| **domínio** (`a9.py`) | **339** ❌ | 100,0 | 70,0 |

- O **legado é fiel ao JS**. O **domínio corrige o defeito** e produz 38% mais pernadas.
- `p60`/`p30` coincidem **neste fixture**, mas o próprio docstring do `zigzag`
  avisa que isso é acidente: *"245 pernadas contra 339 de um zigzag de direção
  explícita (-28%), mas p60/p30/mediana IDÊNTICOS... como o A9 só usa os
  percentis, a decisão não muda com o dado de hoje"*.

**Por que isso bloqueia:** `test_referencia_a9.py` congela números do **domínio**
(16/11 = 474 pernadas). `test_paridade_js.py` valida o **legado** contra o JS
(245). Os dois passam hoje porque medem arquivos diferentes. Unificar para
qualquer lado quebra um dos dois — e muda o histórico de resultados.

**O que preciso do Rui:** qual é a fonte de verdade?

- **(a)** o JS/legado — fiel ao que foi validado, mantém o defeito;
- **(b)** o domínio — corrigido, mas invalida os números congelados.

Nenhum teste foi afrouxado para "passar". O código ficou como estava.

---

## O que mudou, arquivo por arquivo

### `aplicacao/coletar_snapshot.py`
- `EstadoDeMercado.data_pregao_atual: date | None`, `fechamento_d_anterior`
- `vira_o_dia(data) -> bool`: guarda fechamento, limpa `mids`/`ticks`/`agregado`
- `mids`/`ticks`/`latencias_ms` → `deque(maxlen=...)`
- `ColetarSnapshot._vira_se_preciso()`: chama a virada e `sessao.zera_dia()`

### `aplicacao/sessao.py`
- `zera_dia()`: limpa janelas/zonas/pernadas/alvo/stop/sigma, **preserva `trades`**

### `adaptadores/mt5.py`
- `ler_book`/`ler_tick`: `t0 = perf_counter_ns()` → `t1`, gravam `t_recv_ns`,
  `t_ponte_ns`, `t_commit_ns`, `rtt_ponte_ns = t1 - t0`

### `adaptadores/coletor.py`
- removido o `del latencias_ms[0]` (o teto agora é do `deque`)

### `banco.py`
- `empurra_book`/`empurra_tick`: `t_commit_ns` do domínio se > 0, senão o
  instante do empilhamento

### `core/sql/01-schema.sql`
- `+versao` em `tick` e `book`
- `+CREATE TABLE instrumentacao` (antes só existia em `banco.py`)
- `+compressão`: `segmentby` e `orderby` conforme especificado, política 2 dias

### `core/tests/test_virada_dia.py` (novo, 6 testes)
1. estado limpa na virada
2. fechamento de D−1 preservado
3. sessão zera (zonas/pernadas/alvo/stop)
4. mesmo dia **não** zera
5. `trades` sobrevivem
6. **tick** também dispara a virada (cenário 19/11: só a fita chegou)

---

## Medições reais (não estimativa)

**Compressão** — banco de teste, 50 mil linhas cada, 5 dias atrás:

| tabela | antes | depois | redução |
|---|---|---|---|
| `tick` | 8,4 MB | 120 kB | **98,6%** |
| `book` | 7,7 MB | 88 kB | **98,9%** |

Leitura intacta: 49.996 linhas em ambas depois de comprimir.

**Instrumentação** — `FonteMT5` com cliente stub:

```
book: t_recv=79649464576709  t_ponte=…709  commit=…709  rtt=979 ns
tick: t_recv=79649464593902  t_ponte=…902  commit=…902  rtt=2011 ns
```

**Banco de produção** após aplicar o DDL: `tick` 513.441 · `book` 3.369.215 ·
`book_delta_v2` 1.946.778 · `book_seg` 10.346 — todos intactos.

---

## Correção ao manual

O manual (`MANUAL_ESTADO_ATUAL.md` §7.2.8) dizia "6 colunas de instrumentação
nunca preenchidas". A causa **não era o schema**: era o adaptador nunca
preencher o campo no domínio. `versao` já funcionava — o zero no banco é dado
anterior a 20/11, não bug.

---

## Próximo turno (Fase 2 sugerida)

1. **Decidir (a) ou (b)** da Tarefa 3 — bloqueia unificação.
2. Popular `instrumentacao` no `Coletor` (tabela criada, ainda sem produtor).
3. `arquiva()` copia 20 mil ticks sob lock a 5 Hz — candidato a próximo gargalo.
