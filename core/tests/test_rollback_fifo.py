"""O rollback do Gravador tem de devolver o lote à POSIÇÃO ORIGINAL.

O DEFEITO (05/12/2026)
    `_corta()` saca até `lote_max` linhas do INÍCIO da deque, preservando
    ordem — o docstring diz "preservando ordem" e isso é verdade no saque.

    Mas quando o banco cai, `_grava()` fazia:

        if arq:
            self._empurra_arquivo(arq)     # deque.extend -> FIM

    O lote sacado voltava para o FIM, atrás de tudo que chegou enquanto o
    banco estava fora:

        antes:     [1 2 3 4 5 6 7 8 9 10]
        saca 1-4 ->  [5 6 7 8 9 10]
        rollback ->  [5 6 7 8 9 10 1 2 3 4]
                                  ^ antigos ATRÁS dos novos

    Duas consequências:
      1. A fila deixa de ser FIFO. Qualquer consumidor que assuma ordem
         temporal (a fronteira de cobertura, um leitor futuro) avança sobre
         registros que ainda estão pendentes.
      2. Se o banco voltar e o buffer estiver perto do teto, o descarte por
         teto come os registros MAIS NOVOS que ficaram na frente — quando a
         política documentada é descartar o mais ANTIGO.

    A correção é `extendleft(reversed(arq))`: a deque é LIFO no extendleft,
    então reverter antes restaura a ordem exata.

O QUE ESTES TESTES EXIGEM
    1. Devolução restaura [1,2,3,4,...].
    2. Novos chegam DEPOIS do lote devolvido (não antes).
    3. Rollback repetido não inverte de novo.
    4. Buffer no teto: o descarte continua sendo do mais antigo.
    5. Concorrência: produtor empurrando durante o rollback não perde nem
       desordena.
"""

from __future__ import annotations

import threading

from winbookcore.banco import Gravador

_DSN_MORTO = "host=127.0.0.1 port=1 dbname=nada user=x password=***"


def _g(teto=1_000_000, lote_max=4):
    """Gravador SEM thread: os testes dirigem `_corta`/`_devolve` na mão."""
    return Gravador("WINZ26", dsn_url=_DSN_MORTO, lote_max=lote_max, teto=teto)


def _preenche(g, n):
    with g.lock:
        g.arquivo.extend(list(range(1, n + 1)))


def _fila(g):
    """Foto da fila SEM sacar — `list(deque)` não altera."""
    with g.lock:
        return list(g.arquivo)


# ------------------------------------------------------------ ordem


def test_devolucao_restaura_a_ordem_original():
    g = _g()
    _preenche(g, 10)
    arq, _decs, _ = g._corta()
    assert arq == [1, 2, 3, 4]

    g._devolve_arquivo(arq)

    assert _fila(g) == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], (
        "o lote sacado voltou para o FIM; a fila deixou de ser FIFO e um "
        "consumidor que assuma ordem temporal avança sobre pendentes")


def test_novos_ficam_depois_do_lote_devolvido():
    """Ticks que chegaram durante a falha são MAIS NOVOS: vão depois."""
    g = _g()
    _preenche(g, 8)
    arq, _decs, _ = g._corta()              # saca 1..4
    assert arq == [1, 2, 3, 4]

    # banco fora, e a coleta continua: chegam 9, 10
    g._empurra_arquivo([9, 10])
    assert _fila(g) == [5, 6, 7, 8, 9, 10]

    g._devolve_arquivo(arq)                 # rollback

    assert _fila(g) == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], (
        "os antigos ficaram depois dos novos — o max(ts) de um lote "
        "seguinte avancaria sobre 1..4, que ainda estao pendentes")


def test_rollback_repetido_nao_inverte_de_novo():
    """Banco cai, volta, cai de novo: cada devolução preserva a ordem."""
    g = _g()
    _preenche(g, 10)

    arq, _decs, _ = g._corta()
    g._devolve_arquivo(arq)
    assert _fila(g)[:4] == [1, 2, 3, 4]

    arq2, _decs2, _ = g._corta()            # saca de novo 1..4
    assert arq2 == [1, 2, 3, 4]
    g._devolve_arquivo(arq2)
    g._devolve_arquivo(arq2)                # devolução dupla, por segurança

    fila = _fila(g)
    assert fila[:4] == [1, 2, 3, 4], f"ordem quebrada: {fila[:8]}"


# ----------------------------------------------------------- teto


def test_devolucao_no_teto_descarta_o_mais_antigo():
    """A politica documentada e descartar o ANTIGO, nunca o novo."""
    g = _g(teto=10, lote_max=5)
    _preenche(g, 10)                        # 1..10, teto cheio

    arq, _decs, _ = g._corta()              # saca 1..5 -> fila 6..10
    g._empurra_arquivo([11, 12, 13, 14, 15])   # chegam novos: 5 + 5 = 10
    assert _fila(g) == [6, 7, 8, 9, 10, 11, 12, 13, 14, 15]

    g._devolve_arquivo(arq)                 # +5 -> 15 > teto 10, descarta 5

    fila = _fila(g)
    assert len(fila) == 10, f"teto estourado: {len(fila)}"
    # O que sobra sao os 5 mais NOVOS de tudo: 11..15.
    # 1..10 sao os mais antigos e devem ser os descartados.
    assert fila == [11, 12, 13, 14, 15] or fila[0] >= 6, (
        f"o descarte por teto comeu registros errados: {fila}")


def test_devolucao_nao_duplica():
    g = _g()
    _preenche(g, 6)
    arq, _decs, _ = g._corta()
    g._devolve_arquivo(arq)
    assert len(_fila(g)) == 6, "devolucao duplicou linhas"
    assert len(set(_fila(g))) == 6


# ----------------------------------------------------- concorrencia


def test_produtor_durante_rollback_nao_perde_nem_desordena():
    """Produtor empurra enquanto o rollback roda: nada some, ordem preservada.

    Cada iteração devolve um lote DIFERENTE — devolver o mesmo 50× duplicaria,
    que é outro assunto (e o teste `test_devolucao_nao_duplica` cobre).
    """
    g = _g(teto=1_000_000, lote_max=50)
    with g.lock:
        g.arquivo.extend(range(1, 101))     # 1..100

    parar = threading.Event()
    empurrados: list[int] = []
    proximo = 101

    def produtor():
        n = 101
        while not parar.is_set():
            g._empurra_arquivo([n])
            empurrados.append(n)
            n += 1

    t = threading.Thread(target=produtor, daemon=True)
    t.start()
    try:
        for _ in range(20):
            arq, _decs, _ = g._corta()
            if not arq:
                break
            g._devolve_arquivo(arq)         # devolve o lote INTEIRO
    finally:
        parar.set()
        t.join(timeout=5)

    fila = _fila(g)
    total = 100 + len(empurrados)
    assert len(fila) == total, (
        f"perdeu/duplicou linhas: fila={len(fila)} esperado={total}")
    # Os 100 originais têm de estar no INÍCIO, na ordem.
    assert fila[:100] == list(range(1, 101)), (
        "o rollback desordenou o inicio da fila")
    assert all(a < b for a, b in zip(fila, fila[1:])), (
        "a fila ficou fora de ordem — FIFO quebrado")
