"""ADAPTADOR: ler histórico do banco para o app.

POR QUE ESTE ARQUIVO EXISTE
    O app é cliente puro: ele nunca abre conexão com o Postgres. Ao vivo, o
    dado vem do MT5 pela ponte e é empurrado pelo WebSocket. Ao abrir, porém,
    a tela nascia vazia — o operador tinha 3,3 milhões de linhas de book
    gravadas e via só o instante do boot.

    LOCALIZAÇÃO: este arquivo é ADAPTADOR, não caso de uso. A regra de
    arquitetura do projeto (`tests/test_arquitetura.py`) proíbe `aplicacao/` de
    importar biblioteca de I/O — e este módulo importa `psycopg`. Ele chegou a
    ficar em `aplicacao/` e quebrou dois testes; a correção foi mover para
    `adaptadores/`, que é onde psycopg mora. O caso de uso (`tratar_comando`)
    recebe o leitor por injeção e nunca importa o driver.

    A divisão fica assim, e ela respeita a regra do projeto:
        AO VIVO  = ponte -> core -> WebSocket
        PASSADO  = banco -> core -> WebSocket   (o app pede, o core responde)
    O app continua sem `pg`, sem DSN e sem acesso ao banco.

FORMATO DA RESPOSTA (virada em candles)
    O app desenha candles; o banco guarda snapshots de 100 ms. Mandar 10 mil
    linhas por segundo de tela seria desperdício — então a agregação acontece
    AQUI, no SQL, e o app recebe pronto.

POR QUE PELA TABELA `book` E NÃO `book_seg`
    `book_seg` existia com o tipo errado (`nivel_bid smallint`) e ficou vazio
    até 19/11. `book` é o registro canônico e tem os 3,3M de linhas.
"""
from __future__ import annotations

from datetime import datetime, timedelta

# Quantas horas de passado por padrão, e o teto duro.
HORAS_PADRAO = 24
HORAS_MAX = 24 * 7

# Balde do candle, em segundos. 60 = 1 min, que é o timeframe inicial do app.
BALDE_PADRAO = 60


class LeitorHistorico:
    """Lê o book do banco e devolve candles prontos para desenho."""

    def __init__(self, dsn: str | None):
        self.dsn = dsn

    def disponivel(self) -> bool:
        return bool(self.dsn)

    def sessoes(self, simbolo: str | None = None, min_linhas: int = 1000) -> dict:
        """Dias que têm dado de verdade, do mais recente para o mais antigo.

        `min_linhas` existe porque um dia com 100 linhas (coletor subiu e caiu)
        não é uma sessão — é ruído. O app usa esta lista para deixar o operador
        escolher de onde carregar.
        """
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
            # PSYCOPG 3 (02/12/2026): `connect` do pacote, sem `psycopg2`.
            #   `connect_timeout=5` continua válido (é libpq). O contexto
            #   `with connect(...)` faz COMMIT no fim e ROLLBACK em exceção —
            #   igual ao psycopg2, então nada muda no comportamento.
            #   Autocommit explícito: estas são LEITURAS puras. Sem isso o
            #   psycopg3 abre transação e mantém snapshot por mais tempo.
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
        """Candles OHLC do mid, agregados no SQL.

        MODOS
          - `dia="2026-11-18"`: só aquela sessão (é o que o app pede ao abrir).
          - sem `dia`: as últimas `horas` horas contadas do ÚLTIMO dado gravado.

        POR QUE ANCORAR EM `max(ts)` E NÃO EM `now()`
            O bancos desta operação tem buracos: se o coletor ficou fora (DSN
            errado, docker reiniciado, mercado fechado), `now() - 24h` devolve
            quase nada ou nada, sem explicar. Ancorado no último dado, a janela
            sempre mostra o que existe de verdade.

        Devolve {"ok", "candles": [[t,o,h,l,c], ...], "de", "ate", "n", "msg"}.
        """
        if not self.dsn:
            return {"ok": False, "candles": [], "msg": "sem banco configurado"}

        horas = max(1, min(int(horas), HORAS_MAX))
        balde = max(15, min(int(balde), 3600))  # 15 s .. 1 h

        # Janela: um dia explícito, ou as últimas N horas ancoradas no último dado.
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
