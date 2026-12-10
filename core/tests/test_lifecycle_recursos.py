
from __future__ import annotations

import threading
import time

import pytest

from winbookcore.banco import Gravador

_DSN_MORTO = "host=127.0.0.1 port=1 dbname=nada user=x password=***"
from winbookcore.infra.watchdog import Watchdog

def _gravador_com_thread_travada(monkeypatch):
    g = Gravador("WINZ26", dsn_url=_DSN_MORTO, lote_seg=0.01, lote_max=1)
    travou = threading.Event()
    larga = threading.Event()

    def loop_travado():
        travou.set()
        larga.wait(30)

    g._loop = loop_travado
    g.iniciar()
    assert travou.wait(5), "a thread de teste nao chegou a comecar"
    return g, larga

def test_gravador_parar_nao_perde_a_referencia_de_thread_viva(monkeypatch):
    g, larga = _gravador_com_thread_travada(monkeypatch)
    try:
        g.parar(prazo=0.2)
        assert g._thread is not None, (
            "parar() apagou a referencia mesmo com a thread viva — nao ha mais "
            "como esperar por ela e o processo nao termina (daemon=False)")
        assert g._thread.is_alive(), (
            "o teste precisa de uma thread que NAO morreu no prazo")
    finally:
        larga.set()
        if g._thread is not None:
            g._thread.join(timeout=5)

def test_gravador_parar_avisa_que_desistiu(monkeypatch, caplog):
    g, larga = _gravador_com_thread_travada(monkeypatch)
    try:
        with caplog.at_level("ERROR"):
            g.parar(prazo=0.2)
        assert any("gravador nao terminou" in r.message for r in caplog.records), (
            "parar() desistiu da thread sem registrar o motivo")
    finally:
        larga.set()
        if g._thread is not None:
            g._thread.join(timeout=5)

def test_gravador_parar_limpa_referencia_quando_a_thread_morre():
    g = Gravador("WINZ26", dsn_url=_DSN_MORTO, lote_seg=0.01, lote_max=1)
    g.iniciar()
    assert g._thread is not None
    g.parar(prazo=5.0)
    assert g._thread is None, (
        "quando a thread terminou de fato, a referencia deve sumir — senao "
        "`iniciar()` acha que ja esta rodando")

def test_watchdog_parar_nao_perde_referencia_de_thread_viva(monkeypatch):
    viu = threading.Event()
    larga = threading.Event()

    w = Watchdog()
    w._loop = lambda: (viu.set(), larga.wait(30))
    w.iniciar()
    assert viu.wait(5)

    try:
        w.parar(prazo=0.2)
        assert w._thread is not None, (
            "watchdog.parar() apagou a referencia com a thread viva; o "
            "proximo iniciar() criaria uma SEGUNDA thread na mesma instancia")
        assert w._thread.is_alive()
    finally:
        larga.set()
        if w._thread is not None:
            w._thread.join(timeout=5)

def test_watchdog_iniciar_recusa_segunda_thread_na_mesma_instancia():
    viu = threading.Event()
    larga = threading.Event()
    w = Watchdog()
    w._loop = lambda: (viu.set(), larga.wait(30))
    w.iniciar()
    primeira = w._thread
    assert viu.wait(5)
    try:
        w.iniciar()
        assert w._thread is primeira, (
            "iniciar() trocou a thread por uma nova com a primeira viva")
        viva = [t for t in threading.enumerate() if t.name == "watchdog"]
        assert len(viva) == 1, f"duas threads de watchdog vivas: {viva}"
    finally:
        larga.set()
        if primeira is not None:
            primeira.join(timeout=5)
