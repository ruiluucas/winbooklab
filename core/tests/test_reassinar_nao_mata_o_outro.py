"""Reassinar UM fluxo não pode parar o outro.

O BUG (auditoria 02/12/2026, achado #4)
    `iniciar()` passava `self.parar_ev` — o MESMO objeto — para ThreadBook e
    ThreadTick. `reassinar("book")` fazia `self.parar_ev.set()`, sinalizando
    as duas. Só a thread pedida era recriada; a outra morria calada.

    Sintoma: log dizia "reassinado: book", o book voltava, e a fita parava de
    chegar. Coleta pela metade, sem erro.

    O pior é que o comentário do código afirmava o contrário ("Event NOVO por
    thread") — o que existia era um Event novo para a thread recriada, e o
    compartilhado sendo setado antes.

O QUE ESTE TESTE FAZ
    Não usa dublê: sobe um Coletor com fontes falsas que contam leituras e
    verifica, depois de `reassinar("book")`, que a thread do TICK continua
    viva e produzindo.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.adaptadores import coletor as mod_coletor  # noqa: E402


class FonteFalsa:
    """Fonte mínima: conta quantas leituras entregou."""

    def __init__(self) -> None:
        self.leituras = 0
        self.aberta = False

    def abrir(self) -> None:
        self.aberta = True

    def fechar(self) -> None:
        self.aberta = False

    def ler_book(self):
        self.leituras += 1
        return None

    def ler_tick(self):
        self.leituras += 1
        return None

    def ler_ticks_janela(self, desde_s, ultimo_msc=0):
        self.leituras += 1
        return []

    def reconectar(self, parar=None):
        return True


def test_reassinar_book_nao_para_o_tick():
    """Depois de reassinar o book, o tick tem que continuar rodando."""
    c = mod_coletor.Coletor(simbolo="WINZ26")
    fb, ft = FonteFalsa(), FonteFalsa()
    c._fonte_book, c._fonte_tick = fb, ft
    c._constroi_fontes = lambda: None        # já construídas

    c.iniciar()
    try:
        time.sleep(0.4)
        tick_antes = ft.leituras
        assert tick_antes > 0, "o tick nem começou a ler"

        # força reassinatura do BOOK ignorando o cooldown
        c._ultima_reassinatura.pop("book", None)
        r = c.reassinar("book")
        assert r["ok"], f"reassinatura falhou: {r}"

        time.sleep(0.6)
        tick_depois = ft.leituras
        assert tick_depois > tick_antes, (
            f"o TICK parou de ler depois de reassinar o BOOK: "
            f"{tick_antes} -> {tick_depois} leituras. "
            f"É o achado #4: os dois fluxos compartilhavam o mesmo Event e "
            f"reassinar um matava o outro.")

        # as duas threads continuam na lista
        nomes = {t.name for t in c._threads}
        assert nomes == {"book", "tick"}, f"threads vivas: {nomes}"
    finally:
        c.parar(prazo=2.0)


def test_parar_encerra_os_dois_fluxos():
    """CONTROLE: a parada GLOBAL continua parando tudo — o Event por fluxo
    não pode impedir `parar()` de encerrar as duas threads."""
    c = mod_coletor.Coletor(simbolo="WINZ26")
    c._fonte_book, c._fonte_tick = FonteFalsa(), FonteFalsa()
    c._constroi_fontes = lambda: None
    c.iniciar()
    threads = list(c._threads)
    c.parar(prazo=2.0)
    for t in threads:
        assert not t.is_alive(), f"thread {t.name} sobreviveu ao parar()"
