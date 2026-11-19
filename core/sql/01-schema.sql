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
    t_recv_ns     bigint
);

SELECT create_hypertable('tick', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS tick_sym_ts_idx ON tick (symbol, ts DESC);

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
    volume double precision NOT NULL
);

SELECT create_hypertable('book', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS book_sym_ts_idx ON book (symbol, ts DESC);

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

COMMENT ON TABLE  book      IS 'Snapshot do livro (5 bids + 5 asks). lado 2=bid, lado 1=ask.';
COMMENT ON TABLE  book_seg  IS 'Agregado de 1s. Nome distinto de book_1s (view legada) para evitar colisão.';
COMMENT ON TABLE  tick      IS 'Negócios. lado_inferido é inferência nossa, não flag do MT5.';
COMMENT ON COLUMN book_delta_v2.evento IS 'vol_down não distingue execução de cancelamento.';
