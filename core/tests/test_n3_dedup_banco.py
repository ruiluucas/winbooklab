from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
SCHEMA = CORE / "sql/01-schema.sql"
BANCO = CORE / "python/winbookcore/banco.py"

def _ddl() -> str:
    return SCHEMA.read_text()

def _colunas_do_unico(tabela: str) -> list[str] | None:
    ddl = _ddl()

    m = re.search(
        rf"CREATE\s+UNIQUE\s+INDEX[^;]*?ON\s+{tabela}\s*\(([^)]+)\)",
        ddl, re.I | re.S)
    if m:
        return [c.strip().split()[0].lower() for c in m.group(1).split(",")]

    m = re.search(rf"CREATE TABLE IF NOT EXISTS {tabela} \((.*?)\n\);",
                  ddl, re.S | re.I)
    if m:
        u = re.search(r"UNIQUE\s*\(([^)]+)\)", m.group(1), re.I)
        if u:
            return [c.strip().split()[0].lower()
                    for c in u.group(1).split(",")]
    return None

def test_n3_tick_tem_chave_natural_unica():
    cols = _colunas_do_unico("tick")
    assert cols is not None, (
        "`tick` não tem índice UNIQUE: re-poll após reconexão grava a mesma "
        "linha de novo. Achado N3.")
    assert set(cols) == {"symbol", "time_msc", "t_recv_ns"}, (
        f"a chave única de `tick` é {cols}, esperada "
        "(symbol, time_msc, t_recv_ns) — `t_recv_ns` é o que distingue dois "
        "negócios no mesmo milissegundo")

def test_n3_book_tem_chave_natural_unica():
    cols = _colunas_do_unico("book")
    assert cols is not None, (
        "`book` não tem índice UNIQUE: medido 27.752 grupos duplicados por "
        "(symbol, ts) no banco real. Achado N3.")
    assert set(cols) == {"symbol", "ts", "lado", "nivel", "preco"}, (
        f"a chave única de `book` é {cols}, esperada (symbol, ts, lado, "
        "nivel, preco).\n"
        "  * `ts` sozinho se repete nas 10 linhas do snapshot;\n"
        "  * `preco` é obrigatório: sem ele, um segundo snapshot no mesmo\n"
        "    microssegundo com preço diferente é rejeitado como duplicata\n"
        "    e o dado LEGÍTIMO se perde (medido: 100.0 x 100.9 colidiam);\n"
        "  * `t_recv_ns` não serve: é o MESMO nas 10 linhas do snapshot e\n"
        "    muda a cada re-poll — nunca colidiria, logo nunca deduplicaria")

def test_n3_dedup_remove_duplicata_preservando_ordem():
    from winbookcore.banco import _sem_repetidos

    linhas = [
        ("t1", "WINZ26", 0, 0, 100.0),
        ("t1", "WINZ26", 0, 1, 100.5),
        ("t1", "WINZ26", 0, 0, 100.0),
        ("t1", "WINZ26", 1, 0, 99.5),
        ("t1", "WINZ26", 0, 0, 100.9),
    ]
    saida = _sem_repetidos(linhas, (1, 0, 2, 3, 4))

    assert len(saida) == 4, (
        f"esperava 4 linhas, veio {len(saida)}. A linha de preço diferente "
        f"(100.9) no mesmo nível é dado LEGÍTIMO e não pode sumir: {saida}")
    assert saida[0] is linhas[0], "a PRIMEIRA ocorrência deve sobreviver"
    assert linhas[3] in saida, "lado diferente foi descartado — perdeu dado"
    assert linhas[4] in saida, (
        "preço diferente no mesmo (ts, lado, nivel) foi descartado: é o bug "
        "que a chave sem `preco` causaria")

def test_n3_dedup_no_tick_usa_time_msc_e_recv():
    from winbookcore.adaptadores.postgres import _tick_como_gravador
    from winbookcore.banco import Gravador
    from winbookcore.dominio.mercado import Tick

    def tick(t_recv, last=102.0):
        return _tick_como_gravador(Tick(
            ts=datetime(2026, 12, 4, 9, 30), symbol="WINZ26",
            time_msc=1000, bid=100.0, ask=105.0, last=last,
            volume=1.0, lado=1, t_recv_ns=t_recv))

    g = Gravador("WINZ26", dsn_url="postgresql://x/x")

    class _CursorFalso:
        def close(self): pass
        def execute(self, *a, **k): pass

    class _ConnFalsa:
        def cursor(self): return _CursorFalso()
        def commit(self): pass
        def rollback(self): pass

    g.conn = _ConnFalsa()

    capturado: dict[str, list] = {}

    def _copia_falsa(cur, tabela, linhas):
        capturado.setdefault(tabela, []).extend(linhas)

    g._copia = _copia_falsa  # type: ignore[method-assign]

    g.empurra_tick(tick(111))
    g.empurra_tick(tick(222))
    g.empurra_tick(tick(999, last=103.0))

    arq = list(g.arquivo)
    g.arquivo.clear()

    g._grava(arq, [])

    ticks_copiados = capturado.get("tick", [])
    assert len(ticks_copiados) == 3, (
        f"chegaram {len(ticks_copiados)} ticks ao COPY, esperados 3. "
        f"Tres negocios distintos no mesmo time_msc (t_recv_ns 111, 222, 999) "
        f"foram colapsados — e a chave que fazia isso usava `versao` "
        f"(identica em todas as linhas) no lugar de `t_recv_ns`. "
        f"copiado={[(r[2], r[9]) for r in ticks_copiados]}")

    recebidos = sorted(r[9] for r in ticks_copiados)
    assert recebidos == [111, 222, 999], (
        f"t_recv_ns que chegaram: {recebidos}, esperados [111, 222, 999]")

    g2 = Gravador("WINZ26", dsn_url="postgresql://x/x")
    g2.conn = _ConnFalsa()
    cap2: dict[str, list] = {}
    g2._copia = lambda cur, tab, linhas: cap2.setdefault(tab, []).extend(linhas)  # type: ignore[method-assign]
    g2.empurra_tick(tick(111))
    g2.empurra_tick(tick(111))
    arq2 = list(g2.arquivo)
    g2.arquivo.clear()
    g2._grava(arq2, [])
    assert len(cap2.get("tick", [])) == 1, (
        f"a duplicata exata nao foi removida: {len(cap2.get('tick', []))} "
        f"linhas chegaram ao COPY. Sem isso o UNIQUE do banco derruba o COPY "
        f"inteiro e perde o lote.")

def test_n3_a_gravacao_usa_a_dedup():
    fonte = BANCO.read_text()
    assert "_sem_repetidos(" in fonte.split("def _sem_repetidos")[1], (
        "`_sem_repetidos` não é chamada no `_grava`: com UNIQUE no banco, "
        "uma duplicata no lote derruba o COPY inteiro")

def test_n3_copydata_ainda_e_usado():
    assert "copy" in BANCO.read_text().lower(), (
        "o caminho de COPY sumiu — a gravação degradou para INSERT")
