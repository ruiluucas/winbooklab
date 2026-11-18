"""`winbookcore.coletor` — fachada sobre `aplicacao.coletar_snapshot` + threads.

O QUE MUDOU DE LUGAR
    `Snapshot`/`Tick` e `lado_inferido` agora vivem em `dominio/` (eram regra,
    não transporte). O estado compartilhado virou `EstadoDeMercado` na
    aplicação, com dono único das janelas.

O QUE CONTINUA AQUI
    As duas threads (`ThreadBook`, `ThreadTick`) — porque thread é detalhe de
    execução, não de regra. Elas falam com a PORTA `FonteDeMercado`, então
    funcionam tanto com RPyC de verdade quanto com a ponte falsa dos testes.
"""
from __future__ import annotations

import logging
import threading
import time

from ..aplicacao.coletar_snapshot import (  # noqa: F401 — reexport
    ColetarSnapshot, EstadoDeMercado, LADO_ASK, LADO_BID, lado_inferido,
)
from ..aplicacao.sessao import SessaoA9
from ..dominio.mercado import Snapshot, Tick  # noqa: F401 — reexport
from ..portas.fonte_mercado import ErroDeFonte

log = logging.getLogger("core.coletor")

INTERVALO_MS = 100          # alvo de polling (~10 snap/s)
FALHAS_PARA_RECONECTAR = 3
JAN_TICK = 20_000           # ticks em memória para agressão/arquivo


class _Leitor(threading.Thread):
    """Base das duas threads de leitura. Para por Event, não por daemon.

    Não-daemon de propósito: `parar()` sinaliza, faz `join` com prazo e o
    processo termina limpo. PID 1 ignorando SIGTERM faz `docker stop` esperar
    10 s para matar na marra.
    """

    def __init__(self, nome, aplica, fonte, parar: threading.Event):
        super().__init__(name=nome, daemon=False)
        self.aplica = aplica
        self.fonte = fonte
        self.parar_ev = parar
        self.falhas = 0

    def _reconectar(self):
        log.warning("[%s] %d falhas seguidas, reconectando", self.name, self.falhas)
        ok = getattr(self.fonte, "reconectar", None)
        if ok is None or not ok(parar=self.parar_ev):
            raise ErroDeFonte(f"{self.name}: reconexao esgotada")
        self.falhas = 0


class ThreadBook(_Leitor):
    def run(self):
        while not self.parar_ev.is_set():
            t0 = time.time_ns()
            try:
                snap = self.fonte.ler_book()
                t1 = time.time_ns()
                if snap is None:
                    # book vazio logo após market_book_add é normal: não é falha
                    self.parar_ev.wait(INTERVALO_MS / 1000)
                    continue
                self.falhas = 0
                self.aplica.aplicar_snapshot(snap)
                self.aplica.estado.latencias_ms.append((t1 - t0) / 1e6)
                if len(self.aplica.estado.latencias_ms) > 500:
                    del self.aplica.estado.latencias_ms[0]
            except ErroDeFonte as e:
                self.falhas += 1
                self.aplica.estado.erros.append(f"book: {str(e)[:120]}")
                if self.falhas >= FALHAS_PARA_RECONECTAR:
                    try:
                        self._reconectar()
                    except ErroDeFonte as e2:
                        self.aplica.estado.erros.append(str(e2)[:200])
                        self.parar_ev.set()
                        return
                self.parar_ev.wait(0.5)
                continue
            except Exception as e:  # noqa: BLE001
                log.exception("[book] erro inesperado")
                self.aplica.estado.erros.append(f"book inesperado: {str(e)[:120]}")
                self.parar_ev.wait(1.0)
                continue
            resto = INTERVALO_MS / 1000 - (time.time_ns() - t0) / 1e9
            if resto > 0:
                self.parar_ev.wait(resto)


class ThreadTick(_Leitor):
    def run(self):
        ant = None
        while not self.parar_ev.is_set():
            t0 = time.time_ns()
            try:
                t = self.fonte.ler_tick()
                self.falhas = 0
                if t is None:
                    self.parar_ev.wait(0.05)
                    continue
                if t.time_msc == ant:
                    self.parar_ev.wait(0.02)
                    continue
                ant = t.time_msc
                self.aplica.aplicar_tick(t)
            except ErroDeFonte as e:
                self.falhas += 1
                self.aplica.estado.erros.append(f"tick: {str(e)[:120]}")
                if self.falhas >= FALHAS_PARA_RECONECTAR:
                    try:
                        self._reconectar()
                        ant = None
                    except ErroDeFonte as e2:
                        self.aplica.estado.erros.append(str(e2)[:200])
                        self.parar_ev.set()
                        return
                self.parar_ev.wait(0.5)
                continue
            except Exception:  # noqa: BLE001
                log.exception("[tick] erro inesperado")
                self.parar_ev.wait(1.0)
                continue
            resto = 0.05 - (time.time_ns() - t0) / 1e9
            if resto > 0:
                self.parar_ev.wait(resto)


class Coletor:
    """Dono das duas threads. `prepara()`/`iniciar()`/`parar()` idempotentes.

    Recebe as FONTES já construídas (porta `FonteDeMercado`), não host/porta:
    é o wiring que sabe que existe RPyC.
    """

    def __init__(self, simbolo, host=None, port=None, *,
                 fonte_book=None, fonte_tick=None, coletar=None, sessao=None):
        self.simbolo = simbolo
        self.host, self.port = host, port
        self.sessao = sessao or SessaoA9(simbolo)
        self.estado = EstadoDeMercado(simbolo)
        self.coletar = coletar or ColetarSnapshot(self.estado, self.sessao)
        self.parar_ev = threading.Event()
        self._threads: list[threading.Thread] = []
        self.erro: str | None = None
        self._fonte_book = fonte_book
        self._fonte_tick = fonte_tick

    def _constroi_fontes(self):
        from ..adaptadores.mt5 import FonteMT5
        if self._fonte_book is None:
            self._fonte_book = FonteMT5(self.host, self.port, self.simbolo,
                                        com_book=True)
        if self._fonte_tick is None:
            self._fonte_tick = FonteMT5(self.host, self.port, self.simbolo,
                                        com_book=False)

    def prepara(self):
        """Conexões + market_book_add. Levanta ErroDeFonte se não responde."""
        self._constroi_fontes()
        assert self._fonte_book is not None and self._fonte_tick is not None
        self._fonte_book.abrir()
        # market_book_get devolve 0 logo depois do add
        time.sleep(1.0)
        self._fonte_tick.abrir()
        return self

    def aquece_do_banco(self, mids):
        n = self.sessao.aquecer(mids)
        log.info("aquecido com %d mids do dia", n)
        return n

    def iniciar(self):
        if self._threads:
            return self
        self._constroi_fontes()
        self.parar_ev.clear()
        self._threads = [
            ThreadBook("book", self.coletar, self._fonte_book, self.parar_ev),
            ThreadTick("tick", self.coletar, self._fonte_tick, self.parar_ev),
        ]
        for t in self._threads:
            t.start()
        log.info("coletor ativo: %s @ %s:%s", self.simbolo, self.host, self.port)
        return self

    def saudavel(self):
        return self.coletar.saudavel()

    def parar(self, prazo=5.0):
        self.parar_ev.set()
        for t in self._threads:
            t.join(timeout=prazo)
            if t.is_alive():
                log.error("thread %s nao terminou em %.1fs", t.name, prazo)
        self._threads = []
        for f in (self._fonte_book, self._fonte_tick):
            if f is not None:
                try:
                    f.fechar()
                except Exception:  # noqa: BLE001
                    pass
        log.info("coletor parado: %s", self.estado.stats())


__all__ = ["Coletor", "ThreadBook", "ThreadTick", "EstadoDeMercado",
           "ColetarSnapshot", "Snapshot", "Tick", "lado_inferido",
           "LADO_BID", "LADO_ASK"]
