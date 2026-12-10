from __future__ import annotations

from datetime import datetime, timedelta

HORAS_PADRAO = 24
HORAS_MAX = 24 * 7

BALDE_PADRAO = 60

class LeitorHistorico:

    def __init__(self, dsn: str | None):
        self.dsn = dsn

    def disponivel(self) -> bool:
        return bool(self.dsn)

    def sessoes(self, simbolo: str | None = None, min_linhas: int = 1000) -> dict:
        if not self.dsn:
            return {"ok": False, "dias": []}
        sql = """
        SELECT date_trunc('day', ts)::date AS d, count(*) AS n
        FROM book WHERE symbol = %(sym)s
        GROUP BY 1 HAVING count(*) >= %(min)s
        ORDER BY 1 DESC LIMIT 60
        """
        try:
            import psycopg
            with psycopg.connect(self.dsn, connect_timeout=5,
                                 autocommit=True) as cn:
                with cn.cursor() as cur:
                    cur.execute(sql, {"sym": simbolo or "WINZ26", "min": min_linhas})
                    linhas = cur.fetchall()
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "dias": [], "msg": f"banco: {str(e)[:120]}"}
        return {"ok": True, "dias": [{"dia": str(d), "linhas": n} for d, n in linhas]}

    def candles(self, horas: int = HORAS_PADRAO, balde: int = BALDE_PADRAO,
                simbolo: str | None = None, dia: str | None = None) -> dict:
        if not self.dsn:
            return {"ok": False, "candles": [], "msg": "sem banco configurado"}

        horas = max(1, min(int(horas), HORAS_MAX))
        balde = max(15, min(int(balde), 3600))

        if dia:
            filtro = "b.ts >= %(de)s::date AND b.ts < (%(de)s::date + interval '1 day')"
            params = {"sym": simbolo or "WINZ26", "de": dia, "balde": balde}
        else:
            filtro = ("b.ts > (SELECT max(ts) FROM book WHERE symbol = %(sym)s)"
                      " - make_interval(hours => %(horas)s)")
            params = {"sym": simbolo or "WINZ26", "horas": horas, "balde": balde}

        sql = f"""
        WITH mids AS (
            SELECT date_trunc('second', b.ts) AS s,
                   max(CASE WHEN b.lado = 2 THEN b.preco END) AS bid,
                   min(CASE WHEN b.lado = 1 THEN b.preco END) AS ask
            FROM book b
            WHERE b.symbol = %(sym)s AND {filtro}
            GROUP BY 1
        ),
        preco AS (
            SELECT s, (bid + ask) / 2.0 AS mid
            FROM mids WHERE bid IS NOT NULL AND ask IS NOT NULL
        )
        SELECT to_timestamp(floor(extract(epoch FROM s) / %(balde)s) * %(balde)s) AS t,
               (array_agg(mid ORDER BY s))[1]      AS o,
               max(mid)                            AS h,
               min(mid)                            AS l,
               (array_agg(mid ORDER BY s DESC))[1] AS c
        FROM preco
        GROUP BY 1
        ORDER BY 1
        """
        try:
            import psycopg
        except ImportError:
            return {"ok": False, "candles": [], "msg": "psycopg ausente"}

        sym = simbolo or "WINZ26"
        params.setdefault("sym", sym)
        try:
            with psycopg.connect(self.dsn, connect_timeout=5,
                                 autocommit=True) as cn:
                with cn.cursor() as cur:
                    cur.execute(sql, params)
                    linhas = cur.fetchall()
        except Exception as e:  # noqa: BLE001 — banco fora não pode derrubar o app
            return {"ok": False, "candles": [], "msg": f"banco: {str(e)[:120]}"}

        if not linhas:
            return {"ok": True, "candles": [], "n": 0,
                    "msg": "sem dado no periodo", "de": None, "ate": None}

        candles = [[int(r[0].timestamp()), float(r[1]), float(r[2]), float(r[3]), float(r[4])]
                   for r in linhas if r[1] is not None]
        return {
            "ok": True,
            "candles": candles,
            "n": len(candles),
            "de": linhas[0][0].isoformat(),
            "ate": linhas[-1][0].isoformat(),
        }
