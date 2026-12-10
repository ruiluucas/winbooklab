import os
import sqlite3
import sys
import types
from datetime import datetime

import pytest

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "python"))

from winbookcore import banco  # noqa: E402

def _para_sqlite(cmd: str) -> str:
    return (cmd.replace("bigserial PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
               .replace("timestamptz", "timestamp"))

class _ConnSqlite:

    def __init__(self):
        self._conn = sqlite3.connect(":memory:")
        self._conn.isolation_level = None
        self.em_transacao = False
        self.abortada = False

    @property
    def n_transacoes_abertas(self):
        return self._conn.in_transaction

    def _abre(self):
        if not self._conn.in_transaction:
            self._conn.execute("BEGIN")

    def cursor(self):
        return _CursorSqlite(self)

    def commit(self):
        self._conn.execute("COMMIT") if self._conn.in_transaction else None
        self.em_transacao = False
        self.abortada = False

    def rollback(self):
        if self._conn.in_transaction:
            self._conn.execute("ROLLBACK")
        self.em_transacao = False
        self.abortada = False

    def close(self):
        self._conn.close()

    def colunas(self, tabela):
        return [r[1] for r in self._conn.execute(f"PRAGMA table_info({tabela})")]

    def linhas(self, tabela):
        return self._conn.execute(f"SELECT * FROM {tabela}").fetchall()

class _CursorSqlite:

    def __init__(self, conn: "_ConnSqlite"):
        self._dono = conn
        self._c = conn._conn.cursor()

    def execute(self, sql, params=None):
        dono = self._dono
        if dono.abortada and not sql.lstrip().upper().startswith(
                ("ROLLBACK", "SAVEPOINT")):
            raise sqlite3.OperationalError(
                "current transaction is aborted, commands ignored until "
                "end of transaction block")
        if not dono._conn.in_transaction:
            dono._abre()
        try:
            self._c.execute(sql.replace("%s", "?"), params or ())
        except sqlite3.Error:
            dono.abortada = True
            raise
        if sql.lstrip().upper().startswith("ROLLBACK TO"):
            dono.abortada = False
        return self

    def close(self):
        self._c.close()

    def copy(self, sql, params=None):
        return _CopySqlite(self, sql)

class _CopySqlite:

    def __init__(self, cursor: "_CursorSqlite", sql: str):
        self._cursor = cursor
        import re
        m = re.search(r"COPY\s+(\w+)\s*\(([^)]+)\)\s*FROM\s+STDIN",
                      sql, re.IGNORECASE)
        if not m:
            raise sqlite3.OperationalError(f"COPY invalido: {sql[:60]}")
        self._tabela = m.group(1)
        self._cols = [c.strip() for c in m.group(2).split(",")]
        self._linhas = []

    def __enter__(self):
        return self

    def write_row(self, row):
        self._linhas.append(tuple(row))

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            marca = "(" + ", ".join("?" * len(self._cols)) + ")"
            sql = (f"INSERT INTO {self._tabela} "
                   f"({', '.join(self._cols)}) VALUES {marca}")
            for linha in self._linhas:
                self._cursor.execute(sql, linha)
        return False

@pytest.fixture
def gravador(monkeypatch):

    falso = types.ModuleType("psycopg")
    falso.connect = lambda *a, **k: _ConnSqlite()
    monkeypatch.setitem(sys.modules, "psycopg", falso)
    g = banco.Gravador("WINZ26", dsn_url="sqlite://")
    conn = _ConnSqlite()
    _aplica_ddl(conn)
    g.conn = conn
    return g, conn

def _aplica_ddl(conn):
    for cmd in banco.DDL_COMANDOS:
        try:
            conn._conn.execute(_para_sqlite(cmd))
        except sqlite3.OperationalError:
            pass

def _linhas_de_book(n: int = 4):
    ts = datetime(2026, 11, 18, 10, 0, 0)
    return [(ts, "WINZ26", lado, nivel, 172_300 + nivel, 10, "abc123",
             0, 0, 0, 0)
            for nivel in range(n // 2) for lado in (2, 1)]

def _entrada(ts=1_759_999_000.0):
    return {"evento": "entrada", "ts": ts, "direcao": 1, "entrada": 172_300.0,
            "alvo": 100.0, "stop": 70.0, "modo": "paper"}

def _saida(ts=1_760_000_000.0):
    return {"evento": "saida", "ts": ts, "direcao": None, "entrada": None,
            "saida": 172_305.0, "bruto": 5.0, "pnl": -2.5, "motivo": "alvo",
            "modo": "paper", "dur": 12.0}

def _falha_no_insert(gravador, tabela="trade", quando="armado"):
    g, conn = gravador
    conn._conn.execute(
        f"CREATE TRIGGER falha_{tabela} BEFORE INSERT ON {tabela} "
        f"WHEN (SELECT count(*) FROM sqlite_master WHERE name='{quando}') = 1 "
        f"BEGIN SELECT RAISE(ABORT, 'coluna inexistente'); END")
    conn.desarmar = lambda: conn._conn.execute(f"DROP TABLE IF EXISTS {quando}")
    conn.armar = lambda: conn._conn.execute(
        f"CREATE TABLE IF NOT EXISTS {quando}(x int)")
    conn.armar()
    return g, conn

def _saida_malformada(ts=1_760_000_000.0):
    return {**_saida(), "ts": ts}

def test_decisao_malformada_nao_derruba_as_linhas_de_book(gravador):
    g, conn = _falha_no_insert(gravador, tabela="book", quando="armado_book")
    antes = len(conn.linhas("book"))
    g._grava(_linhas_de_book(), [_saida_malformada()])
    assert len(conn.linhas("book")) - antes == 0, (
        "o gatilho deveria ter barrado o book; teste mal armado")

def test_book_sobrevive_a_decisao_que_o_banco_recusa(gravador):
    g, conn = _falha_no_insert(gravador, tabela="trade", quando="armado_trade")
    antes = len(conn.linhas("book"))
    g._grava(_linhas_de_book(), [_entrada(), _saida()])
    depois = len(conn.linhas("book"))
    assert depois - antes == 4, (
        f"book perdido: {antes} -> {depois} linhas; a decisão recusada "
        "derrubou o lote inteiro")

def test_decisao_malformada_nao_derruba_as_linhas_de_tick(gravador):
    g, conn = _falha_no_insert(gravador, tabela="trade", quando="armado_tick")
    ts = datetime(2026, 11, 18, 10, 0, 0)
    ticks = [(ts, "WINZ26", 1_760_000_000_123, 172_300.0, 172_305.0,
              172_305.0, 2.0, 1, "abc123", 0, 0, 0, 0, 0)]
    g._grava(ticks, [_entrada(), _saida()])
    assert len(conn.linhas("tick")) == 1

def test_decisao_malformada_nao_impede_a_bem_formada_do_mesmo_lote(gravador):
    g, conn = _falha_no_insert(gravador)
    g._grava([], [_entrada(), _saida_malformada()])
    conn.desarmar()
    g._grava([], [_saida()])
    assert len(conn.linhas("trade")) == 1

def test_decisao_boa_grava_o_round_trip(gravador):
    g, conn = gravador
    g._grava([], [_entrada(), _saida()])
    linhas = conn.linhas("trade")
    assert len(linhas) == 1, f"esperava 1 round trip, veio {len(linhas)}"
    assert g._aberto is None, "abertura devia ter sido consumida pela saída"

def test_falha_na_saida_mantem_a_abertura_pendente(gravador):
    g, conn = _falha_no_insert(gravador)
    g._grava([], [_entrada()])
    assert g._aberto is not None
    g._grava([], [_saida_malformada()])
    assert g._aberto is not None, "a abertura pendente foi perdida com a falha"
    conn.desarmar()
    g._grava([], [_saida()])
    assert len(conn.linhas("trade")) == 1
    assert g._aberto is None

def test_insert_de_trade_casa_com_a_ddl_do_banco(gravador):
    g, conn = gravador
    g._grava([], [_entrada(), _saida()])
    colunas = set(conn.colunas("trade"))
    assert {"aberto_em", "fechado_em", "alvo", "liq", "duracao_s"} <= colunas
    assert not {"ts", "evento", "borda_integer"} & colunas, "DDL antiga de volta"

def test_ddl_de_trade_casa_com_o_schema_canonico():
    import re
    ddl_banco = next(c for c in banco.DDL_COMANDOS
                     if "CREATE TABLE IF NOT EXISTS trade" in c)
    conn = _ConnSqlite()
    conn._conn.execute(_para_sqlite(ddl_banco))
    colunas_banco = conn.colunas("trade")

    sql_path = os.path.join(AQUI, "..", "sql", "01-schema.sql")
    canonico = open(sql_path, encoding="utf-8").read()
    bloco = re.search(r"CREATE TABLE IF NOT EXISTS trade \((.*?)\);",
                      canonico, re.S).group(1)
    colunas_canon = re.findall(r"^\s*(\w+)\s+\w", bloco.lstrip(), re.M)

    assert set(colunas_banco) == set(colunas_canon), (
        "trade divergiu entre banco.py e 01-schema.sql:\n"
        f"  só no banco.py: {sorted(set(colunas_banco) - set(colunas_canon))}\n"
        f"  só no schema:   {sorted(set(colunas_canon) - set(colunas_banco))}")
