# Manual Técnico — WinBookLab

> Seções 3, 4 e 5. Todo trecho abaixo é **código real** do repositório, com caminho e linhas.

---

## SEÇÃO 3 — PIPELINE DE INGESTÃO (MT5 → Python)

### 3.1 Topologia real

```
[Wine/Proton no host]                  [container `core` — network_mode: host]
 MetaTrader5 terminal
     │  MetaTrader5 (Python API)
 bridge/server.py  ── mt5server.exe ──▶  RPyC :18812/:18813
     (SlaveService RPyC, threaded)            │
                                              │  rpyc.classic.connect()
                                     winbookcore.mt5_cliente.ClienteMT5
                                              │  (1 instância por thread)
                                     winbookcore.adaptadores.mt5.FonteMT5  ×2
                                              │
                                     winbookcore.adaptadores.coletor
                                       ThreadBook  (100 ms)
                                       ThreadTick  (50 ms)
                                              │
                                     aplicacao.coletar_snapshot.ColetarSnapshot
                                              │
                                     infra.wiring → GravadorPostgres (thread própria)
```

A ponte é um **servidor RPyC dentro do Wine**, não um protocolo próprio — decisão explícita em `bridge/server.py:11-15`:

```python
# bridge/server.py:11-15
# Por que RPyC e nao um protocolo proprio
# ---------------------------------------
# RPyC serializa qualquer objeto Python com pickle e executa codigo remoto
# (`conn.eval`, `conn.execute`). Nao existe cliente RPyC em Rust/Go e reimplementar
# o protocolo seria inviavel. Por isso a ponte E um processo Python dentro do Wine.
```

O serviço é literalmente o `SlaveService` clássico — **nenhuma lógica de negócio na ponte** (`bridge/server.py:55-71`):

```python
# bridge/server.py:55-71
class MT5Service(rpyc.SlaveService):
    """Servico RPyC exposto a ponte. SlaveService = exec/getattr remotos."""

...
    server = ThreadedServer(
        MT5Service,
        hostname=args.host,
        port=args.port,
        protocol_config={"allow_public_attrs": True, "allow_pickle": True},
    )
```

> **Pegadinha documentada:** namedtuples do `MetaTrader5` (`TerminalInfo`, …) não atravessam o pickle; o cliente tem de usar `_plain()` no lado remoto ou `json.dumps(..., default=str)` **antes** de cruzar (`bridge/server.py:23-35`).

### 3.2 Conexão e seleção de símbolo

`core/python/winbookcore/mt5_cliente.py:93-117` — caminho padrão é RPyC puro:

```python
# mt5_cliente.py:93-117
    def _conectar_rpyc(self):
        import rpyc

        try:
            conn = rpyc.classic.connect(self.host, self.port)
            conn._config["sync_request_timeout"] = self.timeout
            mt5 = conn.modules["MetaTrader5"]
            if not mt5.initialize():
                raise ErroPonte(
                    f"initialize() falhou: {mt5.last_error()} "
                    f"(host={self.host} port={self.port})")
            if self.simbolo:
                mt5.symbol_select(self.simbolo, True)
                if self.com_book:
                    mt5.market_book_add(self.simbolo)
```

`initialize() → False` **é erro**, não degradação: *"dado sem terminal e dado falso"* (`mt5_cliente.py:83-85`). O `mt5linux` existe atrás de `MT5_CLIENT=mt5linux` mas não é o padrão, porque o `__init__` dele faz `docker pull` de ~4 GB (`mt5_cliente.py:3-13`).

### 3.3 `market_book_get` — book

Chamada direta, sem argumento de contagem (devolve os níveis publicados, na prática 5+5):

```python
# mt5_cliente.py:212-245
    def book_bruto(self):
        return self._chama("market_book_get", self.simbolo)

    def book(self):
        """Book normalizado: (bid, ask, ladder).
        ...
        """
        b = self.book_bruto()
        if not b:
            return None
        bids = []
        asks = []
        for x in b:
            tipo = int(x.type)
            preco = int(round(x.price))
            vol = int(x.volume)
            if tipo == LADO_BID:
                bids.append((LADO_BID, preco, vol))
            elif tipo == LADO_ASK:
                asks.append((LADO_ASK, preco, vol))
        if not bids or not asks:
            return None
        bids.sort(key=lambda t: -t[1])   # bid: maior primeiro (melhor)
        asks.sort(key=lambda t: t[1])    # ask: menor primeiro (melhor)
        melhor_bid = bids[0][1]
        melhor_ask = asks[0][1]
        # book cruzado e dado invalido; mid negativo nao pode entrar em zona
        if melhor_bid >= melhor_ask:
            return None
        return melhor_bid, melhor_ask, bids + asks
```

**Convenção que não se dobra** (`dominio/lado.py:3-7`, `LADO_BID = 2`, `LADO_ASK = 1`) — é a convenção do MT5, herdada do coletor v5. Inverter troca compra por venda em todo o sistema **sem erro nenhum**.

Obs.: o MT5 entrega o **pior preço primeiro**; o código ordena explicitamente. `market_book_get` devolve `0`/vazio logo após `market_book_add`, por isso há `time.sleep(1.0)` em `coletor.py:183` e `:236`.

### 3.4 `copy_ticks_from` / `copy_ticks_range` — **NÃO EXISTEM no código**

Confirmado por `grep -rn "copy_ticks\|TICK_FLAG"` sobre todo o repo (só aparecem em comentários e no glossário).

A fita **não** é consumida por `copy_ticks_*`. É polling de `symbol_info_tick`:

```python
# mt5_cliente.py:209-210
    def tick(self):
        return self._chama("symbol_info_tick", self.simbolo)
```

Consequência direta: **cada tick é o último negócio no instante do poll**, não um lote histórico. Ticks entre dois polls, se houver mais de um, são perdidos. O dedupe é por `time_msc` (`coletor.py:112-127`).

### 3.5 Intervalo de polling e controle de cursor

```python
# adaptadores/coletor.py:32-35
INTERVALO_MS = 100          # alvo de polling do book (~10 snap/s)
INTERVALO_TICK_S = 0.05     # polling do tick (20 Hz)
FALHAS_PARA_RECONECTAR = 3
PRAZO_PARADA_S = 5.0
```

O intervalo é **compensado** pelo tempo de execução da leitura (não soma sleep ao RTT):

```python
# adaptadores/coletor.py:75-78
    def _espera(self, inicio_ns: int, periodo_s: float) -> None:
        resto = periodo_s - (time.time_ns() - inicio_ns) / 1e9
        if resto > 0:
            self.parar_ev.wait(resto)
```

**Cursor do último tick = `time_msc` em variável local da thread**, não no banco:

```python
# adaptadores/coletor.py:111-138
class ThreadTick(_Leitor):
    """Lê a fita a 20 Hz, descartando tick repetido do mesmo `time_msc`."""

    def run(self):
        ant = None
        while not self.parar_ev.is_set():
            t0 = time.time_ns()
            try:
                t = self.fonte.ler_tick()
                self.falhas = 0
                if t is None:
                    self.parar_ev.wait(INTERVALO_TICK_S)
                    continue
                if t.time_msc == ant:
                    self.parar_ev.wait(0.02)
                    continue
                ant = t.time_msc
                self.aplica.aplicar_tick(t)
```

**Limitação factual:** o cursor é exclusivo (`== ant`). Se dois negócios consecutivos tiverem o mesmo `time_msc` (resolução de ms do servidor), o segundo é descartado como repetido. Não há comparação `<`/`>` nem janela de tolerância.

### 3.6 Fuso horário, `time_msc` e relógios

- **`time_msc`** = relógio do **servidor MT5** (epoch ms UTC). Gravado cru em `tick.time_msc bigint`.
- **`ts`** = `datetime.now(BRT)`, i.e. **hora local do coletor**, não do servidor:

```python
# adaptadores/mt5.py:24
BRT = timezone(timedelta(hours=-3))

# adaptadores/mt5.py:88-99
    def ler_tick(self) -> Tick | None:
        ...
        bid, ask, last = float(t.bid), float(t.ask), float(t.last)
        return Tick(ts=datetime.now(BRT), symbol=self.simbolo,
                    time_msc=int(t.time_msc), bid=bid, ask=ask, last=last,
                    volume=float(getattr(t, "volume_real", 0.0)),
                    lado=lado_inferido(last, bid, ask), t_recv_ns=_agora_ns())
```

- **Container** roda `TZ: America/Sao_Paulo` (`docker-compose.yml`, serviço `db`); Postgres `timestamptz` normaliza.
- **4 marcas de latência** no schema, com a regra escrita no DDL:

```sql
-- core/sql/01-schema.sql:32-46
    -- REGRA: relogios diferentes NUNCA se subtraem. time_msc e hora do
    -- servidor MT5; os *_ns sao relogios locais dos processos. Comparar
    -- time_msc com t_ponte_ns da diferenca de FUSO (180 min), nao latencia.
    --   t_ponte_ns    relogio da PONTE (Wine) ao serializar o tick
    --   t_commit_ns   relogio do COLETOR apos o commit do lote
    --   rtt_ponte_ns  RTT da ultima medicao de ida-e-volta da ponte
    --   flags_tick    `flags` cru do MT5, nao interpretado
```

**Achado:** `t_ponte_ns`, `t_commit_ns` e `rtt_ponte_ns` existem como campos de domínio (`dominio/mercado.py:33-35, 92-94`) e como colunas, e o `Gravador` os serializa — **mas nenhum produtor os preenche**. `FonteMT5.ler_tick`/`ler_book` só setam `t_recv_ns`; `ClienteMT5._chama` não mede RTT. Logo, hoje essas 3 colunas gravam `0` (o default de `getattr(..., 0)`). A instrumentação está **declarada, não ativa**.

### 3.7 Agressão: **inferida por regra**, não flag

Não há `TICK_FLAG_BUY`/`TICK_FLAG_SELL` — o MT5 não expõe agressor neste servidor. Regra única e explícita:

```python
# dominio/lado.py:25-43
def lado_inferido(last: float, bid: float, ask: float) -> int:
    """+1 compra agressiva, -1 venda agressiva, 0 indeterminado.

    O MT5 não expõe flag de agressor e `copy_ticks_from` devolve 0 nesse
    servidor, então a agressão é INFERIDA comparando o preço do negócio
    com o book no mesmo instante:

        last >= ask  ->  +1   (negócio bateu na oferta: alguém comprou)
        last <= bid  ->  -1   (negócio bateu na demanda: alguém vendeu)
        ao contrário ->   0   (negócio dentro do spread: lado não observável)

    A coluna `tick.lado_inferido` no banco carrega essa inferência, e toda
    análise sobre ela tem de declarar isso — não é dado do servidor.
    """
    if last >= ask:
        return 1
    if last <= bid:
        return -1
    return 0
```

A coluna `flags_tick integer` existe no schema como *"`flags` cru do MT5, não interpretado"* — e também nunca é preenchida (`getattr(tk, "flags_tick", 0)`).

Consequência semântica importante: `lado == 0` (negócio dentro do spread) é **descartado** do cálculo de agressão (`coletar_snapshot.py:140` filtra `if t.lado`), e o A9 conta agressão em **número de ticks**, não em contratos (`GLOSSARIO.md`: *"herança do A9 original"*).

### 3.8 Desacoplamento de I/O: **threads**, não asyncio nem multiprocessing

Duas threads de leitura + uma thread de gravação. **Duas conexões RPyC**, de propósito:

```python
# adaptadores/coletor.py:11-14
# DUAS THREADS, DUAS CONEXÕES
#     RPyC clássico serializa request/response por conexão. Compartilhar uma
#     conexão entre book e tick transforma polling de 100 ms em fila. Por isso
#     `FonteMT5` não é thread-safe de propósito: uma instância por thread.
```

```python
# adaptadores/coletor.py:198-209
    def iniciar(self):
        if self._threads:
            return self
        self._constroi_fontes()
        self.parar_ev.clear()
        self._threads = [
            ThreadBook("book", self.coletar, self._fonte_book, self.parar_ev),
            ThreadTick("tick", self.coletar, self._fonte_tick, self.parar_ev),
        ]
        for t in self._threads:
            t.start()
```

Detalhes de projeto que importam:

| Aspecto | Implementação | Arquivo |
|---|---|---|
| Parada | `threading.Event` + `join(prazo=5.0)`, **não-daemon** | `coletor.py:38-44, 259-267` |
| Reconexão | 3 falhas seguidas → `reconectar(parar=...)` com backoff exp. 0.5→15 s | `coletor.py:34, 53-73`; `mt5_cliente.py:157-187` |
| Liveness | chamada **real** (`market_book_get` / `symbol_info_tick`), porque `isAlive` de socket mente | `mt5_cliente.py:198-207` |
| Reassinatura isolada | `reassinar("book"\|"tick")` sem derrubar o outro fluxo | `coletor.py:211-253` |
| Thread-safety do estado | `EstadoDeMercado.lock` (RLock), I/O nunca dentro | `coletar_snapshot.py:27-53` |
| WebSocket | servidor **async** chama o caso de uso via `asyncio.to_thread` | `aplicacao/ligar_ponta.py:17-26` |

O WebSocket é o único ponto assíncrono (`servidor_ws.py`); a leitura do MT5 é bloqueante por natureza (RPyC síncrono) e roda em thread — `ligar_ponta.py:20-26`:

```
    Os dois métodos são BLOQUEANTES (`abrir()` fala RPyC; `parar()` faz join
    das threads). Quem chama é o `TratarComando`, que já é chamado fora do
    laço de decisão:

        servidor WS (async) --to_thread--> TratarComando.executar --> LigarPonta
```

O caso de uso é deliberadamente passivo — quem dita o ritmo é a thread (`coletar_snapshot.py:12-14`: *"Não cria thread, não dorme, não reconecta"*).

**Não existe fila entre leitura e gravação.** O acoplamento é por `deque` no `Gravador` (`banco.py:161-162`), ou seja, a fila mora na persistência, não no pipeline de leitura.

---

## SEÇÃO 4 — PERSISTÊNCIA (TimescaleDB)

### 4.1 Serviço

```yaml
# docker-compose.yml — serviço db
  db:
    image: timescale/timescaledb:latest-pg16
    container_name: wbl-db
    restart: unless-stopped
    ports:
      - "${WBL_DB_PORT:-5434}:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./core/sql:/docker-entrypoint-initdb.d:ro
    environment:
      POSTGRES_PASSWORD: ${DB_PASSWORD:?defina DB_PASSWORD no .env}
      POSTGRES_DB: ${DB_NAME:-mercado}
      TZ: America/Sao_Paulo
```

### 4.2 DDL COMPLETO — `core/sql/01-schema.sql`

O arquivo inteiro (186 linhas). Cabeçalho:

```sql
-- Schema do WIN Book Lab (TimescaleDB).
--
-- Roda uma vez, no primeiro `docker compose up` (montado em
-- /docker-entrypoint-initdb.d). Idempotente: usa IF NOT EXISTS em tudo.
--
-- Duas naturezas de tabela convivem aqui:
--   * bruto   (tick, book)        -- o que o MT5 entregou, sem interpretação
--   * derivado(book_delta_v2)     -- diferenças entre snapshots do book
--
-- O derivado fica no banco, e não só na memória do core, porque a pesquisa
-- precisa reconstruir eventos (absorção, exaustão) depois, offline.

CREATE EXTENSION IF NOT EXISTS timescaledb;
```

#### `tick`

```sql
CREATE TABLE IF NOT EXISTS tick (
    ts            timestamptz      NOT NULL,
    symbol        text             NOT NULL,
    time_msc      bigint,
    bid           double precision,
    ask           double precision,
    last          double precision,
    volume        double precision,
    lado_inferido smallint,
    t_recv_ns     bigint,
    t_ponte_ns    bigint,
    t_commit_ns   bigint,
    rtt_ponte_ns  bigint,
    flags_tick    integer
);

SELECT create_hypertable('tick', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS tick_sym_ts_idx ON tick (symbol, ts DESC);
```

#### `book`

```sql
CREATE TABLE IF NOT EXISTS book (
    ts     timestamptz      NOT NULL,
    symbol text             NOT NULL,
    lado   smallint         NOT NULL,
    nivel  smallint,
    preco  double precision NOT NULL,
    volume double precision NOT NULL,
    t_recv_ns     bigint,
    t_ponte_ns    bigint,
    t_commit_ns   bigint,
    rtt_ponte_ns  bigint
);

SELECT create_hypertable('book', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS book_sym_ts_idx ON book (symbol, ts DESC);
```

> ⚠️ **Divergência real entre as duas fontes de DDL.** Em `banco.py::DDL_COMANDOS` a tabela `book` é criada com `preco integer, volume integer, nivel smallint NOT NULL` e coluna extra `versao text`. A `01-schema.sql` usa `double precision` e **não tem `versao`**. Um banco nascido do initdb e um banco "consertado" pelo `_conecta()` têm tipos diferentes na mesma coluna.

#### `book_delta_v2`

```sql
CREATE TABLE IF NOT EXISTS book_delta_v2 (
    ts        timestamptz      NOT NULL,
    symbol    text             NOT NULL,
    lado      smallint,
    preco     double precision NOT NULL,
    vol_antes double precision,
    vol_agora double precision,
    delta     double precision,
    evento    text
);

SELECT create_hypertable('book_delta_v2', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS bdv2_sym_ts_idx ON book_delta_v2 (symbol, ts DESC);
```

Semântica de `evento` (`01-schema.sql:83-89`): `vol_up` (reforço), `vol_down` (consumo **ou** cancelamento — não distinguível), `entrou_janela`, `saiu_janela`.

#### `trade`

```sql
CREATE TABLE IF NOT EXISTS trade (
    id          bigserial PRIMARY KEY,
    aberto_em   timestamptz      NOT NULL,
    fechado_em  timestamptz,
    symbol      text             NOT NULL,
    modo        text             NOT NULL DEFAULT 'paper',
    direcao     smallint         NOT NULL,
    entrada     double precision NOT NULL,
    saida       double precision,
    alvo        double precision,
    stop        double precision,
    bruto       double precision,
    liq         double precision,
    motivo      text,
    ticket      bigint,
    duracao_s   double precision
);

CREATE INDEX IF NOT EXISTS trade_aberto_idx ON trade (aberto_em DESC);
CREATE INDEX IF NOT EXISTS trade_modo_idx ON trade (modo, aberto_em DESC);
```

Não é hypertable (volume baixo).

#### `zona`

```sql
CREATE TABLE IF NOT EXISTS zona (
    id        bigserial PRIMARY KEY,
    symbol    text             NOT NULL,
    sessao    date             NOT NULL,
    preco_lo  double precision NOT NULL,
    preco_hi  double precision NOT NULL,
    tempo_s   double precision,
    densidade double precision,
    volume    double precision,
    criada_em timestamptz      NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS zona_sessao_idx ON zona (sessao DESC, symbol);
```

#### `book_seg`

```sql
CREATE TABLE IF NOT EXISTS book_seg (
    ts        timestamptz      NOT NULL,
    symbol    text             NOT NULL,
    bid       double precision NOT NULL,
    ask       double precision NOT NULL,
    mid       double precision NOT NULL,
    nivel_bid double precision,
    nivel_ask double precision,
    vol_bid   double precision,
    vol_ask   double precision,
    n_snap    integer
);

SELECT create_hypertable('book_seg', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS book_seg_sym_ts_idx ON book_seg (symbol, ts DESC);
```

Comentários finais do arquivo:

```sql
COMMENT ON TABLE  book      IS 'Snapshot do livro (5 bids + 5 asks). lado 2=bid, lado 1=ask.';
COMMENT ON TABLE  book_seg  IS 'Agregado de 1s. Nome distinto de book_1s (view legada) para evitar colisão.';
COMMENT ON TABLE  tick      IS 'Negócios. lado_inferido é inferência nossa, não flag do MT5.';
COMMENT ON COLUMN book_delta_v2.evento IS 'vol_down não distingue execução de cancelamento.';
```

#### `instrumentacao` — existe **só** em `banco.py`, não no `01-schema.sql`

```python
# banco.py:85-96
    """CREATE TABLE IF NOT EXISTS instrumentacao (
         ts timestamptz NOT NULL,
         symbol text NOT NULL,
         rtt_ponte_ns bigint,
         rtt_p50_ns bigint,
         rtt_p99_ns bigint,
         offset_relogio_ns bigint,
         ticks_no_minuto integer,
         snaps_no_minuto integer,
         gaps_acima_1s integer,
         versao text,
         PRIMARY KEY (ts, symbol))"""
```

### 4.3 Compressão, retenção, continuous aggregates: **NÃO EXISTEM**

`grep -rn "add_compression_policy\|add_retention_policy\|add_continuous_aggregate"` → **zero resultados** em todo o repositório.

Não há:
- política de compressão por chunk,
- política de retenção (dados crescem indefinidamente),
- continuous aggregate,
- particionamento por `symbol` (só por tempo, chunk = 1 dia).

### 4.4 Método de escrita

**Driver: `psycopg2` (síncrono).** `asyncpg` não aparece. `psycopg3` também não.

**Batch por `execute_values`, com `page_size=3000`**:

```python
# banco.py:320-327
        cur = conn.cursor()
        try:
            if livros:
                execute_values(cur, SCHEMA["book"], livros, page_size=3000)
            if ticks:
                execute_values(cur, SCHEMA["tick"], ticks, page_size=3000)
            if ags:
                execute_values(cur, SCHEMA["agregado"], ags, page_size=3000)
```

Statements (template `%s` para `execute_values`, **não** `COPY`):

```python
# banco.py:32-41
SCHEMA = {
    "book": ("INSERT INTO book (ts,symbol,lado,nivel,preco,volume,versao,"
             "t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns) "
             "VALUES %s"),
    "tick": ("INSERT INTO tick (ts,symbol,time_msc,bid,ask,last,volume,"
             "lado_inferido,versao,t_recv_ns,t_ponte_ns,t_commit_ns,"
             "rtt_ponte_ns,flags_tick) VALUES %s"),
    "agregado": ("INSERT INTO book_seg (ts,symbol,bid,ask,mid,nivel_bid,nivel_ask,"
                 "vol_bid,vol_ask,n_snap) VALUES %s"),
}
```

> ⚠️ Os INSERTs incluem `versao text`, que **não existe** em `01-schema.sql` — só é criada pelos `ALTER TABLE ... ADD COLUMN IF NOT EXISTS versao text` do `DDL_COMANDOS`. Os dois arquivos não são equivalentes; `banco.py:43-51` e `:122-129` documentam por quê (o DDL daqui é a rede de segurança para bancos que não passaram pelo initdb).

**Triagem por largura de tupla** — mecanismo frágil e declarado:

```python
# banco.py:311-319
        # Triagem por LARGURA da tupla: book=11 (7 + 4 de instrumentacao),
        # tick=14 (9 + 5), agregado=10. A versao foi acrescentada em 20/11/2026
        # e a instrumentacao de latencia no mesmo dia; se estes numeros mudarem
        # sem o SCHEMA mudar junto, a linha nao entra em nenhum grupo e some sem
        # erro — por isso `test_schema_completo` (core/tests/test_schema_insert.py)
        # confere largura da tupla contra numero de colunas do INSERT.
        livros = [r for r in arq if len(r) == 11]
        ticks = [r for r in arq if len(r) == 14]
        ags = [r for r in arq if len(r) == 10]
```

**Cadência do lote:** a cada **1 s OU 500 linhas**, o que vier primeiro; um `commit` por lote; erro faz `rollback` e devolve ao buffer.

```python
# banco.py:13-14
# LOTE: a cada 1 s OU 500 linhas acumuladas, o que vier primeiro. `commit` unico
# por lote; erro faz `rollback` e reconecta na proxima volta.

# banco.py:28-30
LOTE_SEG = 1.0
LOTE_MAX = 500
TETO_LINHAS = 200_000          # ~ teto de memoria: ~40 MB de tuplas
```

**Duas filas, políticas opostas** (`banco.py:7-11`, `portas/persistencia.py:4-10`):

| Fila | Conteúdo | Buffer cheio | Falha de escrita |
|---|---|---|---|
| `arquivo` | book, tick, book_seg | **descarta o MAIS ANTIGO** (`popleft`) | devolve ao buffer, segue |
| `decisao` | entradas/saídas de trade | **sem teto, nunca descarta** | devolve à fila, retry |

**`trade` é round-trip, não evento solto:**

```python
# banco.py:378-401
        if ev.get("evento") == "entrada":
            self._aberto = {
                "aberto_em": datetime.fromtimestamp(ev.get("ts") or time.time()),
                "direcao": ev.get("direcao"), ...
            }
            return
        a = self._aberto or {}
        agora = datetime.fromtimestamp(ev.get("ts") or time.time())
        cur.execute(
            "INSERT INTO trade (aberto_em,fechado_em,symbol,modo,direcao,"
            "entrada,saida,alvo,stop,bruto,liq,motivo,duracao_s) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", ...)
        self._aberto = None
```

A abertura fica em memória (`self._aberto`); **só a saída escreve a linha**. Posição aberta no momento do shutdown não é persistida.

Decisão em `SAVEPOINT` próprio para não derrubar o lote de arquivo (`banco.py:328-342`).

### 4.5 Quais tabelas são **populadas**

Produtor único: `GravadorPostgres` (`adaptadores/postgres.py`), chamado de `wiring.arquiva()` (`wiring.py:165-183`).

| Tabela | Populada? | Como | Onde |
|---|---|---|---|
| `tick` | ✅ **sim** | `execute_values`, lote | `wiring.arquiva` → `gravar_tick` |
| `book` | ✅ **sim** | `execute_values`, 10 linhas/snap | `wiring.arquiva` → `gravar_book` |
| `book_seg` | ✅ **sim** (via `drenar_agregados`) | `execute_values`, 1 linha/s | `wiring.py:182-183` |
| `trade` | ✅ **sim** (só saída, round-trip) | `cur.execute` unitário | `_grava_decisao` |
| `instrumentacao` | ❌ **NÃO** — nenhum INSERT no core | — | só o script de teste `research/etapa6_ida_volta.py` |
| `book_delta_v2` | ❌ **NÃO** — nenhum INSERT em lugar algum | — | schema existe, derivado nunca é materializado |
| `zona` | ❌ **NÃO** — nenhum INSERT em lugar algum | — | schema existe, zonas ficam só em memória até 2026-11 |

As três últimas são **DDL órfão**: o schema prevê, o código não escreve. Para `book_delta_v2` isso é relevante porque `research/bookmap_mecanismo.carrega_consumo()` faz `SELECT ... FROM book_delta_v2` (`bookmap_mecanismo.py:112-129`) — a query devolverá vazio em qualquer banco do pipeline atual.

---

## SEÇÃO 5 — MOTOR DE CÁLCULO

### 5.1 O que existe em `core/python/winbookcore/estrategia.py` (440 linhas)

O arquivo é o **porte fiel** do `estrategia.js` legado (`estrategia.py:1-15`). Ele implementa **A9**, não Volume Profile clássico. Inventário honesto:

| Métrica | Codificada? | Onde | Observação |
|---|---|---|---|
| **POC / VAH / VAL** | ❌ **NÃO EXISTE** | — | nenhuma no `core/`. Existe só em `research/` |
| **Value Area 70%** | ❌ **NÃO EXISTE** | — | idem |
| **Delta (compra−venda)** | ❌ **NÃO EXISTE** no core | — | existe em `research/etapa2_volume_profile.py` e `etapa4_2_features.py` |
| **OFI** | ❌ **NÃO EXISTE** no core | — | só `ofi_aprox` em `research/etapa4_2_features.py:184-187`, **declarado como proxy** |
| **Microprice** | ❌ **NÃO EXISTE no código, em nenhum lugar** | — | `grep -rn "microprice"` → zero |
| **Absorção** | ❌ **NÃO EXISTE** no core | — | só `research/bookmap_mecanismo.py` (visualização) |
| **Exaustão** | ❌ **NÃO EXISTE** no core | — | idem |
| **Zigzag** | ✅ **sim** | `estrategia.py:52-101` | amplitudes de pernada, porte literal **com defeito conhecido mantido** |
| **Zonas por densidade de tempo** | ✅ **sim** | `estrategia.py:116-152` | não é Volume Profile — é *Time at Price* |
| **Percentil p60/p30** | ✅ **sim** | `estrategia.py:39-49` | alvo/stop |
| **Agressão por contagem de ticks** | ✅ **sim** | `estrategia.py:284-291` | `comp`/`vend` em nº de ticks, não volume |
| **Sigma (desvio do mid)** | ✅ **sim** | `estrategia.py:427-440` | *"descritor de volatilidade, não sinal"* |

#### Zigzag — com defeito registrado

```python
# estrategia.py:52-101
def zigzag(mid, limiar=FILTRO_ZIG):
    """Amplitudes de pernada: |pivo - pivo anterior|.

    PORTE LITERAL de zigzag() do estrategia.js, INCLUSIVE UM DEFEITO CONHECIDO.
    Nao "conserte" isso sem medir: o A9 (04-HIPOTESES, 05-RESULTADOS) foi
    validado com ESTE comportamento, e trocar muda o historico de pernadas de
    forma silenciosa.
    ...
    Efeito medido: 245 pernadas contra 339 de um zigzag de direcao explicita
    (-28%), mas p60/p30/mediana IDENTICOS (100/70/90).
    """
    n = len(mid)
    if n < 3:
        return []
    pivos = []
    tend = 0
    ext = mid[0]
    for i in range(1, n):
        v = mid[i]
        if tend >= 0:
            if v > ext:
                ext = v
            elif ext - v >= limiar:
                pivos.append(ext)
                tend = -1
                ext = v
        if tend <= 0:
            if v < ext:
                ext = v
            elif v - ext >= limiar:
                pivos.append(ext)
                tend = 1
                ext = v
```

O defeito: `tend` começa em `0`, que satisfaz `>= 0` **e** `<= 0`, então os dois ramos rodam na mesma barra.

#### Zonas — densidade de **tempo**, não de volume

```python
# estrategia.py:116-152
def zonas_de(mids):
    """Zonas por densidade de tempo: precos onde o mid passou > 1.5x a media.

    PORTE LITERAL de zonasDe() do estrategia.js. Dois comportamentos do
    original que parecem bug mas estao fixados por teste ...
    2. Nao ha limite superior de largura. Todos os precos "fortes" do dia viram
       uma unica zona de `min` a `max`, mesmo com centenas de pontos entre eles.
    """
    if not mids:
        return []
    cont = {}
    for m in mids:
        p = arredonda_tick(m)
        cont[p] = cont.get(p, 0) + 1
    ...
    media = sum(vals) / len(vals)
    fortes = sorted(p for p, n in cont.items() if n > media * 1.5)
```

#### Entrada — borda da zona + agressão dominante

```python
# estrategia.py:163-183
def decisao_entrada(mid, comp, vend, zonas, alvo, stop):
    """Devolve (dir, borda) ou (0, None). Porte de procuraEntrada()."""
    if comp + vend < AGRESSAO_MIN:
        return 0, None
    if alvo is None or stop is None:
        return 0, None
    for lo, hi in zonas:
        na_hi = abs(mid - hi) <= CAMPO
        na_lo = abs(mid - lo) <= CAMPO
        if not na_hi and not na_lo:
            continue
        if na_hi and comp >= vend * FATOR_AGRESSAO:
            return 1, hi
        if na_lo and vend >= comp * FATOR_AGRESSAO:
            return -1, lo
    return 0, None
```

#### Agressão — contagem de ticks

```python
# estrategia.py:284-291
    def agressao(self):
        comp = vend = 0
        for _, lado in self._ticks:
            if lado > 0:
                comp += 1
            elif lado < 0:
                vend += 1
        return comp, vend
```

### 5.2 Constantes do topo (`estrategia.py:22-36`) — valores exatos

```python
# --- parametros fixos (docs/04-HIPOTESES.md A9: "nao tocar por 5 sessoes") ---
TICK = 5                      # tamanho do tick do WIN em pontos
CAMPO = 2 * TICK              # 10 pts: distancia da borda para "no nivel"
ALVO_PCT = 60                 # alvo = percentil 60 das pernadas
STOP_PCT = 30                 # stop = percentil 30 das pernadas
CUSTO = 7.5                   # pts por round trip (spread + corretagem)
FILTRO_ZIG = 50               # amplitude minima para contar pernada
JAN_MEMORIA = 6000            # snaps na janela curta (zonas) ~10 min
JAN_DIA = 120_000             # snaps do dia (pernadas)
JAN_DIA_MAX = 200_000         # teto absoluto (igual estrategia.js)
JANELA_AGRESSAO = 30.0        # segundos da janela de agressao
AGRESSAO_MIN = 50             # contratos minimos para tentar entrada
FATOR_AGRESSAO = 1.5          # agressao dominante precisa ser >= 1.5x o oposto
PERNADAS_MIN = 8              # sem historico de pernada nao se arrisca
CONFIRMACAO_REAL = "CONFIRMO"
```

| Constante | Valor | Significado |
|---|---|---|
| `TICK` | `5` | tick do WIN em pontos |
| `CAMPO` | `10` | janela de "no nível" (2 ticks) |
| `ALVO_PCT` | `60` | alvo = p60 das pernadas |
| `STOP_PCT` | `30` | stop = p30 das pernadas |
| `CUSTO` | `7.5` | pts/round-trip |
| `FILTRO_ZIG` | `50` | amplitude mínima de pernada |
| `JAN_MEMORIA` | `6000` | snaps da janela de zonas (~10 min @10 Hz) |
| `JAN_DIA` | `120_000` | snaps do dia para pernadas |
| `JAN_DIA_MAX` | `200_000` | teto absoluto (deque `maxlen`) |
| `JANELA_AGRESSAO` | `30.0` | segundos |
| `AGRESSAO_MIN` | `50` | **mínimo em contagem de ticks**, apesar do comentário dizer "contratos" |
| `FATOR_AGRESSAO` | `1.5` | dominância |
| `PERNADAS_MIN` | `8` | amostra mínima |
| `CONFIRMACAO_REAL` | `"CONFIRMO"` | trava de modo real |

Nota factual: o comentário de `JAN_MEMORIA` diz *"~10 min"*, mas a 10 snaps/s dá **10 minutos** apenas se todo snapshot for distinto — e `empurra()` deduplica por mid (`estrategia.py:267-270`), então o deque enche mais lentamente em mercado parado.

### 5.3 Hardcoded vs configurável

**Hardcoded (módulo-constante, sem leitura de env/config):**
- **Todas** as 15 constantes acima. Não há `os.getenv` em `estrategia.py`.
- `pct()` — interpolação linear fixa.
- O comportamento do zigzag (defeito mantido deliberadamente).
- `zonas_de` — limiar `media * 1.5`, largura mínima `TICK * 2`, tudo literal.
- `_desvio()` — desvio amostral (`n-1`).
- `arredonda_tick` — half-up fixo (não banker's), por causa dos 97,1% de mids terminando em `.5`.

**Configurável:**
- `modo` (`paper`/`real`) e `simbolo` — via construtor `MotorA9(simbolo=..., modo=...)`.
- `relogio` — injetável (`estrategia.py:194-200`), permite teste determinístico.
- `envia_ordem` — callable injetado.
- Deliberadamente **não** configuráveis, por comentário: *"docs/04-HIPOTESES.md A9: 'não tocar por 5 sessões'"*.

A duplicação `domínio/a9.py` (versão tipada, com os mesmos algoritmos) existe em paralelo ao `estrategia.py`; ambas descrevem os mesmos dois comportamentos "bug fixado por teste".

### 5.4 Volume Profile em `research/` — o que existe de verdade

| Arquivo | O que implementa | Nível |
|---|---|---|
| `research/etapa2_volume_profile.py` | **Volume Profile completo**: `perfil()`, `perfil_developing()`, `zonas()` com **POC/VAH/VAL** e **HVN/LVN** | Produção de pesquisa |
| `research/etapa4_2_features.py` | `zonas()` compacta (POC/VAH/VAL) + features de microestrutura | Pesquisa |
| `research/bookmap_mecanismo.py` | `perfil_dia()` (POC + HVN/LVN), absorção, exaustão | Visualização |
| `research/etapa13_toque_vp.py` | Entrada no toque do POC (estudo estatístico) | Pesquisa |
| `research/grafico_volume_profile.py` | Plot do perfil | Visualização |
| `research/etapa3_mecanismos*.py` | Mecanismos de absorção/exaustão | Pesquisa |
| `research/referencia/win-estrategia/scripts/grade_atr_poc.py` | Grade ATR vs POC (projeto referência externo) | Referência |

#### `etapa2_volume_profile.py` — POC/VAH/VAL/HVN/LVN real

```python
# research/etapa2_volume_profile.py:64-90
def perfil(ticks):
    """Volume at price a partir de negocios. Sem rateio.

    Retorna dict com: vol_por_preco, compra, venda, delta, total.
    """
    vol = defaultdict(float)
    compra = defaultdict(float)
    venda = defaultdict(float)
    sem_lado = defaultdict(float)
    for _ts, preco, v, lado in ticks:
        vol[preco] += v
        if lado > 0:
            compra[preco] += v
        elif lado < 0:
            venda[preco] += v
        else:
            sem_lado[preco] += v
    delta = {p: compra.get(p, 0.0) - venda.get(p, 0.0) for p in vol}
    return {
        "vol_por_preco": dict(vol),
        "compra": dict(compra),
        "venda": dict(venda),
        "sem_lado": dict(sem_lado),
        "delta": delta,
        "total": sum(vol.values()),
        "n_trades": len(ticks),
    }
```

Value Area por expansão clássica a partir do POC (`pct_valor=70.0`):

```python
# research/etapa2_volume_profile.py:99-137
def zonas(p, pct_valor=70.0):
    """Value Area pelo metodo classico (expansao a partir do POC).

    POC  = preco de maior volume negociado.
    VAH  = limite superior da Value Area.
    VAL  = limite inferior.
    HVN  = pico local com volume >= 2.0x a media por preco, com vizinhanca
           de +-3 precos (15 pontos) monotonica em direcao ao pico.
    LVN  = vale local com volume <= 0.4x a media, mesma vizinhanca.
    """
    ...
    poc = max(vol, key=lambda k: vol[k])

    meta = total * pct_valor / 100.0
    acum = vol[poc]
    lo = hi = precos.index(poc)

    while acum < meta and (lo > 0 or hi < len(precos) - 1):
        v_baixo = vol[precos[lo - 1]] if lo > 0 else -1
        v_cima = vol[precos[hi + 1]] if hi < len(precos) - 1 else -1
        if v_cima >= v_baixo and hi < len(precos) - 1:
            hi += 1
            acum += vol[precos[hi]]
        elif lo > 0:
            lo -= 1
            acum += vol[precos[lo]]
        else:
            break

    val, vah = precos[lo], precos[hi]
```

Com regra anti-look-ahead obrigatória (`etapa2_volume_profile.py:11-14`):

```
REGRA ANTI-LOOK-AHEAD (obrigatoria)
    - `perfil_estatico(dia D)` = perfil completo de D. Pode ser usado para
      formar zonas que valem para D+1. NUNCA para D.
    - `developing(dia D, t)` = perfil acumulado usando SOMENTE ticks com ts <= t.
```

#### Absorção e exaustão — `bookmap_mecanismo.py` (declaradas, não otimizadas)

```python
# research/bookmap_mecanismo.py:75-79
# criterios (declarados, os mesmos da Etapa 3 — nada otimizado aqui)
JANELA_EFI = 3.0      # segundos para medir eficiencia
P_VOL = 75            # volume no p75
P_EFI = 40            # eficiencia no p40
RAZAO_EXA = 0.30      # exaustao: eficiencia cai a 30% da anterior
```

Eficiência = deslocamento / volume na janela:

```python
# research/bookmap_mecanismo.py:145-151
        vol = sum(x[2] for x in sub)
        desl = abs(sub[-1][1] - sub[0][1])
        comp = sum(x[2] for x in sub if x[3] > 0)
        vend = sum(x[2] for x in sub if x[3] < 0)
        out.append({"t": t, "vol": vol, "desl": desl,
                    "efi": (desl / vol) if vol > 0 else None,
                    "comp": comp, "vend": vend})
```

Absorção = volume ≥ p75 **e** eficiência ≤ p40 na mesma janela; exaustão = eficiência cai a ≤30% da anterior (`bookmap_mecanismo.py:423-425`).

#### OFI — só como proxy declarado

```python
# research/etapa4_2_features.py:184-187
# OFI aproximado (1a ordem): dq_bid - dq_ask no topo
# OFI classico usa eventos de bid/ask. Sem evento identificado, usamos a
# variacao liquida do topo como proxy — DECLARADO como aproximacao.
df["ofi_aprox"] = df["d_vbid0"].fillna(0) - df["d_vask0"].fillna(0)
```

O cabeçalho do arquivo é explícito sobre o que **não** constrói: *"OFI 'verdadeiro' — não temos eventos de add/cancel identificados"*.

### 5.5 Resumo do gap core ↔ research

| Capacidade | `core/` (tempo real) | `research/` (offline) |
|---|---|---|
| POC / VAH / VAL | ❌ | ✅ |
| Value Area 70% | ❌ | ✅ |
| HVN / LVN | ❌ | ✅ |
| Delta por preço | ❌ | ✅ |
| OFI (proxy) | ❌ | ✅ declarado proxy |
| Microprice | ❌ **em lugar nenhum** | ❌ |
| Absorção / exaustão | ❌ | ✅ (visualização) |
| Zigzag / zonas (tempo) | ✅ | — |
| Agressão por ticks | ✅ | ✅ |

O motor em produção (`estrategia.py`) **não** usa Volume Profile. Opera sobre densidade de **tempo** (`zonas_de`) e agressão por **contagem de ticks**. Volume Profile é território exclusivo de `research/`, e nunca foi promovido ao core.
