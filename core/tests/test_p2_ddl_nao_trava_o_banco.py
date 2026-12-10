from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.banco import _ja_aplicado  # noqa: E402

class _CursorFalso:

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
    cur = _CursorFalso({("tick", "versao")})

    pulou = _ja_aplicado(
        cur, "ALTER TABLE tick ADD COLUMN IF NOT EXISTS versao text")

    assert pulou is True, (
        "o DDL foi reenviado para uma coluna que já existe — é o lock "
        "ACCESS EXCLUSIVE que travou o banco por 6 min em 07/12")

def test_coluna_faltando_roda_o_alter():
    cur = _CursorFalso(set())

    pulou = _ja_aplicado(
        cur, "ALTER TABLE tick ADD COLUMN IF NOT EXISTS versao text")

    assert pulou is False, (
        "coluna faltando foi pulada — o schema nunca evoluiria")

def test_comando_que_nao_e_add_column_nunca_e_pulado():
    cur = _CursorFalso({("tick", "versao"), ("book", "ts")})

    for cmd in [
        "CREATE TABLE IF NOT EXISTS book (ts timestamptz NOT NULL)",
        "CREATE INDEX IF NOT EXISTS ix_tick_ts ON tick (ts)",
        "SELECT create_hypertable('tick', 'ts', if_not_exists => TRUE)",
        "",
    ]:
        assert _ja_aplicado(cur, cmd) is False, f"pulou comando que deve rodar: {cmd!r}"

def test_metadado_com_erro_faz_rodar_o_ddl():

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
