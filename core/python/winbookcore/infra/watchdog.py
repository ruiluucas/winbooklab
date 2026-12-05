"""Watchdog: quem vigia o laço não pode ser o próprio laço.

O BURACO (arquitetura proposta, 02/12/2026)
    A detecção de fluxo parado (`leitura_muda`) roda DENTRO do laço, a cada
    `CHECAGEM_LEITURA_S` (2 s). Isso cobre o caso "a ponte parou de mandar
    dado e o laço continua girando".

    Não cobre o caso oposto: **o laço parar**. Se qualquer coisa travar a
    thread do asyncio — uma chamada síncrona que nunca retorna, um deadlock
    no `estado.lock`, um `to_thread` que não volta — o laço para de checar a
    própria saúde junto com todo o resto. O painel mostra o ÚLTIMO frame e
    congela, com aparência de mercado parado.

    Isso já aconteceu neste projeto de outra forma: 130.520 ticks parados
    desde 10:04 e a tela parecendo saudável (`estado.stats`, 23/11/2026). A
    lição de lá foi "contador que congela é indistinguível de tudo bem".
    A lição daqui: quem mede o congelamento não pode congelar junto.

DESENHO
    Thread daemon, independente do asyncio. O laço bate um batimento
    (`bater()`) a cada volta do ciclo. O watchdog compara com o relógio de
    PAREDE (`time.time`, não `monotonic` do laço — que pararia junto) e
    declara travado depois de `limite_s` sem batimento.

    Na primeira detecção ele NÃO mata nada: registra e chama o callback.
    Matar um processo por conta própria trocaria um travamento por um
    restart cego, e no modo `real` isso é sabotagem com nome bonito.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable

log = logging.getLogger("core.watchdog")

#: Sem batimento por este tempo = laço travado. O laço bate a 10 Hz, então
#: 15 s é 150 voltas perdidas — muito acima de qualquer GC ou pico normal,
#: e ainda dentro do que o operador percebe como "travou agora".
#: Limite de batimento, em segundos.
#:
#: 15 -> 25 s (03/12/2026 — cinco quedas medidas no pregão)
#:   15 s é MAIS CURTO que uma reconexão legítima: o cliente espera até 20 s
#:   por uma resposta da ponte (`sync_request_timeout`), e o watchdog
#:   disparava em TODA queda — 5 de 5 testes de fogo. Alarme que sempre
#:   toca não sinaliza nada; só treina a ignorar o vermelho.
#:
#:   35 s = connect (5 s) + request (20 s) + 10 s de folga real. Igualar ao
#:   pior caso não basta: o batimento é do LAÇO, que pode estar a meio ciclo
#:   quando a reconexão começa — precisa sobrar tempo para um ciclo inteiro.
LIMITE_PADRAO_S = 35.0

#: Intervalo de verificação. Menor que o limite para detectar perto do prazo.
INTERVALO_PADRAO_S = 1.0


class Watchdog:
    """Vigia um laço por batimento, de fora dele."""

    def __init__(self, limite_s: float = LIMITE_PADRAO_S,
                 intervalo_s: float = INTERVALO_PADRAO_S,
                 ao_travar: Callable[[float], None] | None = None,
                 relogio: Callable[[], float] = time.time):
        self.limite_s = limite_s
        self.intervalo_s = intervalo_s
        self.ao_travar = ao_travar
        self._relogio = relogio
        #: Marca se já houve o PRIMEIRO batimento. Antes dele, o intervalo
        #: medido é o gap de boot (watchdog subiu, laço ainda não começou) —
        #: e esse número ficaria congelado como "pior atraso de sempre" para
        #: sempre, mascarando um stall real de 3 s que acontecesse depois.
        #: Medido em 02/12: o painel mostrava 2,103 s de boot indefinidamente.
        self._armado = False
        self._ultimo = self._relogio()
        self._lock = threading.Lock()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        #: Quantas vezes declarou travado desde o boot. Contador que só
        #: cresce é auditável; log que passa é esquecido.
        self.travamentos = 0
        #: Maior intervalo entre batimentos observado (o pior atraso real).
        #: Medir isso é o que transforma "está rodando" em "está rodando
        #: com folga de X ms".
        self.maior_intervalo_s = 0.0
        #: Pico da PRIMEIRA volta (boot). Fica separado porque o laço gasta
        #: ~2 s subindo ponta/coletor antes do `while`, e esse intervalo —
        #: embora real — não é regime. Misturado, ele fixa o painel em "2,1 s
        #: de pior atraso" para sempre e esconde um stall real de 3 s depois:
        #: a métrica já estaria em 2,1 e só subiria acima disso.
        self.boot_intervalo_s = 0.0
        self._travado_avisado = False

    # ------------------------------------------------------------- laço
    def bater(self) -> None:
        """Chamado pelo laço, a cada volta. Barato: um float e um lock."""
        agora = self._relogio()
        with self._lock:
            if self._armado:
                delta = agora - self._ultimo
                if delta > self.maior_intervalo_s:
                    self.maior_intervalo_s = delta
            else:
                # Primeiro batimento: o intervalo desde `iniciar()` é o BOOT
                # (ponta, coletor, publicador). Guardado à parte, não como
                # regime.
                self.boot_intervalo_s = agora - self._ultimo
                self._armado = True
            self._ultimo = agora
            self._travado_avisado = False

    # -------------------------------------------------------- watchdog
    def _loop(self) -> None:
        while not self._parar.wait(self.intervalo_s):
            with self._lock:
                atraso = self._relogio() - self._ultimo
            if atraso < self.limite_s:
                continue
            if self._travado_avisado:
                continue          # um aviso por travamento, não um por segundo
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
                # Mesma regra do Gravador (05/12/2026). Aqui a thread e
                # `daemon=True`, entao nao segura o processo — mas apagar a
                # referencia faria `iniciar()` criar uma SEGUNDA thread de
                # watchdog na mesma instancia, e as duas disputariam
                # `_ultimo`, `maior_intervalo_s` e os contadores de travamento.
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
                #: Separado do regime: ver comentário no __init__.
                "boot_intervalo_s": round(self.boot_intervalo_s, 3),
                "limite_s": self.limite_s,
                "travado": atraso >= self.limite_s,
            }
