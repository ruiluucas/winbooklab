from __future__ import annotations

import logging
import threading
import time
from typing import Callable

log = logging.getLogger("core.watchdog")

LIMITE_PADRAO_S = 35.0

INTERVALO_PADRAO_S = 1.0

class Watchdog:

    def __init__(self, limite_s: float = LIMITE_PADRAO_S,
                 intervalo_s: float = INTERVALO_PADRAO_S,
                 ao_travar: Callable[[float], None] | None = None,
                 relogio: Callable[[], float] = time.time):
        self.limite_s = limite_s
        self.intervalo_s = intervalo_s
        self.ao_travar = ao_travar
        self._relogio = relogio
        self._armado = False
        self._ultimo = self._relogio()
        self._lock = threading.Lock()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self.travamentos = 0
        self.maior_intervalo_s = 0.0
        self.boot_intervalo_s = 0.0
        self._travado_avisado = False

    def bater(self) -> None:
        agora = self._relogio()
        with self._lock:
            if self._armado:
                delta = agora - self._ultimo
                if delta > self.maior_intervalo_s:
                    self.maior_intervalo_s = delta
            else:
                self.boot_intervalo_s = agora - self._ultimo
                self._armado = True
            self._ultimo = agora
            self._travado_avisado = False

    def _loop(self) -> None:
        while not self._parar.wait(self.intervalo_s):
            with self._lock:
                atraso = self._relogio() - self._ultimo
            if atraso < self.limite_s:
                continue
            if self._travado_avisado:
                continue
            with self._lock:
                self._travado_avisado = True
                self.travamentos += 1
                n = self.travamentos
            log.error(
                "watchdog: laço sem batimento há %.1f s (limite %.1f s) — "
                "travamento #%d. O processo segue vivo; nada foi morto.",
                atraso, self.limite_s, n)
            if self.ao_travar is not None:
                try:
                    self.ao_travar(atraso)
                except Exception:  # noqa: BLE001 — watchdog nunca derruba nada
                    log.exception("watchdog: callback falhou")

    def iniciar(self) -> "Watchdog":
        if self._thread is not None and self._thread.is_alive():
            return self
        self._ultimo = self._relogio()
        self._parar.clear()
        self._thread = threading.Thread(target=self._loop, name="watchdog",
                                        daemon=True)
        self._thread.start()
        return self

    def parar(self, prazo: float = 2.0) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(prazo)
            if self._thread.is_alive():
                log.error("watchdog nao terminou em %.1fs — referencia "
                          "mantida; iniciar() nao vai criar outra", prazo)
            else:
                self._thread = None

    def stats(self) -> dict:
        with self._lock:
            atraso = self._relogio() - self._ultimo
            return {
                "travamentos": self.travamentos,
                "atraso_s": round(atraso, 2),
                "maior_intervalo_s": round(self.maior_intervalo_s, 3),
                "boot_intervalo_s": round(self.boot_intervalo_s, 3),
                "limite_s": self.limite_s,
                "travado": atraso >= self.limite_s,
            }
