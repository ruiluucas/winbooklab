
from __future__ import annotations

import threading

from winbookcore.banco import Gravador

_DSN_MORTO = "host=127.0.0.1 port=1 dbname=nada user=x password=***"

def _g(teto=1_000_000, lote_max=4):
    return Gravador("WINZ26", dsn_url=_DSN_MORTO, lote_max=lote_max, teto=teto)

def _preenche(g, n):
    with g.lock:
        g.arquivo.extend(list(range(1, n + 1)))

def _fila(g):
    with g.lock:
        return list(g.arquivo)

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
    g = _g()
    _preenche(g, 8)
    arq, _decs, _ = g._corta()
    assert arq == [1, 2, 3, 4]

    g._empurra_arquivo([9, 10])
    assert _fila(g) == [5, 6, 7, 8, 9, 10]

    g._devolve_arquivo(arq)

    assert _fila(g) == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], (
        "os antigos ficaram depois dos novos — o max(ts) de um lote "
        "seguinte avancaria sobre 1..4, que ainda estao pendentes")

def test_rollback_repetido_nao_inverte_de_novo():
    g = _g()
    _preenche(g, 10)

    arq, _decs, _ = g._corta()
    g._devolve_arquivo(arq)
    assert _fila(g)[:4] == [1, 2, 3, 4]

    arq2, _decs2, _ = g._corta()
    assert arq2 == [1, 2, 3, 4]
    g._devolve_arquivo(arq2)
    g._devolve_arquivo(arq2)

    fila = _fila(g)
    assert fila[:4] == [1, 2, 3, 4], f"ordem quebrada: {fila[:8]}"

def test_devolucao_no_teto_descarta_o_mais_antigo():
    g = _g(teto=10, lote_max=5)
    _preenche(g, 10)

    arq, _decs, _ = g._corta()
    g._empurra_arquivo([11, 12, 13, 14, 15])
    assert _fila(g) == [6, 7, 8, 9, 10, 11, 12, 13, 14, 15]

    g._devolve_arquivo(arq)

    fila = _fila(g)
    assert len(fila) == 10, f"teto estourado: {len(fila)}"
    assert fila == [11, 12, 13, 14, 15] or fila[0] >= 6, (
        f"o descarte por teto comeu registros errados: {fila}")

def test_devolucao_nao_duplica():
    g = _g()
    _preenche(g, 6)
    arq, _decs, _ = g._corta()
    g._devolve_arquivo(arq)
    assert len(_fila(g)) == 6, "devolucao duplicou linhas"
    assert len(set(_fila(g))) == 6

def test_produtor_durante_rollback_nao_perde_nem_desordena():
    g = _g(teto=1_000_000, lote_max=50)
    with g.lock:
        g.arquivo.extend(range(1, 101))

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
            g._devolve_arquivo(arq)
    finally:
        parar.set()
        t.join(timeout=5)

    fila = _fila(g)
    total = 100 + len(empurrados)
    assert len(fila) == total, (
        f"perdeu/duplicou linhas: fila={len(fila)} esperado={total}")
    assert fila[:100] == list(range(1, 101)), (
        "o rollback desordenou o inicio da fila")
    assert all(a < b for a, b in zip(fila, fila[1:])), (
        "a fila ficou fora de ordem — FIFO quebrado")
