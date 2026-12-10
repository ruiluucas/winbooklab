from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.adaptadores import mt5 as mod  # noqa: E402
from winbookcore.adaptadores.mt5 import (  # noqa: E402
    COUNT_TICKS,
    SATURACAO_LOTE,
    FonteMT5,
)

class ClienteQueDevolve:

    def __init__(self, n):
        self.n = n
        self.pedidos = []

    def copy_ticks_from(self, desde, count=None, flags=None):
        self.pedidos.append((desde, count, flags))
        return [(1796288945 + i // 200, 1.0, 2.0, 0.0, 1.0,
                 1796288945000 + i, 2, 1.0) for i in range(self.n)]

def _fonte(n):
    c = ClienteQueDevolve(n)
    f = FonteMT5.__new__(FonteMT5)
    f._c = c
    f.simbolo = "WINZ26"
    f.lotes_saturados = 0
    f.ultimo_lote = 0
    f.ultimo_rtt_ns = 0
    return f, c

def test_teto_cabe_no_orcamento_do_poll():
    intervalo_poll_s = 0.05
    pior_por_poll = 2318 * intervalo_poll_s
    assert COUNT_TICKS >= pior_por_poll, (
        f"COUNT_TICKS={COUNT_TICKS} abaixo do pior lote por poll "
        f"({pior_por_poll:.0f}) — satura em rajada")
    assert COUNT_TICKS <= 1000, (
        f"COUNT_TICKS={COUNT_TICKS} × 20 Hz = {COUNT_TICKS * 20} linhas/s "
        f"atravessando RPyC — foi assim que o ciclo chegou a 60 s")
    assert SATURACAO_LOTE == COUNT_TICKS

def test_lote_cheio_incrementa_o_contador():
    f, _ = _fonte(COUNT_TICKS)
    f.ler_ticks_janela(1796288945, 0)
    assert f.lotes_saturados == 1, (
        "lote cheio não foi contado — a perda continua invisível")
    assert f.ultimo_lote == COUNT_TICKS

def test_lote_abaixo_do_teto_nao_conta():
    f, _ = _fonte(COUNT_TICKS - 1)
    f.ler_ticks_janela(1796288945, 0)
    assert f.lotes_saturados == 0
    assert f.ultimo_lote == COUNT_TICKS - 1

def test_lote_vazio_nao_conta_como_saturacao():
    f, _ = _fonte(0)
    f.ler_ticks_janela(1796288945, 0)
    assert f.lotes_saturados == 0
    assert f.ultimo_lote == 0

def test_saturacao_acumula_entre_polls():
    f, _ = _fonte(COUNT_TICKS)
    for _ in range(3):
        f.ler_ticks_janela(1796288945, 0)
    assert f.lotes_saturados == 3

def test_contador_sobrevive_a_lote_curto_depois():
    f, c = _fonte(COUNT_TICKS)
    f.ler_ticks_janela(1796288945, 0)
    c.n = 10
    f.ler_ticks_janela(1796288946, 0)
    assert f.lotes_saturados == 1
    assert f.ultimo_lote == 10

def test_pede_o_teto_novo_na_ponte():
    f, c = _fonte(5)
    f.ler_ticks_janela(1796288945, 0)
    assert c.pedidos, "não chamou a ponte"
    _, count, flags = c.pedidos[0]
    assert count == COUNT_TICKS, (
        f"pediu {count} negócios com teto {COUNT_TICKS} configurado")
    assert flags == mod.COPY_TICKS_TRADE
