"""Integridade entre SCHEMA (INSERT), tuplas do gravador e schema do banco.

POR QUE ESTE ARQUIVO EXISTE
    O bug do `t_recv_ns` (100% nulo por meses) nasceu de uma divergencia muda:
    o INSERT listava 9 colunas, a tupla tinha 9 valores, e o campo que existia
    no dominio e no adapter simplesmente nao estava em nenhum dos dois. Nada
    falhou — o dado so nao chegava.

    Estes testes tornam essa divergencia impossivel de passar:
      1. numero de colunas do INSERT == largura da tupla produzida
      2. toda coluna do INSERT existe de fato na tabela
      3. o que esta no dominio esta no adapter, e o que esta no adapter esta
         no INSERT (cadeia completa, ponta a ponta)
      4. a triagem por largura em `_grava` cobre exatamente as larguras reais

    Nao dependem de Postgres: simulam a tabela a partir do proprio INSERT.
"""
from __future__ import annotations

import re

import pytest

from winbookcore.banco import SCHEMA
from winbookcore.dominio.mercado import Snapshot, Tick


# ─────────────────────────────────────────────── helpers

def _colunas_insert(sql: str) -> list[str]:
    """Extrai a lista de colunas de `INSERT INTO tabela (a,b,c) VALUES %s`."""
    m = re.search(r"INSERT\s+INTO\s+\w+\s*\(([^)]*)\)", sql, re.IGNORECASE | re.DOTALL)
    assert m, f"nao achei lista de colunas em: {sql!r}"
    return [c.strip() for c in m.group(1).split(",") if c.strip()]


def _tick_exemplo(**kw) -> Tick:
    base = dict(
        ts=__import__("datetime").datetime(2026, 11, 20, 12, 0, 0),
        symbol="WINZ26", time_msc=1234567890123, bid=171000.0, ask=171005.0,
        last=171005.0, volume=3.0, lado=1, t_recv_ns=111, t_ponte_ns=222,
        t_commit_ns=333, rtt_ponte_ns=444, flags_tick=6,
    )
    base.update(kw)
    return Tick(**base)


def _snapshot_exemplo(**kw) -> Snapshot:
    base = dict(
        ts=__import__("datetime").datetime(2026, 11, 20, 12, 0, 0),
        t_recv_ns=111, bid=171000.0, ask=171005.0,
        ladder=((( 2, 171000, 10), (1, 171005, 12))), t_ponte_ns=222,
        t_commit_ns=333, rtt_ponte_ns=444,
    )
    base.update(kw)
    return Snapshot(**base)


class _GravadorEspiao:
    """Captura as tuplas que `empurra_tick`/`empurra_book` produzem, sem banco."""

    def __init__(self):
        from winbookcore.banco import Gravador
        self.capturado = {"tick": [], "book": []}
        # instancia sem conexao: so os metodos produtores, que nao tocam rede
        self.g = Gravador.__new__(Gravador)
        self.g.simbolo = "WINZ26"
        self.g.versao = "teste"
        self.g.arquivo = __import__("collections").deque()
        self.g.lock = __import__("threading").Lock()
        self.g.decisao = []
        self.g.teto = 200_000
        self.g.lote_max = 500
        self.g.gravados = {"book": 0, "tick": 0, "agregado": 0, "decisao": 0}
        self.g.descartados = {"book": 0, "tick": 0, "agregado": 0}

    def tick(self, tk):
        from winbookcore.adaptadores.postgres import _tick_como_gravador
        self.g.empurra_tick(_tick_como_gravador(tk))
        self.capturado["tick"].extend(list(self.g.arquivo))
        self.g.arquivo.clear()
        return self.capturado["tick"][-1]

    def snap(self, snap):
        self.g.empurra_book(snap)
        self.capturado["book"].extend(list(self.g.arquivo))
        self.g.arquivo.clear()
        return self.capturado["book"]


# ─────────────────────────────────────────────── 1. schema x tupla

def test_insert_tick_bate_com_largura_da_tupla():
    """O INSERT de tick lista tantas colunas quantos valores a tupla tem."""
    cols = _colunas_insert(SCHEMA["tick"])
    espiao = _GravadorEspiao()
    tupla = espiao.tick(_tick_exemplo())
    assert len(tupla) == len(cols), (
        f"tupla tem {len(tupla)} valores, INSERT tem {len(cols)} colunas: "
        f"{cols}"
    )


def test_insert_book_bate_com_largura_da_tupla():
    cols = _colunas_insert(SCHEMA["book"])
    espiao = _GravadorEspiao()
    linhas = espiao.snap(_snapshot_exemplo())
    assert linhas, "empurra_book nao gerou linha"
    assert len(linhas[0]) == len(cols), (
        f"tupla de book tem {len(linhas[0])} valores, INSERT tem {len(cols)}: {cols}"
    )


def test_book_gera_uma_linha_por_nivel():
    espiao = _GravadorEspiao()
    linhas = espiao.snap(_snapshot_exemplo())
    assert len(linhas) == 2, "2 niveis no ladder -> 2 linhas"


# ─────────────────────────────────────────────── 2. a coluna pedida existe

@pytest.mark.parametrize("tabela,coluna", [
    ("tick", "t_recv_ns"), ("tick", "t_ponte_ns"), ("tick", "t_commit_ns"),
    ("tick", "rtt_ponte_ns"), ("tick", "flags_tick"),
    ("tick", "time_msc"), ("tick", "versao"), ("tick", "lado_inferido"),
    ("book", "t_recv_ns"), ("book", "t_ponte_ns"), ("book", "t_commit_ns"),
    ("book", "rtt_ponte_ns"), ("book", "versao"),
])
def test_coluna_presente_no_insert(tabela, coluna):
    """Toda coluna de instrumentacao e dado de mercado pedida esta no INSERT."""
    assert coluna in _colunas_insert(SCHEMA[tabela]), (
        f"{tabela}.{coluna} nao esta no INSERT — o valor existe no dominio e "
        f"some na gravacao (foi o bug do t_recv_ns)"
    )


def test_nenhuma_coluna_duplicada_no_insert():
    for t in ("tick", "book"):
        cols = _colunas_insert(SCHEMA[t])
        assert len(cols) == len(set(cols)), f"{t} tem coluna repetida no INSERT: {cols}"


def test_sem_coluna_vazia_no_insert():
    for t in ("tick", "book"):
        cols = _colunas_insert(SCHEMA[t])
        assert all(cols), f"{t} tem coluna vazia por virgula sobrando: {cols}"


# ─────────────────────────────────────────────── 3. cadeia dominio -> adapter -> INSERT

def test_cadeia_completa_tick():
    """Todo campo de instrumentacao percorre dominio -> adapter -> INSERT.

    `lado` (dominio) -> `lado_inferido` (coluna): o nome muda de proposito,
    entao a checagem usa o mapa explicito em vez de supor nome identico.
    """
    # campo do dominio -> (campo no adapter, coluna no banco)
    # `symbol`->`sym` e `lado`->`lado_inferido`: o nome muda de proposito
    # (o adapter existe justamente para traduzir, ver postgres.py:90-95).
    mapa = {
        "t_recv_ns": ("t_recv_ns", "t_recv_ns"),
        "t_ponte_ns": ("t_ponte_ns", "t_ponte_ns"),
        "t_commit_ns": ("t_commit_ns", "t_commit_ns"),
        "rtt_ponte_ns": ("rtt_ponte_ns", "rtt_ponte_ns"),
        "flags_tick": ("flags_tick", "flags_tick"),
        "time_msc": ("time_msc", "time_msc"),
        "volume": ("volume", "volume"),
        "lado": ("lado", "lado_inferido"),
        "symbol": ("sym", "symbol"),
    }
    tk = _tick_exemplo()
    # 1. dominio tem o campo
    for c in mapa:
        assert hasattr(tk, c), f"Tick nao tem {c}"

    # 2. adapter transporta (com o nome dele)
    from winbookcore.adaptadores.postgres import _tick_como_gravador
    g = _tick_como_gravador(tk)
    for campo, (campo_adapter, _) in mapa.items():
        assert hasattr(g, campo_adapter), f"adapter nao transporta {campo}"
        assert getattr(g, campo_adapter) == getattr(tk, campo), (
            f"adapter perdeu o valor de {campo}")

    # 3. INSERT grava (com o nome da coluna)
    cols = _colunas_insert(SCHEMA["tick"])
    for campo, (_, coluna) in mapa.items():
        assert coluna in cols, f"INSERT nao grava {campo} (coluna {coluna})"


def test_cadeia_completa_book():
    campos = ["t_recv_ns", "t_ponte_ns", "t_commit_ns", "rtt_ponte_ns"]
    snap = _snapshot_exemplo()
    for c in campos:
        assert hasattr(snap, c), f"Snapshot nao tem {c}"
    cols = _colunas_insert(SCHEMA["book"])
    for c in campos:
        assert c in cols, f"INSERT de book nao grava {c}"


def test_valores_chegam_na_tupla():
    """Nao basta a coluna existir: o VALOR tem que chegar na tupla."""
    cols = _colunas_insert(SCHEMA["tick"])
    espiao = _GravadorEspiao()
    tupla = espiao.tick(_tick_exemplo(
        t_recv_ns=1111, t_ponte_ns=2222, t_commit_ns=3333,
        rtt_ponte_ns=4444, flags_tick=6))
    d = dict(zip(cols, tupla))
    assert d["t_recv_ns"] == 1111
    assert d["t_ponte_ns"] == 2222
    assert d["t_commit_ns"] == 3333
    assert d["rtt_ponte_ns"] == 4444
    assert d["flags_tick"] == 6


def test_valores_chegam_na_tupla_de_book():
    cols = _colunas_insert(SCHEMA["book"])
    espiao = _GravadorEspiao()
    linhas = espiao.snap(_snapshot_exemplo(
        t_recv_ns=1111, t_ponte_ns=2222, t_commit_ns=3333, rtt_ponte_ns=4444))
    d = dict(zip(cols, linhas[0]))
    assert d["t_recv_ns"] == 1111
    assert d["t_ponte_ns"] == 2222
    assert d["t_commit_ns"] == 3333
    assert d["rtt_ponte_ns"] == 4444


# ─────────────────────────────────────────────── 4. defaults = "nao medido"

def test_dominio_default_e_zero():
    """Coletor antigo (sem os campos) grava 0 = nao medido, nunca inventa."""
    tk = Tick(ts=__import__("datetime").datetime(2026, 11, 20),
              symbol="WINZ26", time_msc=1, bid=1.0, ask=2.0, last=1.0,
              volume=1.0, lado=0)
    assert tk.t_recv_ns == 0
    assert tk.t_ponte_ns == 0
    assert tk.t_commit_ns == 0
    assert tk.rtt_ponte_ns == 0
    assert tk.flags_tick == 0


def test_snapshot_default_e_zero():
    s = Snapshot(ts=__import__("datetime").datetime(2026, 11, 20), t_recv_ns=0,
                 bid=1.0, ask=2.0)
    assert s.t_ponte_ns == 0
    assert s.t_commit_ns == 0
    assert s.rtt_ponte_ns == 0


# ─────────────────────────────────────────────── 5. triagem por largura

def test_triagem_cobre_as_larguras_reais():
    """`_grava` separa por len(tupla). Se a largura mudar sem isso mudar,
    a linha nao entra em nenhum grupo e SOME SEM ERRO."""
    import inspect
    from winbookcore import banco
    src = inspect.getsource(banco.Gravador._grava)
    espiao = _GravadorEspiao()

    larg_tick = len(espiao.tick(_tick_exemplo()))
    larg_book = len(espiao.snap(_snapshot_exemplo())[0])

    assert f"len(r) == {larg_tick}" in src, (
        f"triagem de _grava nao conhece tick de largura {larg_tick} — a linha "
        f"vai sumir silenciosamente"
    )
    assert f"len(r) == {larg_book}" in src, (
        f"triagem de _grava nao conhece book de largura {larg_book}"
    )


def test_larguras_sao_distintas():
    """Se tick e book tiverem a mesma largura, a triagem os confunde."""
    espiao = _GravadorEspiao()
    larg_tick = len(espiao.tick(_tick_exemplo()))
    larg_book = len(espiao.snap(_snapshot_exemplo())[0])
    assert larg_tick != larg_book, (
        f"tick e book tem a mesma largura ({larg_tick}) — _grava nao consegue "
        f"separar"
    )
