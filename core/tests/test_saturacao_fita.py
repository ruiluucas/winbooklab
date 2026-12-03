"""Saturação da fita: o teto parte do medido, e o lote cheio é detectado.

POR QUE (03/12/2026 — medido com mercado aberto)
    `COUNT_TICKS = 150` vinha de uma premissa de 123 ticks/s. O medido foi
    p50 = 544/s (60 s de WINZ26), com 92% dos segundos acima de 150.

    Efeito: 150 linhas com apenas 5 `msc` únicos (145 repetidos) enquanto o
    segundo tinha 177 negócios — 15,3% de perda, sem erro nenhum.

    Aumentar o teto sozinho NÃO bastaria: p95 = 1.827, então qualquer valor
    abaixo disso ainda satura. O que faltava era DETECTAR.
"""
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
    """Devolve `n` linhas canônicas, todas do mesmo instante."""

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


# ------------------------------------------------------------- o teto
def test_teto_cabe_no_orcamento_do_poll():
    """O teto é limitado pelo CUSTO POR POLL, não pela taxa do mercado.

    ERRO QUE ESTE TESTE EXISTE PARA IMPEDIR (03/12/2026)
        A 1ª correção subiu o teto para 2.000 argumentando "p95 é 1.827, então
        preciso de mais que isso". A conta estava incompleta: o coletor pede a
        JANELA INTEIRA a 20 Hz, então o custo é `COUNT_TICKS × 20` linhas por
        segundo atravessando RPyC.

        Medido: ciclo de 60.048 ms, watchdog disparando, ponte travada e a
        CAPTURA PARADA. A "correção" da saturação parou o sistema inteiro.

        O lote TÍPICO é `taxa × intervalo`, não a taxa no segundo:
            p50 544/s × 0,05 s = 27 ticks por poll

        600 cobre o pior caso medido (2.318/s × 0,05 = 116) com folga e cabe
        nos 50 ms do poll.
    """
    intervalo_poll_s = 0.05          # INTERVALO_TICK_S, 20 Hz
    pior_por_poll = 2318 * intervalo_poll_s   # pior taxa medida × poll
    assert COUNT_TICKS >= pior_por_poll, (
        f"COUNT_TICKS={COUNT_TICKS} abaixo do pior lote por poll "
        f"({pior_por_poll:.0f}) — satura em rajada")
    # O orçamento: 2.000 linhas × 20 Hz pararam a captura (medido). Ficar bem
    # abaixo disso é o que impede a ponte de virar gargalo.
    assert COUNT_TICKS <= 1000, (
        f"COUNT_TICKS={COUNT_TICKS} × 20 Hz = {COUNT_TICKS * 20} linhas/s "
        f"atravessando RPyC — foi assim que o ciclo chegou a 60 s")
    assert SATURACAO_LOTE == COUNT_TICKS


# --------------------------------------------------------- deteccao
def test_lote_cheio_incrementa_o_contador():
    """O lote cheio é o sinal de que pode haver mais negócio além do teto."""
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
    """Mercado parado devolve [] — isso não é saturação."""
    f, _ = _fonte(0)
    f.ler_ticks_janela(1796288945, 0)
    assert f.lotes_saturados == 0
    assert f.ultimo_lote == 0


def test_saturacao_acumula_entre_polls():
    """É contador de ocorrência, não boolean do último poll."""
    f, _ = _fonte(COUNT_TICKS)
    for _ in range(3):
        f.ler_ticks_janela(1796288945, 0)
    assert f.lotes_saturados == 3


def test_contador_sobrevive_a_lote_curto_depois():
    """Um poll saturado seguido de um curto não zera a contagem."""
    f, c = _fonte(COUNT_TICKS)
    f.ler_ticks_janela(1796288945, 0)
    c.n = 10
    f.ler_ticks_janela(1796288946, 0)
    assert f.lotes_saturados == 1
    assert f.ultimo_lote == 10


# ------------------------------------------------------- pedido correto
def test_pede_o_teto_novo_na_ponte():
    """O teto tem de chegar ao `count` da chamada — não só existir como
    constante."""
    f, c = _fonte(5)
    f.ler_ticks_janela(1796288945, 0)
    assert c.pedidos, "não chamou a ponte"
    _, count, flags = c.pedidos[0]
    assert count == COUNT_TICKS, (
        f"pediu {count} negócios com teto {COUNT_TICKS} configurado")
    assert flags == mod.COPY_TICKS_TRADE
