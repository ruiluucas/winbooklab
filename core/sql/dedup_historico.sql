-- Limpeza ÚNICA das duplicatas históricas (04/12/2026 — achado N3).
--
-- POR QUE ESTE ARQUIVO EXISTE
--   `01-schema.sql` ganhou `tick_natural_uidx` e `book_natural_uidx`. Num
--   banco que JÁ tem dado duplicado, `CREATE UNIQUE INDEX` FALHA — e o core
--   não sobe se o DDL for aplicado no boot.
--
--   Medido neste banco em 04/12/2026, ANTES da limpeza:
--       book : 27.752 grupos duplicados por (symbol, ts, lado, nivel)
--       tick : 0 duplicatas por (symbol, time_msc, t_recv_ns)
--
--   Depois de rodar este arquivo, `01-schema.sql` aplica sem erro.
--
-- QUEM SOBREVIVE
--   O `ctid` MENOR de cada grupo. Em tabela sem escrita concorrente (rode com
--   a coleta PARADA) isso é a linha fisicamente mais antiga. As linhas são
--   idênticas no negócio — só a instrumentação de latência difere, e a
--   primeira é a que corresponde ao instante original.
--
-- COMO RODAR (com a coleta parada)
--   docker exec -i wbl-db psql -U postgres -d mercado < core/sql/dedup_historico.sql
--
-- NÃO É IDEMPOTENTE E NÃO PRECISA SER: rodar de novo não apaga nada de novo
-- (não sobra duplicata). Mas é DESTRUTIVO: faça backup se o histórico
-- importa.
--
--   docker exec wbl-db pg_dump -U postgres -d mercado -t book -t tick \
--       -Fc > ~/wbl-antes-dedup.dump

\echo '== ANTES =='
SELECT 'book duplicado' AS t, count(*) AS grupos FROM (
    SELECT 1 FROM book
    GROUP BY symbol, ts, lado, nivel, preco HAVING count(*) > 1
) x
UNION ALL
SELECT 'tick duplicado', count(*) FROM (
    SELECT 1 FROM tick
    GROUP BY symbol, time_msc, t_recv_ns HAVING count(*) > 1
) y;

BEGIN;

-- BOOK: mantém o ctid mínimo de cada (symbol, ts, lado, nivel).
DELETE FROM book b
WHERE b.ctid > (
    SELECT min(b2.ctid) FROM book b2
    WHERE b2.symbol = b.symbol
      AND b2.ts     = b.ts
      AND b2.lado   = b.lado
      AND b2.nivel  = b.nivel
      AND b2.preco  = b.preco
);

-- TICK: mesma ideia, com a chave do tick.
DELETE FROM tick t
WHERE t.ctid > (
    SELECT min(t2.ctid) FROM tick t2
    WHERE t2.symbol     = t.symbol
      AND t2.time_msc   = t.time_msc
      AND t2.t_recv_ns  = t.t_recv_ns
);

COMMIT;

\echo '== DEPOIS =='
SELECT 'book duplicado' AS t, count(*) AS grupos FROM (
    SELECT 1 FROM book
    GROUP BY symbol, ts, lado, nivel, preco HAVING count(*) > 1
) x
UNION ALL
SELECT 'tick duplicado', count(*) FROM (
    SELECT 1 FROM tick
    GROUP BY symbol, time_msc, t_recv_ns HAVING count(*) > 1
) y;

-- Os índices (se o schema ainda não os criou):
CREATE UNIQUE INDEX IF NOT EXISTS book_natural_uidx
    ON book (symbol, ts, lado, nivel, preco);
CREATE UNIQUE INDEX IF NOT EXISTS tick_natural_uidx
    ON tick (symbol, time_msc, t_recv_ns);

\echo '== INDICES UNICOS =='
SELECT indexname FROM pg_indexes
WHERE tablename IN ('book', 'tick') AND indexname LIKE '%_natural_uidx';
