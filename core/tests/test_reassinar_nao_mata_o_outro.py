from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.adaptadores import coletor as mod_coletor  # noqa: E402

class FonteFalsa:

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

    def ler_ticks_janela(self, desde_s, ultimo_msc=0):
        self.leituras += 1
        return []

    def reconectar(self, parar=None):
        return True

def test_reassinar_book_nao_para_o_tick():
    c = mod_coletor.Coletor(simbolo="WINZ26")
    fb, ft = FonteFalsa(), FonteFalsa()
    c._fonte_book, c._fonte_tick = fb, ft
    c._constroi_fontes = lambda: None

    c.iniciar()
    try:
        time.sleep(0.4)
        tick_antes = ft.leituras
        assert tick_antes > 0, "o tick nem começou a ler"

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

        nomes = {t.name for t in c._threads}
        assert nomes == {"book", "tick"}, f"threads vivas: {nomes}"
    finally:
        c.parar(prazo=2.0)

def test_parar_encerra_os_dois_fluxos():
    c = mod_coletor.Coletor(simbolo="WINZ26")
    c._fonte_book, c._fonte_tick = FonteFalsa(), FonteFalsa()
    c._constroi_fontes = lambda: None
    c.iniciar()
    threads = list(c._threads)
    c.parar(prazo=2.0)
    for t in threads:
        assert not t.is_alive(), f"thread {t.name} sobreviveu ao parar()"
