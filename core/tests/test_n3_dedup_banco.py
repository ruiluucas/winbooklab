"""N3 — re-poll após reconexão DUPLICA linhas no banco.

O DEFEITO (auditoria 03/12/2026, achado N3)
    `tick` e `book` não tinham PK nem UNIQUE. A gravação é COPY (não INSERT),
    então `ON CONFLICT` não existe como recurso. Quando a ponte cai e volta,
    o coletor pede a janela de novo — e o que já estava gravado entra outra
    vez.

    MEDIDO NO BANCO REAL (04/12/2026, antes desta correção):
        tick : 430 752 linhas, 0 duplicatas por (symbol, time_msc, t_recv_ns)
        book : 27 752 grupos duplicados por (symbol, ts)

    O `book` é exatamente o snapshot de 10 níveis regravado na reconexão.

AS CHAVES NATURAIS
    tick : (symbol, time_msc, t_recv_ns)   -- negócio do MT5 + recepção local
    book : (symbol, ts, lado, nivel)       -- snapshot; `ts` se repete nas 10
                                              linhas, então precisa de
                                              lado+nivel para individualizar

DUAS PARTES, E AS DUAS IMPORTAM
    1. ÍNDICE ÚNICO no banco  -> a duplicata fica IMPOSSÍVEL de gravar.
    2. DEDUP na memória antes do COPY -> sem ela, uma duplicata no lote faz
       o COPY INTEIRO falhar e o lote se perde, que é PIOR que duplicar.

    Por isso a UNIQUE é `CREATE UNIQUE INDEX` e não constraint inline: assim
    vale para banco que já existia, e `IF NOT EXISTS` mantém idempotente.

ESTES TESTES MEDEM O EFEITO, NÃO A GRAFIA
    A primeira versão procurava a palavra `UNIQUE` DENTRO do bloco
    `CREATE TABLE` e reprovava o índice externo — que é equivalente e foi a
    escolha certa. Agora a AST mental é: "existe um índice único cujas
    colunas são exatamente a chave natural?".
"""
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
    """Colunas do índice/constraint UNIQUE da tabela, ou None.

    Aceita as duas formas: `CREATE UNIQUE INDEX ... ON t (cols)` e
    `UNIQUE (cols)` inline no CREATE TABLE.
    """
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
    """A função real: primeira ocorrência vence, ordem preservada."""
    from winbookcore.banco import _sem_repetidos

    # book: 0=ts 1=symbol 2=lado 3=nivel 4=preco
    linhas = [
        ("t1", "WINZ26", 0, 0, 100.0),
        ("t1", "WINZ26", 0, 1, 100.5),
        ("t1", "WINZ26", 0, 0, 100.0),     # duplicata exata
        ("t1", "WINZ26", 1, 0, 99.5),      # lado diferente: NÃO é duplicata
        ("t1", "WINZ26", 0, 0, 100.9),     # MESMO nível, preço diferente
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
    """Dois negócios no MESMO time_msc com t_recv_ns diferente SOBREVIVEM.

    COMO ESTE TESTE FURA (reescrito 05/12/2026)
        Antes ele montava a tupla à mão (`r[8] = t_recv`), presumindo a posição
        que o próprio defeito era. Depois virou regex no fonte — que também não
        é comportamento, só espelho do texto.

        Agora: `Gravador` REAL, `_copia` substituído para capturar o que
        chegaria ao COPY, e `_grava` de verdade fazendo a dedup. Não há
        posição digitada em lugar nenhum — as linhas nascem de
        `_tick_como_gravador` + `empurra_tick`, o caminho de produção.

    O QUE O DEFEITO CAUSAVA
        A chave era `(1, 2, 8)` e o índice 8 é `versao`, o hash do código do
        coletor — IGUAL em toda linha da mesma execução. Logo
        (symbol, time_msc, versao) colapsava todo negócio do mesmo
        milissegundo num só. Com 3 ticks empurrados, 1 chegava ao COPY.
    """
    from winbookcore.adaptadores.postgres import _tick_como_gravador
    from winbookcore.banco import Gravador
    from winbookcore.dominio.mercado import Tick

    def tick(t_recv, last=102.0):
        # `_tick_como_gravador` traduz `symbol` -> `sym`; é o adaptador de
        # produção, não um objeto falso.
        return _tick_como_gravador(Tick(
            ts=datetime(2026, 12, 4, 9, 30), symbol="WINZ26",
            time_msc=1000, bid=100.0, ask=105.0, last=last,
            volume=1.0, lado=1, t_recv_ns=t_recv))

    g = Gravador("WINZ26", dsn_url="postgresql://x/x")

    # Conexão falsa COMPLETA: `_grava` usa cursor(), commit(), rollback().
    # Um `object()` qualquer quebra no `conn.cursor()` antes de a dedup rodar.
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

    # Três negócios no MESMO milissegundo, t_recv_ns distintos.
    g.empurra_tick(tick(111))
    g.empurra_tick(tick(222))
    g.empurra_tick(tick(999, last=103.0))   # terceiro distinto, mesmo time_msc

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

    # Os tres t_recv_ns distintos sobreviveram — nenhum virou outro.
    recebidos = sorted(r[9] for r in ticks_copiados)
    assert recebidos == [111, 222, 999], (
        f"t_recv_ns que chegaram: {recebidos}, esperados [111, 222, 999]")

    # Duplicata EXATA (mesmo time_msc E mesmo t_recv_ns) continua sumindo:
    # isso protege contra o re-poll da reconexao, que e o objetivo da dedup.
    g2 = Gravador("WINZ26", dsn_url="postgresql://x/x")
    g2.conn = _ConnFalsa()
    cap2: dict[str, list] = {}
    g2._copia = lambda cur, tab, linhas: cap2.setdefault(tab, []).extend(linhas)  # type: ignore[method-assign]
    g2.empurra_tick(tick(111))
    g2.empurra_tick(tick(111))   # mesma coisa: re-poll
    arq2 = list(g2.arquivo)
    g2.arquivo.clear()
    g2._grava(arq2, [])
    assert len(cap2.get("tick", [])) == 1, (
        f"a duplicata exata nao foi removida: {len(cap2.get('tick', []))} "
        f"linhas chegaram ao COPY. Sem isso o UNIQUE do banco derruba o COPY "
        f"inteiro e perde o lote.")


def test_n3_a_gravacao_usa_a_dedup():
    """A função existe E é chamada no caminho de gravação."""
    fonte = BANCO.read_text()
    assert "_sem_repetidos(" in fonte.split("def _sem_repetidos")[1], (
        "`_sem_repetidos` não é chamada no `_grava`: com UNIQUE no banco, "
        "uma duplicata no lote derruba o COPY inteiro")


def test_n3_copydata_ainda_e_usado():
    """Contrapositivo: não pode trocar COPY por INSERT.

    O próprio `banco.py` documenta a medição: COPY 47,3 ms x executemany
    395,7 ms com 3000 linhas.
    """
    assert "copy" in BANCO.read_text().lower(), (
        "o caminho de COPY sumiu — a gravação degradou para INSERT")
