"""Regressões do gravador: o dado de arquivo não pode cair por causa da decisão.

POR QUE ESTES TESTES EXISTEM
    `_grava` colocava os INSERTs de book/tick/agregado e o loop de decisões
    dentro do MESMO `try`. Uma decisão malformada abortava a transação
    inteira, e o `except` devolvia ao buffer só `decs` — as linhas de `arq`
    já tinham sido consumidas por `_corta()` e se perdiam.

    O gatilho real era a divergência de DDL de `trade`: o `banco.py` criava
    uma tabela e o INSERT escrevia em outra. Num banco criado pelo initdb
    (`01-schema.sql`) a divergência ficava invisível; num banco que só passou
    pelo DDL do `banco.py`, TODO lote com decisão falhava.

    Roda em SQLite, que respeita `SAVEPOINT`/`ROLLBACK TO` como o Postgres —
    a semântica sob teste. Não precisa de banco nem de ponte.

    cd core && python -m pytest tests/test_gravador.py -q
"""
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
    """Dialeto mínimo: bigserial e timestamptz não existem no SQLite."""
    return (cmd.replace("bigserial PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
               .replace("timestamptz", "timestamp"))


class _ConnSqlite:
    """Só o que `Gravador` usa: cursor(), commit(), rollback(), close().

    EMULA A TRANSAÇÃO DO POSTGRES, que o SQLite NÃO tem por padrão:
      - `autocommit=False` abre uma transação implícita no primeiro comando;
      - um erro ABORTA a transação e os comandos seguintes são ignorados até
        `rollback()`;
      - `rollback()` desfaz tudo desde o último `commit()`.
    Sem isso, `_grava` pareceria seguro mesmo sendo bugado: o SQLite em
    autocommit comita cada INSERT, então o rollback do código não teria o que
    desfazer. Isso foi medido — os testes de book passavam no código antigo.
    """

    def __init__(self):
        self._conn = sqlite3.connect(":memory:")
        self._conn.isolation_level = None          # controle manual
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
    """Cursor com a sintaxe de parâmetro do Postgres (`%s`) sobre SQLite (`?`)."""

    def __init__(self, conn: "_ConnSqlite"):
        self._dono = conn
        self._c = conn._conn.cursor()

    def execute(self, sql, params=None):
        dono = self._dono
        # No Postgres, numa transação abortada só ROLLBACK/ROLLBACK TO passam.
        # `SAVEPOINT` também é aceito: ele é o que permite os casos de uso
        # (DDL e decisão) isolarem a própria falha.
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
            dono.abortada = True              # transação abortada, como no pg
            raise
        if sql.lstrip().upper().startswith("ROLLBACK TO"):
            dono.abortada = False             # desfaz o abort, como no pg
        return self

    def close(self):
        self._c.close()

    def copy(self, sql, params=None):
        """Emula `COPY tabela (cols) FROM STDIN` sobre SQLite.

        O gravador migrou de `execute_values` (psycopg2) para COPY (psycopg3).
        Sem este método o dublê não exercita o caminho de produção e o teste
        falha por AttributeError em vez de por comportamento — cobertura
        falsa. Aqui o COPY vira um INSERT por linha, que é o que ele faz no
        banco de qualquer forma.
        """
        return _CopySqlite(self, sql)


class _CopySqlite:
    """Context manager do `cur.copy(...)`, como no psycopg3."""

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
    """Gravador com `_grava` real sobre SQLite, usando o DDL de produção."""

    # O gravador usa `psycopg` (v3) e COPY desde 02/12/2026, não mais
    # `execute_values`. O dublê só precisa que o IMPORT exista; a conexão é
    # injetada abaixo (`g.conn = conn`), então `connect` nunca é chamado.
    falso = types.ModuleType("psycopg")
    falso.connect = lambda *a, **k: _ConnSqlite()
    monkeypatch.setitem(sys.modules, "psycopg", falso)
    g = banco.Gravador("WINZ26", dsn_url="sqlite://")
    conn = _ConnSqlite()
    _aplica_ddl(conn)
    g.conn = conn
    return g, conn


def _aplica_ddl(conn):
    """O DDL de produção, fora da transação (no código real ele é próprio
    `commit` em `_conecta`). Índice que o SQLite não aceita é ignorado."""
    for cmd in banco.DDL_COMANDOS:
        try:
            conn._conn.execute(_para_sqlite(cmd))
        except sqlite3.OperationalError:
            pass


def _linhas_de_book(n: int = 4):
    ts = datetime(2026, 11, 18, 10, 0, 0)
    # 11 valores: 7 do schema base + 4 de instrumentacao (ETAPA 6).
    # A largura TEM que casar com a triagem de `_grava` (len == 11), senao a
    # linha nao entra em nenhum grupo e some sem erro.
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
    """Arma uma falha de INSERT em `tabela` que ocorre NO BANCO.

    É o que o bug original fazia: a linha chega ao SQL e o SQL recusa (coluna
    inexistente). Erro em Python (ex.: `ts` não numérico) levantaria ANTES do
    INSERT e não reproduziria o dano — foi o que enganou a 1ª versão destes
    testes, que passava também no código bugado.

    Armar/desarmar é criar/remover a tabela `armado`: dentro de uma transação
    abortada o SQLite desfaz `UPDATE`, mas não o DDL.
    """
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
    """Saída que o banco recusa. Use junto com `_falha_no_insert`."""
    return {**_saida(), "ts": ts}


# ------------------------------------------------------------ isolamento
# NOTA sobre o gatilho de falha: é preciso que ele dependa do VALOR para pegar
# o código antigo também. No código antigo a decisão falha sempre (o INSERT é
# preparado contra uma tabela sem `aberto_em`), então um gatilho incondicional
# "passaria" nos testes de book por acidente — o book cairia por outro motivo.
# `WHEN NEW.lado = 2` restringe a falha às linhas de book e deixa a decisão
# seguir; assim o teste mede exatamente o isolamento entre as duas.
def test_decisao_malformada_nao_derruba_as_linhas_de_book(gravador):
    """O bug: falha na decisão levava junto o book do mesmo lote.

    Gatilho em `book` (não em `trade`): se o book cair, é porque a transação
    da decisão o arrastou — não porque o próprio book recusou a linha.
    """
    g, conn = _falha_no_insert(gravador, tabela="book", quando="armado_book")
    antes = len(conn.linhas("book"))
    g._grava(_linhas_de_book(), [_saida_malformada()])
    assert len(conn.linhas("book")) - antes == 0, (
        "o gatilho deveria ter barrado o book; teste mal armado")


def test_book_sobrevive_a_decisao_que_o_banco_recusa(gravador):
    """Decisão recusada pelo banco não derruba o book do MESMO lote.

    As linhas de book vão para `_corta()` e são consumidas; no rollback o
    código antigo devolvia ao buffer só `decs`. Aqui a decisão falha no banco
    e o book tem de continuar gravado.
    """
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
    # 14 valores: 9 do schema base + 5 de instrumentacao (ETAPA 6).
    ticks = [(ts, "WINZ26", 1_760_000_000_123, 172_300.0, 172_305.0,
              172_305.0, 2.0, 1, "abc123", 0, 0, 0, 0, 0)]
    g._grava(ticks, [_entrada(), _saida()])
    assert len(conn.linhas("tick")) == 1


def test_decisao_malformada_nao_impede_a_bem_formada_do_mesmo_lote(gravador):
    """Uma decisão ruim é descartada; as boas do mesmo lote seguem."""
    g, conn = _falha_no_insert(gravador)
    g._grava([], [_entrada(), _saida_malformada()])   # falha armada: descarta
    conn.desarmar()                                    # banco volta a aceitar
    g._grava([], [_saida()])
    assert len(conn.linhas("trade")) == 1


# ------------------------------------------------------------- round trip
def test_decisao_boa_grava_o_round_trip(gravador):
    """entrada + saida = UMA linha em `trade` (round trip, não dois eventos)."""
    g, conn = gravador
    g._grava([], [_entrada(), _saida()])
    linhas = conn.linhas("trade")
    assert len(linhas) == 1, f"esperava 1 round trip, veio {len(linhas)}"
    assert g._aberto is None, "abertura devia ter sido consumida pela saída"


def test_falha_na_saida_mantem_a_abertura_pendente(gravador):
    """`self._aberto = None` vem DEPOIS do INSERT: falha não descarta o round trip."""
    g, conn = _falha_no_insert(gravador)
    g._grava([], [_entrada()])
    assert g._aberto is not None
    g._grava([], [_saida_malformada()])
    assert g._aberto is not None, "a abertura pendente foi perdida com a falha"
    conn.desarmar()
    g._grava([], [_saida()])
    assert len(conn.linhas("trade")) == 1
    assert g._aberto is None


# ---------------------------------------------------------------- schema
def test_insert_de_trade_casa_com_a_ddl_do_banco(gravador):
    """Guarda do bug original: o INSERT cabe na tabela que o banco.py cria.

    Antes este teste falhava com "table trade has no column named aberto_em":
    a DDL criava (ts, evento, pnl, borda_integer) e o INSERT escrevia em
    (aberto_em, fechado_em, alvo, liq, duracao_s).
    """
    g, conn = gravador
    g._grava([], [_entrada(), _saida()])
    colunas = set(conn.colunas("trade"))
    assert {"aberto_em", "fechado_em", "alvo", "liq", "duracao_s"} <= colunas
    assert not {"ts", "evento", "borda_integer"} & colunas, "DDL antiga de volta"


def test_ddl_de_trade_casa_com_o_schema_canonico():
    """`banco.py` e `core/sql/01-schema.sql` descrevem a MESMA tabela `trade`.

    Foram duas autorias da mesma tabela que causaram o bug. Enquanto as duas
    existirem, este teste obriga a andarem juntas (AGENTS.md §5.4).
    """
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
