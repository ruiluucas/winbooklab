
from __future__ import annotations

import threading

import pytest

from winbookcore.banco import Gravador

_DSN_MORTO = "host=127.0.0.1 port=1 dbname=nada user=x password=***"

def _com_loop_travado():
    g = Gravador("WINZ26", dsn_url=_DSN_MORTO, lote_seg=999.0, lote_max=10**9)
    travou, larga = threading.Event(), threading.Event()

    def loop():
        travou.set()
        larga.wait(30)

    g._loop = loop
    g.iniciar()
    assert travou.wait(5)
    return g, larga

def test_parar_que_desiste_preserva_o_buffer():
    g, larga = _com_loop_travado()
    try:
        with g.lock:
            g.arquivo.extend([("book", i) for i in range(5)])
            g.decisao.append(("dec", 1))
        g.parar(prazo=0.2)
        with g.lock:
            assert len(g.arquivo) == 5, (
                "parar() descartou linhas de arquivo que a thread ainda ia gravar")
            assert len(g.decisao) == 1, (
                "parar() descartou DECISAO — essa fila nunca descarta")
    finally:
        larga.set()
        if g._thread is not None:
            g._thread.join(timeout=5)

def test_segunda_chamada_de_parar_funciona():
    g, larga = _com_loop_travado()
    try:
        g.parar(prazo=0.1)
        assert g._thread is not None and g._thread.is_alive()
        larga.set()
        g.parar(prazo=5.0)
        assert g._thread is None, (
            "a segunda chamada devia ter feito join e limpado a referencia")
    finally:
        larga.set()
        if g._thread is not None:
            g._thread.join(timeout=5)

def test_conexao_nao_e_derrubada_por_baixo_da_thread_viva():
    g, larga = _com_loop_travado()
    derrubou = []
    g._derruba = lambda: derrubou.append(1)
    try:
        g.parar(prazo=0.1)
        assert derrubou == [], (
            "parar() derrubou a conexao com a thread ainda viva; se ela voltar "
            "do I/O, grava num socket morto")
        larga.set()
        g.parar(prazo=5.0)
        assert derrubou == [1], (
            "com a thread morta, a conexao TEM de ser fechada — senao vaza")
    finally:
        larga.set()
        if g._thread is not None:
            g._thread.join(timeout=5)

def test_grace_period_do_compose_cabe_dois_parar():
    import os
    import re
    raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    with open(os.path.join(raiz, "docker-compose.yml"), encoding="utf-8") as f:
        texto = f.read()
    m = re.search(r"stop_grace_period:\s*(\d+)s?", texto)
    assert m, ("docker-compose.yml perdeu `stop_grace_period`. Sem ele vale o "
               "default de 10 s do Docker, que nao deixa folga para o drain "
               "depois de um `parar()` que desistiu")
    prazo_container = int(m.group(1))
    PRAZO_PARAR = 5
    assert prazo_container >= 3 * PRAZO_PARAR, (
        f"stop_grace_period={prazo_container}s e menor que 3x o prazo do "
        f"parar() ({PRAZO_PARAR}s): cabe uma tentativa, nao o drain depois dela")
