"""C1 — `parar()` que abandona thread viva e `iniciar()` que cria um 2º par.

POR QUE ESTE TESTE (03/12/2026 — achado C1 da auditoria)
    `_parar()` faz:

        for t in self._threads:
            t.join(timeout=prazo)
            if t.is_alive():
                log.error("thread %s nao terminou ...")   # <-- só loga

        self._threads = []          # <-- esquece as vivas
        self._fecha_fontes()        # <-- fecha a fonte DELAS

    E `iniciar()` só se protege com `if self._threads: return self`. Como a
    lista ficou vazia, a próxima chamada cria um PAR NOVO sobre as mesmas
    duas `FonteMT5` — e as duas conexões RPyC passam a ter DUAS threads
    lendo cada (invariante do AGENTS.md violado), enquanto o `parar()`
    anterior já tinha fechado a fonte por baixo das antigas.

O QUE O TESTE EXIGE
    Depois do ciclo `parar()` (que não conseguiu encerrar) + `iniciar()`,
    não pode haver mais de uma thread por nome — nem thread viva que o
    coletor não conheça.
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time

import pytest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "python"))
sys.path.insert(0, AQUI)

pytest.importorskip("rpyc")

from ponte_falsa import PonteFalsa  # noqa: E402
from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.adaptadores.coletor import Coletor  # noqa: E402

SIMB = "WINZ26"


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _contagem() -> dict[str, int]:
    """Quantas threads vivas por nome — book/tick contam separado."""
    d: dict[str, int] = {}
    for t in threading.enumerate():
        if t.name in ("book", "tick"):
            d[t.name] = d.get(t.name, 0) + 1
    return d


def _espera(pred, limite=5.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < limite:
        if pred():
            return True
        time.sleep(0.02)
    return False


class FonteQueTrava:
    """Fonte cujo `ler_book` NÃO retorna — a thread fica presa nela.

    É o cenário real do C1: ponte viva-e-muda. `join(prazo)` desiste, a
    thread continua viva, e o `parar()` zera `_threads` mesmo assim.
    """

    def __init__(self):
        self.aberta = False
        self.liberar = threading.Event()

    def abrir(self):
        self.aberta = True

    def fechar(self):
        self.aberta = False

    def reconectar(self, parar=None):
        return True

    def ler_book(self):
        # Trava até o teste liberar — ignora o `parar_ev` de propósito:
        # é o caso "thread que não obedece ao sinal".
        #   O TETO é curto (2 s) só para o teste não pagar 30 s na limpeza;
        #   a fixture sempre faz `liberar.set()` no teardown, e as asserções
        #   já rodaram antes disso.
        self.liberar.wait(2.0)
        return None


@pytest.fixture
def coletor():
    porta = _porta_livre()
    p = PonteFalsa(porta=porta, preco=172_000.0).iniciar()
    e = EstadoDeMercado(SIMB)
    c = Coletor(SIMB, fonte_book=None, fonte_tick=None,
                host="127.0.0.1", port=porta,
                coletar=ColetarSnapshot(e, SessaoA9(SIMB)),
                sessao=SessaoA9(SIMB))
    c.prepara()
    yield c, p
    for limpa in (lambda: c.parar(prazo=2.0), p.parar):
        try:
            limpa()
        except Exception:
            pass


@pytest.fixture
def coletor_travado():
    """Coletor cuja thread `book` está PRESA na leitura — o caso do C1."""
    porta = _porta_livre()
    p = PonteFalsa(porta=porta, preco=172_000.0).iniciar()
    e = EstadoDeMercado(SIMB)
    trava = FonteQueTrava()
    c = Coletor(SIMB, fonte_book=trava, fonte_tick=None,
                host="127.0.0.1", port=porta,
                coletar=ColetarSnapshot(e, SessaoA9(SIMB)),
                sessao=SessaoA9(SIMB))
    c.prepara()
    yield c, p, trava
    trava.liberar.set()
    for limpa in (lambda: c.parar(prazo=2.0), p.parar):
        try:
            limpa()
        except Exception:
            pass


def test_c1_parar_com_thread_que_nao_encerra_nao_libera_novo_par(coletor_travado):
    """`parar()` não encerra a thread travada; `iniciar()` NÃO pode duplicar."""
    c, _, trava = coletor_travado
    c.iniciar()
    assert _espera(lambda: _contagem().get("book") == 1), "book não subiu"

    # A thread está PRESA em `ler_book` (trava até liberarmos).
    time.sleep(0.1)

    # Prazo curto: o join desiste e a thread segue viva.
    c.parar(prazo=0.2)
    vivas_depois_de_parar = _contagem()
    assert vivas_depois_de_parar.get("book", 0) >= 1, (
        "o cenário do teste exige uma thread que sobreviveu ao parar()")

    # O slot `_threads` foi zerado mesmo assim — é o defeito do C1.
    c.iniciar()
    time.sleep(0.4)

    depois = _contagem()
    assert depois.get("book", 0) <= 1, (
        f"C1: {depois.get('book')} threads 'book' vivas para o MESMO fluxo. "
        f"`parar(prazo=0)` abandonou a thread e zerou `_threads`; `iniciar()` "
        f"criou um segundo par sobre a mesma FonteMT5 (RPyC serializado).")
    assert depois.get("tick", 0) <= 1, (
        f"C1: {depois.get('tick')} threads 'tick' vivas para o MESMO fluxo.")


def test_c1_iniciar_apos_parar_incompleto_nao_fica_sem_thread(coletor):
    """O outro lado: não basta recusar — o coletor tem de VOLTAR a ler."""
    c, _ = coletor
    c.iniciar()
    assert _espera(lambda: _contagem().get("book") == 1)

    c.parar(prazo=0.0)
    c.iniciar()

    # O coletor precisa estar funcional: threads vivas e conhecidas.
    assert _espera(lambda: len(c._threads) > 0, 3.0), (
        "depois de parar incompleto + iniciar, o coletor ficou sem thread")
    vivas = _contagem()
    assert vivas.get("book", 0) == 1, (
        f"esperava exatamente 1 thread 'book', achei {vivas.get('book')}")
