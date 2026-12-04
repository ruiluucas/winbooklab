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
    from winbookcore.banco import _sem_repetidos

    # tick: 1=symbol 2=time_msc 8=t_recv_ns
    def tick(t_msc, t_recv):
        r = [None] * 14
        r[1] = "WINZ26"
        r[2] = t_msc
        r[8] = t_recv
        return tuple(r)

    linhas = [tick(1000, 111), tick(1000, 222), tick(1000, 111)]
    saida = _sem_repetidos(linhas, (1, 2, 8))

    assert len(saida) == 2, (
        "dois negócios com o MESMO time_msc e t_recv diferente foram "
        "colapsados — `t_recv_ns` existe justamente para distingui-los")
    assert len(_sem_repetidos([tick(1000, 111), tick(1000, 111)],
                              (1, 2, 8))) == 1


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
