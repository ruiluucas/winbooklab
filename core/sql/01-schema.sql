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

-- ---------------------------------------------------------------- tick ----
-- Um registro por negócio. `lado_inferido` vem da regra do coletor:
--   last >= ask -> 1 (compra agressiva)
--   last <= bid -> -1 (venda agressiva)
--   0 = indeterminado
-- O MT5 não expõe flag de agressor; essa coluna é inferência nossa, e a
-- análise tem que declarar isso.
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
    -- ---- instrumentacao de latencia (ETAPA 6, 20/11/2026) --------------
    -- Quatro marcas para separar as etapas do caminho:
    --   t_mt5 (time_msc, hora do SERVIDOR) -> ponte -> coletor -> commit
    -- REGRA: relogios diferentes NUNCA se subtraem. time_msc e hora do
    -- servidor MT5; os *_ns sao relogios locais dos processos. Comparar
    -- time_msc com t_ponte_ns da a diferenca de FUSO (180 min), nao latencia.
    --   t_ponte_ns    relogio da PONTE (Wine) ao serializar o tick
    --   t_commit_ns   relogio do COLETOR apos o commit do lote
    --   rtt_ponte_ns  RTT da ultima medicao de ida-e-volta da ponte
    --   flags_tick    `flags` cru do MT5, nao interpretado
    -- NULL = nao medido (todo o historico anterior a 20/11/2026).
    t_ponte_ns    bigint,
    t_commit_ns   bigint,
    rtt_ponte_ns  bigint,
    flags_tick    integer,
    -- ---- procedencia (20/11/2026) ---------------------------------------
    -- Hash curto do codigo do coletor que produziu a linha (ver
    -- `winbookcore/versao.py`). Existe porque em 20/11 nao havia como provar
    -- com que versao um dia de dados foi gerado — a hipotese do buraco de
    -- 19/11 teve que ser reconstruida do log do container.
    -- NULL = linha anterior a 20/11/2026.
    versao        text
);

SELECT create_hypertable('tick', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS tick_sym_ts_idx ON tick (symbol, ts DESC);

-- UNIQUE DO TICK (04/12/2026 — achado N3)
--   Mesmo problema do `book`: re-poll após reconexão regrava o que já está
--   no banco. Aqui a chave natural é (symbol, time_msc, t_recv_ns) — o
--   negócio do MT5 MAIS o instante local de recepção.
--
--   MEDIDO no banco real (04/12/2026): 430.752 linhas, ZERO duplicatas por
--   esta chave. É o que permite criar o índice sem falhar.
--
--   `t_recv_ns` entra porque dois negócios podem ter o mesmo `time_msc`
--   (o MT5 carimba em milissegundos e há rajadas): sem ele, a UNIQUE
--   descartaria negócio legítimo, que é pior que duplicar.
CREATE UNIQUE INDEX IF NOT EXISTS tick_natural_uidx
    ON tick (symbol, time_msc, t_recv_ns);

-- ---------------------------------------------------------------- book ----
-- Snapshot do livro: 10 linhas por instante (5 bids + 5 asks).
-- CONVENÇÃO DO MT5 (importante, e fonte de bug se invertida):
--   lado = 2 -> BID (compra), e o preço vem em ordem DECRESCENTE
--   lado = 1 -> ASK (venda),  e o preço vem em ordem CRESCENTE
-- Portanto: melhor bid = max(preco) do lado 2; melhor ask = min(preco) do lado 1.
CREATE TABLE IF NOT EXISTS book (
    ts     timestamptz      NOT NULL,
    symbol text             NOT NULL,
    lado   smallint         NOT NULL,
    nivel  smallint,
    preco  double precision NOT NULL,
    volume double precision NOT NULL,
    -- ---- instrumentacao de latencia (ETAPA 6, 20/11/2026) --------------
    -- O book nao tinha timestamp proprio nenhum. Repetido nas 10 linhas do
    -- snapshot: e o mesmo instante de captura. Mesmas regras do `tick`.
    t_recv_ns     bigint,
    t_ponte_ns    bigint,
    t_commit_ns   bigint,
    rtt_ponte_ns  bigint,
    -- ---- procedencia (20/11/2026) -- mesmo racional do `tick` -------------
    versao        text
);

SELECT create_hypertable('book', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS book_sym_ts_idx ON book (symbol, ts DESC);

-- UNIQUE DO BOOK (04/12/2026 — achado N3)
--   Re-poll depois de reconexão gravava o MESMO snapshot de novo. Medido no
--   banco real: 27.752 grupos duplicados por (symbol, ts).
--
-- A chave é (symbol, ts, lado, nivel, PRECO). `ts` se repete nas 10 linhas
--   do snapshot (mesmo instante de captura, como o schema documenta), então
--   sozinho não identifica a linha.
--
--   `preco` ENTRA porque (symbol, ts, lado, nivel) sozinho REJEITA DADO
--   LEGÍTIMO: medido num Postgres de teste, um segundo snapshot no mesmo
--   microssegundo com preço diferente (100.0 -> 100.9) foi rejeitado como
--   duplicata. Perder dado real é pior que duplicar.
--
--   `t_recv_ns` NÃO serve como chave: medido no banco real, é o MESMO nas
--   10 linhas do snapshot e muda a cada re-poll — ou seja, nunca colide, e
--   portanto nunca deduplicaria nada.
--
--   CREATE UNIQUE INDEX em vez de UNIQUE inline na tabela: assim vale
--   também para bancos que já existiam antes desta mudança (`IF NOT EXISTS`
--   torna idempotente). Linhas duplicadas ANTIGAS continuam lá — este
--   índice não as apaga, e criar um UNIQUE sobre dado duplicado FALHA. Ver
--   `scripts/dedup_historico.sql` para a limpeza única.
CREATE UNIQUE INDEX IF NOT EXISTS book_natural_uidx
    ON book (symbol, ts, lado, nivel, preco);

-- --------------------------------------------------------- book_delta_v2 --
-- Diferença entre dois snapshots consecutivos, por preço.
-- `evento` classifica a mudança:
--   vol_up       -- volume subiu em preço que já estava na janela (reforço)
--   vol_down     -- volume caiu em preço que já estava na janela (consumo OU cancelamento)
--   entrou_janela-- preço novo apareceu na janela de 5 níveis
--   saiu_janela  -- preço saiu da janela
-- ATENÇÃO: vol_down NÃO distingue execução de cancelamento. Separar exige
-- reconciliar com a fita (tick). Ver docs/06-BECOS-SEM-SAIDA.md do repo de pesquisa.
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

-- ------------------------------------------------------------- trades -----
-- Trades executados pelo core (paper e real), para auditoria.
-- `modo` separa simulação de dinheiro real: nunca misturar as duas séries
-- numa análise de performance.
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

-- ------------------------------------------------------------- zonas ------
-- Regiões de preço onde o mid passou tempo acima do normal (densidade de
-- tempo). Persistidas porque a pesquisa precisa saber se uma zona de ontem
-- ainda vale hoje — pergunta que o backtest faz e o tempo real não pode.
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

-- ------------------------------------------------------------- book_seg ---
-- Agregado de um segundo de book. É o que o core grava em lote.
--
-- NOME: `book_seg`, não `book_1s`. O nome `book_1s` já existia no banco legado
-- como VIEW do projeto antigo, e reaproveitá-lo criaria duas coisas diferentes
-- com o mesmo nome (uma view lá, uma tabela aqui). `book_seg` evita a colisão.
--
-- Por que existe: o app pergunta "como estava o book no segundo X" milhares de
-- vezes. Ler de `book` (10 linhas por snapshot × 8,5 snap/s) responde em
-- segundos; ler daqui responde em milissegundos.
-- As colunas têm de casar com o `INSERT` de `banco.py::SCHEMA["agregado"]`
-- (ts,symbol,bid,ask,mid,nivel_bid,nivel_ask,vol_bid,vol_ask,n_snap). Estavam
-- divergentes: aqui havia `obi` e faltava `n_snap`, então um banco criado pelo
-- initdb recusava TODO agregado ("column n_snap does not exist") e a captura
-- perdia o book por segundo. Mesma família do bug do ADR-0009; o
-- `test_gravador.py` cobre `trade`, não `book_seg`.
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

-- -------------------------------------------------------- instrumentacao --
-- Uma linha por medição de ida-e-volta da ponte, separada do dado de mercado.
--
-- POR QUE TABELA PROPRIA
--   `rtt_ponte_ns` no `tick`/`book` mede a chamada que TROUXE aquele dado.
--   Esta tabela mede a ponte sozinha, em regime de pacemaker, incluindo os
--   instantes em que o mercado nao tem negocio. Sem isso, um RTT alto nao se
--   distingue de ausencia de dado — que foi a confusao de 19/11.
--
-- Ate 21/11/2026 esta tabela existia apenas em `banco.py::DDL_COMANDOS`
-- (criada por ALTER em runtime) e NUNCA foi populada: 0 linhas.
CREATE TABLE IF NOT EXISTS instrumentacao (
    ts          timestamptz  NOT NULL,
    symbol      text         NOT NULL,
    rtt_ns      bigint,
    ok          boolean,
    erro        text
);

CREATE INDEX IF NOT EXISTS instrumentacao_ts_idx ON instrumentacao (ts DESC);

SELECT create_hypertable('instrumentacao', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '7 days');

-- ------------------------------------------------------------ cobertura ----
-- ONDE A CAPTURA PAROU (05/12/2026, auditoria de durabilidade)
--
-- O PROBLEMA QUE ISTO RESOLVE
--   A cobertura de fita (`CursorDeRecuperacao.ultimo_coberto_s`) vivia SÓ em
--   memória. Se o processo morresse (SIGKILL, OOM, reboot), a memória ia
--   junto: no boot seguinte `ultimo_coberto_s = 0`, que `planejar()` lê como
--   "começo de sessão, não há referência" — e o furo entre a última linha
--   gravada e a abertura do pregão NÃO era recuperado por ninguém.
--
--   Medido: a janela exposta ao SIGKILL é de até 0,3 s (estado.ticks 0,2 s +
--   lote_seg 0,1 s). O MT5 reenvia qualquer intervalo por `from_epoch_s`, com
--   paginação. Não recuperar era escolha, não limitação.
--
-- POR QUE UMA TABELA E NÃO UMA COLUNA EM `tick`
--   O que se quer lembrar é o CURSOR, não a linha. Guardar aqui permite
--   escrever a cada lote sem tocar no caminho quente de gravação, e sobrevive
--   a `TRUNCATE tick` (o cursor não é derivável só de max(ts) quando o último
--   lote foi descartado por teto).
--
-- `symbol` na chave: dois instrumentos podem estar em cobertura ao mesmo tempo
-- (WIN e WDO), cada um com o seu ponto.
CREATE TABLE IF NOT EXISTS cobertura (
    symbol        text         NOT NULL PRIMARY KEY,
    ultimo_s      bigint       NOT NULL,   -- epoch S do último segundo COBERTO
    atualizado_em timestamptz  NOT NULL DEFAULT now(),
    versao        text                     -- hash do coletor que gravou
);


-- ---------------------------------------------------------- compressao ----
-- NATIVA DO TIMESCALEDB. Sem isto o banco cresce sem teto: `book` já estava
-- em 3,37 M linhas com 4 pregoes, ~840 mil/dia (25 M em 30 dias).
--
-- `segmentby = symbol`: consultas filtram por simbolo; juntar chunks do mesmo
-- simbolo comprime melhor.
-- `compress_orderby = 'ts DESC'`: a ordem dominante de leitura e "ultimos N".
--
-- `book` segmenta tambem por `lado, nivel`: os 10 niveis do mesmo snapshot
-- repetem ts e symbol, e agrupar por nivel deixa sequencias do mesmo nivel
-- adjacentes entre snapshots — que e o padrao que a coluna comprime bem.
--
-- 2 dias de folga: chunk recente e o mais escrito; comprimir demais cedo
-- custa CPU de descompressao no hot path. 2 dias deixa os 2 ultimos dias
-- abertos para escrita e os anteriores compactados.
--
-- ATENCAO: comprimir hypertable EXIGE que todas as colunas de `compress_orderby`
-- e `compress_segmentby` existam no chunk. Bancos antigos que nao passaram por
-- `banco.py::DDL_COMANDOS` podem nao ter `versao` — por isso o ALTER abaixo
-- vem antes, idempotente.
ALTER TABLE tick ADD COLUMN IF NOT EXISTS versao text;
ALTER TABLE book ADD COLUMN IF NOT EXISTS versao text;

ALTER TABLE tick SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol',
    timescaledb.compress_orderby   = 'ts DESC'
);

ALTER TABLE book SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol, lado, nivel',
    timescaledb.compress_orderby   = 'ts DESC'
);

SELECT add_compression_policy('tick', INTERVAL '2 days', if_not_exists => TRUE);
SELECT add_compression_policy('book', INTERVAL '2 days', if_not_exists => TRUE);

COMMENT ON TABLE  book      IS 'Snapshot do livro (5 bids + 5 asks). lado 2=bid, lado 1=ask.';
COMMENT ON TABLE  book_seg  IS 'Agregado de 1s. Nome distinto de book_1s (view legada) para evitar colisão.';
COMMENT ON TABLE  tick      IS 'Negócios. lado_inferido é inferência nossa, não flag do MT5.';
COMMENT ON COLUMN book_delta_v2.evento IS 'vol_down não distingue execução de cancelamento.';
