# MANUAL TÉCNICO DE ESTADO ATUAL — WIN Book Lab

**Gerado:** 21/11/2026 · **Commit:** `a054693` · **Banco:** `mercado` @ `127.0.0.1:5435`

Documento de estado factual. Tudo abaixo foi verificado contra o disco e o banco
em 21/11/2026. Onde algo **não existe**, está escrito "NÃO EXISTE" — não foi
descrito como planejado nem como parcial.

**Escala:** 202 arquivos `.py`, 102 `.ts/.tsx`, 7 tabelas no banco.

---

# 1. ÁRVORE DE DIRETÓRIOS E RESPONSABILIDADE

```
winbooklab/
├── bridge/            ponte RPyC rodando DENTRO do Wine (MT5 Windows)
├── core/
│   ├── python/winbookcore/   motor: domínio, portas, aplicação, adaptadores
│   ├── sql/                  DDL TimescaleDB
│   ├── tests/                17 arquivos de teste
│   └── js/                   núcleo JS (legado, ver §7)
├── app/               Electron + React + Vite
├── research/          132 scripts de análise (não é runtime)
├── scripts/           17 scripts de operação (start/stop/auditoria)
└── docs/              esta documentação
```

## 1.1 `bridge/` — 2 arquivos

| arquivo | o que faz hoje |
|---|---|
| `server.py` | Expõe `SlaveService` via RPyC dentro do Wine. Métodos: `market_book_get`, `symbol_info_tick`, `simbolo_info`, `ping`. **Sem lógica de negócio** — só repassa a API do MT5. |
| `requirements.txt` | Dependências da ponte (MetaTrader5, rpyc). |

## 1.2 `core/python/winbookcore/` — 39 arquivos

**Camadas:** `dominio/` (objetos puros) → `portas/` (interfaces) →
`aplicacao/` (casos de uso) → `adaptadores/` (I/O). `compat/` são shims de
retrocompatibilidade.

### Domínio — objetos de valor, imutáveis, sem I/O

| arquivo | o que faz hoje |
|---|---|
| `dominio/mercado.py` | `Snapshot`, `Tick`, `AgregadoSegundo`, `ResultadoOrdem` (dataclasses frozen). |
| `dominio/lado.py` | `Lado` (IntEnum BID=2, ASK=1) e `lado_inferido(bid, ask, last)`. |
| `dominio/a9.py` | `zonas_de()`, `zigzag()`, `amplitude_percentual()`, `decisao_entrada()`. |
| `dominio/tempo.py` | Utilitários de fuso e truncamento de segundo. |
| `dominio/config.py` | `Config` em Pydantic — **único schema com validação de runtime**. |

### Portas — interfaces abstratas

| arquivo | o que faz hoje |
|---|---|
| `portas/fonte_mercado.py` | Protocolo `FonteMercado`: `book()`, `tick()`. |
| `portas/persistencia.py` | Protocolo do gravador: `grava_book()`, `grava_tick()`. |
| `portas/saidas.py` | Protocolo de publicação de estado. |

### Aplicação — casos de uso

| arquivo | o que faz hoje |
|---|---|
| `aplicacao/coletar_snapshot.py` | Orquestra leitura → validação → gravação de um snapshot/tick. |
| `aplicacao/ligar_ponta.py` | Liga a fonte MT5 ao coletor, com reconexão. |
| `aplicacao/sessao.py` | `SessaoA9` — simulação de estratégia sobre ticks históricos. **Gera os números documentados.** |
| `aplicacao/decidir_entrada.py` | Decide entrada a partir do estado (usado pelo `SessaoA9`). |
| `aplicacao/publicar_estado.py` | Monta o payload de estado publicado no WebSocket. |
| `aplicacao/tratar_comando.py` | Interpreta comandos do app (`ligar`, `parar`, `ping`, `historico`). |

### Adaptadores — I/O real

| arquivo | o que faz hoje |
|---|---|
| `adaptadores/mt5.py` | `FonteMT5` — chama a ponte via RPyC. |
| `adaptadores/coletor.py` | `Coletor` + `ThreadBook`/`ThreadTick` — 2 threads de polling. |
| `adaptadores/postgres.py` | Conexão e DDL idempotente. |
| `adaptadores/websocket.py` | Servidor WS (`:8765`) e broadcast. |
| `adaptadores/historico.py` | Lê ticks históricos do banco. |

### Raiz e compat

| arquivo | o que faz hoje |
|---|---|
| `banco.py` | `Gravador` — lote de 1 s, `execute_values(page_size=3000)`. |
| `coletor.py` | Reexporta o coletor (shim). |
| `mt5_cliente.py` | Cliente RPyC da ponte (`market_book_get`, `symbol_info_tick`). |
| `servidor_ws.py` | Orquestração do servidor WebSocket + ciclo ao vivo. |
| `estrategia.py` | **Cópia duplicada** de `dominio/a9.py` + `class MotorA9`. Ver §7. |
| `compat/*.py` | 4 shims de import legado. **Não altere a assinatura do domínio sem mexer aqui.** |

## 1.3 `core/sql/` — DDL

| arquivo | o que faz hoje |
|---|---|
| `01-schema.sql` | 7 tabelas, 4 hypertables, índices. Montado no `initdb` do compose. |

## 1.4 `core/tests/` — 17 arquivos

Testes de domínio, schema, coletor, gravador, paridade Python/JS.
Status: **174 passed, 3 failed** (as 3 são `pydantic_core` incompatível com
Python 3.14 do venv de teste — **não é bug do projeto**; o `.venv` do projeto é 3.12).

## 1.5 `app/` — Electron + React (102 `.ts/.tsx`)

| caminho | o que faz hoje |
|---|---|
| `main.js` | Processo principal Electron; 5 handlers IPC de `win` + 4 de `stack`. |
| `preload.js` | `contextBridge` — expõe `win`, `stack`, `replay`. |
| `src/App.tsx` | Raiz; alterna **Ao vivo** / **Replay**. |
| `src/componentes/Bookmap.tsx` | Canvas do bookmap; zoom, pan, hover, `onFaixa`. |
| `src/componentes/Bookmap.desenho.ts` | Desenha células do heatmap. |
| `src/componentes/Bookmap.geometria.ts` | Escalas X (tempo) e Y (preço). |
| `src/componentes/Bookmap.paleta.ts` | Cor por volume (bid azul→verde, ask vermelho→laranja). |
| `src/componentes/Bookmap.zoom.ts` | Cálculo de janela visível. |
| `src/componentes/ReplayTrade.tsx` | Tela do Replay: controles, bookmap, lista lateral. |
| `src/componentes/ReplayCamadas.tsx` | SVG sobreposto: trades + POC/HVN/LVN móvel. |
| `src/hooks/useReplay.ts` | Carrega dia/bloco, cache, navegação. |
| `src/hooks/useBookmap.ts` | Estado do bookmap ao vivo. |
| `src/hooks/useMercado*.ts` | Assinatura do WebSocket com throttle. |
| `src/store/*.ts` | Zustand: mercado, análise. |

## 1.6 `research/` — 132 scripts

Não são runtime. Divididos em: exportadores (`exporta_replay.py`),
geradores de imagem (`bookmap_*.py`, `grafico_*.py`), analisadores
(`etapa*.py`), auditorias (`auditoria_*.py`).

## 1.7 `scripts/` — 17 arquivos

`start.sh`, `stop.sh`, `status.sh` (orquestração da stack), e scripts de
auditoria pontual.

---

# 2. CONTRATOS DE DADOS

## 2.1 Tick

`core/python/winbookcore/dominio/mercado.py:72`

```python
@dataclass(frozen=True, slots=True)
class Tick:
    ts: datetime          # hora LOCAL do recebimento (BRT) — não do servidor
    symbol: str
    time_msc: int         # time_msc CRU do MT5 (epoch ms do servidor)
    bid: float
    ask: float
    last: float
    volume: float         # volume_real do MT5
    lado: int             # +1 compra / -1 venda / 0 desconhecido
    t_recv_ns: int = 0
    t_ponte_ns: int = 0
    t_commit_ns: int = 0
    rtt_ponte_ns: int = 0
    flags_tick: int = 0   # flags cru do MT5, NÃO interpretado
```

**DDL efetivo** (`tick`, 14 colunas, hypertable):

```sql
ts            timestamptz NOT NULL
symbol        text        NOT NULL
time_msc      bigint
bid           double precision
ask           double precision
last          double precision
volume        double precision
lado_inferido smallint
t_recv_ns     bigint
versao        text
t_ponte_ns    bigint
t_commit_ns   bigint
rtt_ponte_ns  bigint
flags_tick    integer
```

**Estado real da instrumentação:** consulta em 21/11 sobre 186.128 linhas
recentes retornou `t_ponte=0, t_commit=0, rtt=0, flags=0, versao=0, t_recv=0`.
**Nenhum produtor preenche essas colunas.** O código as declara; o coletor grava 0.

## 2.2 Book / DOM (L2)

`core/python/winbookcore/dominio/mercado.py:14`

```python
@dataclass(frozen=True, slots=True)
class Snapshot:
    ts: datetime
    t_recv_ns: int
    bid: float
    ask: float
    ladder: tuple[tuple[Lado, int, int], ...] = ()   # (lado, preco_int, volume_int)
    t_ponte_ns: int = 0
    t_commit_ns: int = 0
    rtt_ponte_ns: int = 0
```

Ordem do `ladder`: **bid do melhor para o pior, depois ask do melhor para o pior.**
É o contrato que o bookmap desenha de cima para baixo.

**Semântica de `lado` — ponto de confusão documentado:**

| contexto | valores |
|---|---|
| `Tick.lado` (`lado_inferido`) | `+1` compra, `-1` venda, `0` desconhecido |
| `book.lado` (coluna no banco) | `1` = ASK, `2` = BID |

São **escalas diferentes**. Trocar uma pela outra inverte o book inteiro.

**DDL efetivo** (`book`, 11 colunas, hypertable, nível 0 = topo):

```sql
ts, symbol, lado smallint NOT NULL, nivel smallint,
preco double precision, volume double precision,
versao, t_recv_ns, t_ponte_ns, t_commit_ns, rtt_ponte_ns
```

## 2.3 Volume Profile

**NÃO EXISTE no core.** Não há tabela de perfil, nem cálculo em
`core/python/winbookcore/`. As métricas de VP existem **apenas em `research/`**:

| arquivo | o que calcula |
|---|---|
| `research/etapa2_volume_profile.py` | POC, VAH, VAL, HVN, LVN completos. Sem rateio. |
| `research/exporta_replay.py` | Perfil do dia anterior (`refDia`) + perfil desenvolvido (`perfilDev`). |

Parâmetros (hardcoded em `etapa2_volume_profile.py`):

```python
HVN_MIN = 2.0   # HVN = volume >= 2,0 x média por preço
LVN_MAX = 0.4   # LVN = volume <= 0,4 x média
VAL_PCT = 0.70  # Value Area cobre 70% do volume
```

Binning: **1 bin por preço negociado** (tick de 5 pts no WIN). Sem rateio
entre preços — o volume inteiro vai para o preço de `last`.

**Delta:** existe em `research/`, e é **ESTIMADO** por regra de Lee-Ready
simplificada (`last >= ask` → compra). Não há flag de agressor no MT5.
Ver `research/ETAPA5_AUDITORIA_DELTA.md`.

## 2.4 Sinais / Ordens

```python
@dataclass(frozen=True, slots=True)
class ResultadoOrdem:
    etapa: str
    ok: bool
    detalhe: str | None = None
```

**Não existe classe de Ordem, Posição ou Stop no domínio.** As decisões do A9
circulam como `dict` puro. Não há envio de ordem para o MT5 em lugar nenhum do
código — o sistema é **somente leitura** do mercado.

## 2.5 Validação

| camada | validação |
|---|---|
| `Config` | **Pydantic** (único) |
| `Tick`, `Snapshot`, `AgregadoSegundo` | `@dataclass(frozen=True)` — imutável, **sem validação de runtime** |
| Decisões, ordens, estado WS | **`dict` puro** |
| Frontend | interfaces TypeScript (`Replay.tipos.ts`, `Bookmap.tipos.ts`) |

---

# 3. PIPELINE DE INGESTÃO

## 3.1 Topologia real

```
MT5 (Windows, dentro do Wine)
   ↓  API Python MetaTrader5
bridge/server.py  (RPyC SlaveService, sem lógica de negócio)
   ↓  rpyc.classic.connect()
winbookcore/mt5_cliente.py
   ↓
adaptadores/mt5.py  →  FonteMT5 (2 instâncias)
   ↓
adaptadores/coletor.py  →  ThreadBook + ThreadTick
   ↓
banco.py  →  Gravador (lote de 1 s)
```

## 3.2 Chamadas ao MT5

| função | existe? | detalhe |
|---|---|---|
| `copy_ticks_from` | **NÃO EXISTE** | aparece só em 1 comentário em `dominio/lado.py:28`. A fita é `symbol_info_tick` por **polling**. |
| `copy_ticks_range` | **NÃO EXISTE** | idem |
| `market_book_get` | sim | `mt5_cliente.py:202`, sem argumento de contagem |
| `symbol_info_tick` | sim | `mt5_cliente.py:204,210` |

## 3.3 Intervalos de polling (hardcoded)

`core/python/winbookcore/adaptadores/coletor.py`

```python
INTERVALO_MS     = 100     # book: ~10 snapshots/s
INTERVALO_TICK_S = 0.05    # tick: 20 Hz
FALHAS_PARA_RECONECTAR = 3
PRAZO_PARADA_S   = 5.0
```

Compensação de RTT: o laço desconta o tempo de leitura da espera.

## 3.4 Controle de cursor — FRÁGIL

O único filtro é comparação de **igualdade** em `time_msc`:

```python
if t.time_msc != ant:   # se dois negócios caem no MESMO milissegundo, o segundo some
```

**Consequência medida:** perda silenciosa de negócios em rajadas. Não há
número exato da perda — não foi medido, mas o mecanismo está no código.

## 3.5 Fuso horário

- `ts = datetime.now(BRT)` — **hora local de recebimento**, não do servidor.
- `time_msc` gravado cru, sem conversão.
- Regra escrita no DDL: **"relógios diferentes NUNCA se subtraem"**.

## 3.6 Agressão — INFERIDA, não flag

`core/python/winbookcore/dominio/lado.py:28`

```python
# O MT5 não expõe flag de agressor e `copy_ticks_from` devolve 0 nesse
# caminho: a fita é montada por polling de symbol_info_tick.
```

Regra: `last >= ask` → `+1`; `last <= bid` → `-1`; senão `0`.
**`TICK_FLAG_BUY`/`TICK_FLAG_SELL` NÃO são usados.** A coluna `flags_tick`
existe mas grava 0 (§2.1).

## 3.7 Desacoplamento de I/O

**Threads**, não asyncio, não multiprocessing:

- `ThreadBook` e `ThreadTick` herdam de `threading.Thread`
- `threading.Event` para parada, `join(prazo=5.0)`, **não-daemon**
- O servidor WebSocket é async e chama as threads via `asyncio.to_thread`

---

# 4. PERSISTÊNCIA

## 4.1 Tabelas (verificado no banco em 21/11)

| tabela | linhas | hypertable | populada? |
|---|---|---|---|
| `tick` | **513.441** | sim | sim |
| `book` | **3.369.215** | sim | sim |
| `book_delta_v2` | **1.946.778** | sim | sim |
| `book_seg` | **10.346** | sim | sim |
| `trade` | **11** | não | quase vazia (dados de teste) |
| `zona` | **0** | não | **NUNCA populada** |
| `instrumentacao` | **0** | não | **NUNCA populada** |

## 4.2 DDL

`core/sql/01-schema.sql` contém as 7 tabelas. **O DDL do arquivo NÃO é o schema
efetivo** — `banco.py` aplica `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` em
runtime. Divergências confirmadas:

| divergência | detalhe |
|---|---|
| `versao` | existe no banco, **não** em `01-schema.sql`; entra por ALTER em `banco.py` |
| `book.preco`/`volume` | `double precision` no banco (o SQL declara `integer` em versão antiga) |
| `instrumentacao` | **só existe em `banco.py`**, ausente do SQL |

Nenhum comando usa savepoint próprio quando deveria — cada `CREATE`/`ALTER`
roda em savepoint separado (documentado no próprio `banco.py`), porque falha em
hypertable aborta a transação inteira.

## 4.3 Índices

```sql
tick:  tick_sym_ts_idx  btree (symbol, ts DESC)
       tick_ts_idx      btree (ts DESC)
book:  book_sym_ts_idx  btree (symbol, ts DESC)
       book_ts_idx      btree (ts DESC)
book_delta_v2: bdv2_sym_ts_idx, book_delta_v2_ts_idx
```

## 4.4 Compressão / retenção / agregados

**NÃO EXISTEM.** Grep por `add_compression_policy`,
`add_retention_policy`, `continuous_aggregate` retorna **0 ocorrências**.
O banco cresce sem limite. `book` já está em 3,37 M linhas com 4 dias úteis.

## 4.5 Escrita

`core/python/winbookcore/banco.py:292,323`

```python
from psycopg2.extras import execute_values
execute_values(cur, SCHEMA["book"], livros, page_size=3000)
execute_values(cur, SCHEMA["tick"], ticks,  page_size=3000)
execute_values(cur, SCHEMA["agregado"], ags, page_size=3000)
```

- Driver: **`psycopg2`** (síncrono). Não é `asyncpg`, não é `COPY`.
- Lote: flush a cada **1 s** ou **500 linhas**, o que vier primeiro.
- Thread de gravação separada do polling.

---

# 5. MOTOR DE CÁLCULO

## 5.1 O que EXISTE no core

`core/python/winbookcore/estrategia.py` implementa **A9** — não Volume Profile:

| funcionalidade | status |
|---|---|
| `zigzag()` — pernadas com filtro de reversão | implementado (core + duplicado) |
| `zonas_de()` — zonas por densidade de **tempo** | implementado |
| `decisao_entrada()` — entrada/saída/alvo/stop | implementado |
| `amplitude_percentual()` | implementado |
| `class MotorA9` | implementado (alvo/stop próprios) |
| `class SessaoA9` (`aplicacao/sessao.py`) | implementado — **é o que gera os números documentados** |

## 5.2 O que NÃO EXISTE no core

| métrica | status |
|---|---|
| **POC / VAH / VAL** | **NÃO EXISTE no core.** Só em `research/etapa2_volume_profile.py` |
| **Delta Profile** | **NÃO EXISTE no core.** Estimado em `research/` |
| **OFI** | **NÃO EXISTE no core.** `research/etapa4_2_features.py` declara um *proxy* |
| **Microprice** | **NÃO EXISTE em lugar nenhum do repositório** |
| **Absorção** | **NÃO EXISTE no core.** Visualização em `research/bookmap_mecanismo.py` |
| **Exaustão** | **NÃO EXISTE no core.** Idem |

## 5.3 Constantes hardcoded

`core/python/winbookcore/estrategia.py` — **nenhum `os.getenv` no arquivo**:

```python
ALVO_PCT     = 60
STOP_PCT     = 30
CUSTO        = 7.5
FILTRO_ZIG   = 50
JAN_MEMORIA  = 6000
JAN_DIA_MAX  = 200_000
AGRESSAO_MIN = 50
```

Parâmetros de VP (em `research/etapa2_volume_profile.py`): `HVN_MIN=2.0`,
`LVN_MAX=0.4`, `VAL_PCT=0.70`.

**Todo parâmetro é hardcoded.** Alterar exige editar o arquivo e rodar os testes.

---

# 6. FRONTEND / ELECTRON E IPC

## 6.1 Três canais, não um

| canal | uso | tecnologia |
|---|---|---|
| **WebSocket `:8765`** | dados de mercado (core → renderer) | `ws` |
| **IPC `invoke` — `win`** | controle da janela/preço | Electron IPC |
| **IPC `invoke` — `stack`** | orquestração (start/stop dos serviços) | Electron IPC |
| **IPC `invoke` — `replay`** | leitura restrita de JSON de replay | Electron IPC |

Sem HTTP, sem ZeroMQ, sem stdout como protocolo.

## 6.2 Payload do WebSocket

```json
{
  "tipo": "estado",
  "ts": 1763650000,
  "bid": 173280.0,
  "ask": 173285.0,
  "ladder": [[2, 173280, 45], [1, 173285, 32]],
  "ponte": true,
  "sem_dado_s": 0.0
}
```

- `ts`: **segundos** (não ms)
- `ladder`: `[[lado, preco, volume]]` — `2`=BID, `1`=ASK
- `ponte`: **booleano** desde a mudança (a docstring antiga ainda diz "texto")
- `sem_dado_s`: segundos desde o último dado válido

Frames: `estado`, `ack`, `pong`. Comandos: `ligar`, `parar`, `ping`, `historico`.

## 6.3 Canais IPC no `preload.js`

| grupo | canais |
|---|---|
| `win` (5) | janela: minimizar, maximizar, fechar, estado, info |
| `stack` (4) | start, stop, status, log |
| `replay` (2) | listar dias, ler arquivo |

O `replay-ler` valida o caminho com regex + resolução de prefixo contra symlink
antes de ler — não aceita path arbitrário.

## 6.4 Telas

**Ao vivo** — `Layout.tsx` monta 9 componentes (bookmap, ladder, preço, status,
controles) + 3 na moldura.

**Replay** — reaproveita o `Bookmap.tsx` com prop `altura` e overlay
`ReplayCamadas.tsx` (trades + POC/HVN/LVN móvel). Lista lateral com aviso ⚠
para trades não reancorados.

## 6.5 Atualização de estado

- **Zustand** + push pelo WebSocket. **Sem polling de mercado.**
- Throttle por painel via `useSyncExternalStore`: bookmap 300 ms, ladder 200 ms,
  gráfico 500 ms, status 1000 ms.
- Canvas desenha fora do ciclo de render (requestAnimationFrame).

---

# 7. DÍVIDAS TÉCNICAS, BUGS E GARGALOS

Ordenado por severidade. Cada item com evidência no código.

## 7.1 CRÍTICO

**1. Virada de dia não existe.**
Grep por `date.today`, `midnight`, `reseta_dia`, `novo_dia` em
`core/python/winbookcore/`: **0 ocorrências**.
`EstadoDeMercado.mids_dia` é `deque(maxlen=200_000)` que **atravessa a noite**.
Zonas e pernadas do dia seguinte são calculadas com dados do dia anterior.
Isso corrompe silenciosamente o início de todo pregão.

**2. `estrategia.py` é duplicação ativa.**
`core/python/winbookcore/estrategia.py` contém uma **segunda cópia completa**
de `pct/zigzag/zonas_de/decisao_entrada` + `class MotorA9`, paralela a
`dominio/a9.py`. Verificado: `core/tests/test_paridade_js.py:22` faz
`from winbookcore.estrategia import (...)` — ou seja, **a garantia de paridade
com o `estrategia.js` mede o código legado, não o `dominio/a9.py`**. Uma
correção no domínio passa sem teste.

**3. Duas implementações de A9 com resultados diferentes.**
`MotorA9` (`estrategia.py`) e `SessaoA9` (`aplicacao/sessao.py`) têm alvo/stop
próprios. Rodar a errada produz número que não conversa com o registro
documentado. Comparativo medido: 21 trades/+621,0 vs 16 trades/+331,0.

## 7.2 ALTO

**4. `_recalcula()` custa ~11 ms e é chamado por tick.**
Em `aplicacao/sessao.py:202` (e duplicado em `estrategia.py:294`), o próprio
docstring documenta: "`_recalcula()` custa ~11 ms no fim do dia (zonas +
zigzag + desvio)". Chamado a cada mid, a 20 Hz de polling de tick, consome a
maior parte do orçamento de CPU. Custo cresce com o dia (janelas maiores).

**5. `del list[0]` — O(n) em 3 listas.**
Três pontos, verificados:
`aplicacao/coletar_snapshot.py:110` (`del self.estado.mids[0]`),
`:120` (`del self.estado.ticks[0]`),
`adaptadores/coletor.py:98` (`del self.aplica.estado.latencias_ms[0]`).
O `SessaoA9` usa `deque` para o mesmo dado; o `EstadoDeMercado` usa `list`.
Remover o primeiro de uma lista de 20 mil custa 20 mil movimentos de memória,
a cada tick.

**6. Perda silenciosa de ticks em rajada.**
Cursor por igualdade de `time_msc` (§3.4). Dois negócios no mesmo ms → o
segundo é descartado.

**7. Leilão silenciado.**
`if bid >= ask: return None` em `mt5.py:81` descarta o snapshot durante leilão
e abertura — exatamente os momentos de maior informação.

**8. Instrumentação morta.**
6 colunas (`t_ponte_ns`, `t_commit_ns`, `rtt_ponte_ns`, `flags_tick`, `versao`,
`t_recv_ns`) declaradas e **nunca preenchidas**. Verificado: 186.128 linhas
com 0 em todas. Medir latência com isso é impossível hoje.

## 7.3 MÉDIO

**9. `book_delta_v2` — 1,95 M linhas, sem produtor no pipeline atual.**
Tem dados reais (16/11: 931.728; 17/11: 498.978; 18/11: 516.072), mas
**nenhum INSERT existe no código do core ou de `research/`** — o tabela foi
populada por código que não está no repositório. Só há `SELECT` sobre ela.

Eventos gravados: `vol_up` 885.250, `vol_down` 612.786, `entrou_janela`
224.371, `saiu_janela` 224.371. A coluna `vol_down` **não distingue execução de
cancelamento** (documentado no próprio DDL).
`research/bookmap_mecanismo.carrega_consumo()` faz `SELECT` nela.

**10. `zona` e `instrumentacao` — DDL órfão.**
Existem no schema, **0 linhas**, nenhum INSERT no código.

**11. Sem compressão nem retenção.**
`book` cresce ~840 mil linhas/dia. Em 30 dias: ~25 M. Sem política de
compressão do TimescaleDB, o disco enche sem aviso.

**12. Cobertura de teste zerada no frontend crítico.**
Sem teste: `app/lib/stack.js` (296 linhas), `main.js`, `preload.js`,
`PainelStack`, `PainelPreco`, `ReplayTrade`, `ReplayCamadas`, `useMercado`,
`store/analise.ts`, `store/mercado.ts`.

**13. `main.js:37` referencia `app/renderer/` legado.**
Duas implementações de núcleo duplicadas. Os comentários do Python apontam para
`contrato.js` (morto) em vez do `contrato.ts` em uso.

**14. `janela_dia=200_000` declarado e nunca aplicado.**

**15. Thread órfã em `reassinar()`** e `return self` morto.

## 7.4 Cobertura de testes medida

| suíte | resultado |
|---|---|
| Python (`core/tests`) | **174 passed, 3 failed, 9 skipped** |
| TypeScript (`vitest`) | **127 passed / 20 arquivos** |
| `tsc --noEmit` | limpo |

As 3 falhas Python são `ModuleNotFoundError: pydantic` / `pydantic_core`
incompatível — **pré-existentes, não regressão**.

---

# RESUMO EXECUTIVO PARA O ARQUITETO

**O que o sistema É hoje:**
Um coletor de dados de mercado de alta frequência (book L2 + fita), com
replay visual interativo. É **somente leitura** — não envia ordens.

**O que o sistema NÃO É:**
Não tem Volume Profile no core, não tem microprice, não tem OFI, não tem
absorção/exaustão implementadas. Tudo isso existe só como script de pesquisa.

**As 3 correções de maior alavancagem, na ordem:**

1. **Virada de dia** (§7.1.1) — hoje corrompe o início de todo pregão,
   silenciosamente. É bug, não feature faltando.
2. **Unificar `estrategia.py` com `dominio/a9.py`** (§7.1.2) — a suíte de
   paridade mede o arquivo errado. Correção pode passar sem teste.
3. **Ligar a instrumentação** (§7.2.8) — 6 colunas mortas impedem qualquer
   medição de latência, que é o gargalo documentado do pipeline.

**Estado dos dados:** 513 k ticks, 3,37 M snapshots de book, 3 dias úteis
completos (15, 16, 17 e 18/11; 19/11 corrompido).
