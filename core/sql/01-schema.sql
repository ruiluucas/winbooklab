CREATE EXTENSION IF NOT EXISTS timescaledb;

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
    flags_tick    integer,

    versao        text
);

SELECT create_hypertable('tick', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS tick_sym_ts_idx ON tick (symbol, ts DESC);

CREATE UNIQUE INDEX IF NOT EXISTS tick_natural_uidx
    ON tick (symbol, time_msc, t_recv_ns);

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
    rtt_ponte_ns  bigint,

    versao        text
);

SELECT create_hypertable('book', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS book_sym_ts_idx ON book (symbol, ts DESC);

CREATE UNIQUE INDEX IF NOT EXISTS book_natural_uidx
    ON book (symbol, ts, lado, nivel, preco);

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

CREATE TABLE IF NOT EXISTS cobertura (
    symbol        text         NOT NULL PRIMARY KEY,
    ultimo_s      bigint       NOT NULL,
    atualizado_em timestamptz  NOT NULL DEFAULT now(),
    versao        text
);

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
