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

DELETE FROM book b
WHERE b.ctid > (
    SELECT min(b2.ctid) FROM book b2
    WHERE b2.symbol = b.symbol
      AND b2.ts     = b.ts
      AND b2.lado   = b.lado
      AND b2.nivel  = b.nivel
      AND b2.preco  = b.preco
);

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

CREATE UNIQUE INDEX IF NOT EXISTS book_natural_uidx
    ON book (symbol, ts, lado, nivel, preco);
CREATE UNIQUE INDEX IF NOT EXISTS tick_natural_uidx
    ON tick (symbol, time_msc, t_recv_ns);

\echo '== INDICES UNICOS =='
SELECT indexname FROM pg_indexes
WHERE tablename IN ('book', 'tick') AND indexname LIKE '%_natural_uidx';
