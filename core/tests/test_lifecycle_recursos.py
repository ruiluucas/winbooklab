"""Ciclo de vida de recursos: o que fica vivo depois de `parar()`.

Ordem do ADR de auditoria (05/12/2026): lock e lifecycle são coisas
diferentes. O lock estava certo em todo o núcleo; o ENCERRAMENTO não estava.

O defeito que estes testes travam
---------------------------------
`Gravador.parar()` fazia:

    self.parar_ev.set()
    if self._thread is not None:
        self._thread.join(timeout=prazo)
        if self._thread.is_alive():
            log.error("gravador nao terminou em %.1fs", prazo)
    self._thread = None          # <-- incondicional
    self._derruba()

O `log.error` avisa e o `= None` apaga a referência no mesmo instante: a
thread que NÃO morreu fica viva, fora do `is_alive()` de qualquer um, e com
`daemon=False` ela impede o processo de sair. O prazo do `join` é enganoso:
ele não limita nada, só decide quando desistir de ESPERAR.

`Watchdog.parar()` tinha a mesma forma (`join(prazo)` e `_thread = None`). Lá
é `daemon=True`, então não segura o processo — mas `iniciar()` depois
devolve cedo (`if self._thread is not None and is_alive()`) e cria uma
SEGUNDA thread de watchdog sobre a mesma instância, sem aviso.

A regra: `join` com prazo é espera, não garantia. Quem desiste de esperar tem
de dizer isso — e não pode perder a referência para quem tentar de novo.
"""

from __future__ import annotations

import threading
import time

import pytest

from winbookcore.banco import Gravador

_DSN_MORTO = "host=127.0.0.1 port=1 dbname=nada user=x password=***"
from winbookcore.infra.watchdog import Watchdog


# --------------------------------------------------------------- Gravador


def _gravador_com_thread_travada(monkeypatch):
    """Gravador cuja thread `_loop` não obedece ao `parar_ev`.

    Simula a condição real: a thread está presa dentro de `_grava()` (I/O de
    rede no COPY) e não volta ao `while` para ver o evento. É o caso que o
    `parar()` precisa sobreviver sem mentir.
    """
    g = Gravador("WINZ26", dsn_url=_DSN_MORTO, lote_seg=0.01, lote_max=1)
    travou = threading.Event()
    larga = threading.Event()

    def loop_travado():
        travou.set()
        larga.wait(30)           # ignora parar_ev de propósito

    g._loop = loop_travado       # a thread criada por iniciar() roda isto
    g.iniciar()
    assert travou.wait(5), "a thread de teste nao chegou a comecar"
    return g, larga


def test_gravador_parar_nao_perde_a_referencia_de_thread_viva(monkeypatch):
    """Se a thread não morreu, a referência tem de FICAR.

    Com `_thread = None` incondicional, ninguém mais consegue `join` e o
    processo (daemon=False) não sai. O teste exige a referência preservada
    e `is_alive()` visível de fora.
    """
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
    """Desistir de esperar tem de ser registrado, não só silenciado."""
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
    """O caminho normal (thread obedece) continua limpando a referência."""
    g = Gravador("WINZ26", dsn_url=_DSN_MORTO, lote_seg=0.01, lote_max=1)
    g.iniciar()
    assert g._thread is not None
    g.parar(prazo=5.0)
    assert g._thread is None, (
        "quando a thread terminou de fato, a referencia deve sumir — senao "
        "`iniciar()` acha que ja esta rodando")


# --------------------------------------------------------------- Watchdog


def test_watchdog_parar_nao_perde_referencia_de_thread_viva(monkeypatch):
    """Mesma regra no watchdog: prazo é espera, não garantia."""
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
    """`iniciar()` com uma thread viva não pode criar outra.

    Hoje ele retorna cedo porque a referência existe. Se `parar()` a apaga
    (o defeito acima), `iniciar()` cria a segunda — duas threads de watchdog
    competindo pelo mesmo `_ultimo`.
    """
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
