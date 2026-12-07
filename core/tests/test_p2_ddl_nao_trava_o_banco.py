"""DDL de boot não pode pedir lock exclusivo à toa (07/12/2026 — achado P2).

O DEFEITO, MEDIDO
    Ao religar o core no pregão de 07/12, ele rodou `_garante_schema` e o banco
    inteiro travou por 6 minutos. `pg_stat_activity` mostrou a cascata:

        pid 5826  ALTER TABLE tick ADD COLUMN IF NOT EXISTS versao text
                  -> 5min24 em wait_event='relation'  (ACCESS EXCLUSIVE)
        pid 5925  SELECT count(*) FROM tick   -> Lock
        pid 5989  SELECT ... FROM book_seg    -> Lock
        pid 6205  SELECT ... FROM book_seg    -> Lock

    O core não gravou UM tick nesse período e o `psql` travava junto. Foi
    preciso `pg_terminate_backend` em todos.

A CAUSA
    `ADD COLUMN IF NOT EXISTS` NÃO é barato. O Postgres pede
    `ACCESS EXCLUSIVE` na tabela e só DEPOIS resolve o `IF NOT EXISTS`. Com
    `tick` em hypertable comprimida (228 mil linhas, 4 chunks), o lock entra
    na fila atrás de leitores e bloqueia tudo que vem depois.

    E o custo é pago para não mudar NADA: as 16 colunas já existem desde 05/12.
    São 16 locks exclusivos por boot por zero trabalho útil.

A CORREÇÃO
    Consultar `information_schema.columns` ANTES (só metadado, sem lock de
    tabela). Se a coluna já existe, o comando não é enviado.

O QUE ESTE TESTE PROVA
    1. Comando cuja coluna já existe NÃO é enviado.
    2. Comando cuja coluna falta É enviado (contraprova — sem isto a correção
       poderia pular tudo e o schema nunca evoluiria).
    3. Comando que não é `ADD COLUMN` nunca é pulado (conservador).
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.banco import _ja_aplicado  # noqa: E402


class _CursorFalso:
    """Cursor que responde ao SELECT de metadado como o catálogo real."""

    def __init__(self, existentes: set[tuple[str, str]]):
        self.existentes = existentes
        self.consultado: list[tuple] = []
        self._resultado = None

    def execute(self, sql, params=None):
        self.consultado.append((sql, params))
        if "information_schema.columns" in sql:
            self._resultado = (1,) if params in self.existentes else None
        else:
            self._resultado = None

    def fetchone(self):
        return self._resultado


def test_coluna_existente_nao_reenvia_o_alter():
    """O caso do defeito: `tick.versao` já existe — não pode pegar o lock."""
    cur = _CursorFalso({("tick", "versao")})

    pulou = _ja_aplicado(
        cur, "ALTER TABLE tick ADD COLUMN IF NOT EXISTS versao text")

    assert pulou is True, (
        "o DDL foi reenviado para uma coluna que já existe — é o lock "
        "ACCESS EXCLUSIVE que travou o banco por 6 min em 07/12")


def test_coluna_faltando_roda_o_alter():
    """Contraprova: schema novo PRECISA ser aplicado."""
    cur = _CursorFalso(set())     # catálogo vazio: nada existe

    pulou = _ja_aplicado(
        cur, "ALTER TABLE tick ADD COLUMN IF NOT EXISTS versao text")

    assert pulou is False, (
        "coluna faltando foi pulada — o schema nunca evoluiria")


def test_comando_que_nao_e_add_column_nunca_e_pulado():
    """Conservador: CREATE TABLE / CREATE INDEX / hypertable sempre rodam."""
    cur = _CursorFalso({("tick", "versao"), ("book", "ts")})

    for cmd in [
        "CREATE TABLE IF NOT EXISTS book (ts timestamptz NOT NULL)",
        "CREATE INDEX IF NOT EXISTS ix_tick_ts ON tick (ts)",
        "SELECT create_hypertable('tick', 'ts', if_not_exists => TRUE)",
        "",
    ]:
        assert _ja_aplicado(cur, cmd) is False, f"pulou comando que deve rodar: {cmd!r}"


def test_metadado_com_erro_faz_rodar_o_ddl():
    """Se a consulta ao catálogo falhar, RODA. Pular por engano corromperia o
    schema; rodar um lock a mais é menos ruim."""

    class _CursorQuebrado:
        def execute(self, *a, **kw):
            raise RuntimeError("catálogo indisponível")

        def fetchone(self):
            return None

    pulou = _ja_aplicado(
        _CursorQuebrado(),
        "ALTER TABLE tick ADD COLUMN IF NOT EXISTS versao text")

    assert pulou is False, (
        "catálogo falhou e o DDL foi pulado — na dúvida tem que RODAR")


def test_aceita_nome_de_tabela_qualificado_e_aspas():
    cur = _CursorFalso({("tick", "versao")})

    assert _ja_aplicado(
        cur, 'ALTER TABLE public."tick" ADD COLUMN IF NOT EXISTS "versao" text'
    ) is True, "não reconheceu tabela/coluna com schema e aspas"
