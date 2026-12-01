"""Poda da janela de agressão — cobertura resgatada do `MotorA9` morto.

POR QUE ESTE TESTE NASCEU AQUI
    O `MotorA9` (327 linhas em `winbookcore/estrategia.py`) era o motor
    original, substituído por `SessaoA9`. Ele tinha dois testes próprios de
    poda de janela que o sucessor não herdou:

        test_motor_agressao_poda_janela_de_30s
        test_motor_agressao_separa_compra_e_venda

    Apagar o arquivo teria levado a cobertura junto. A separação compra/venda
    já é coberta em `test_aplicacao`, mas a PODA — o que sai da janela de 30 s
    e deixa de contar — não estava: sem ela, um tick antigo continuaria
    somando e a agressão cresceria para sempre dentro do dia.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402


def test_agressao_poda_janela_de_30s():
    """Tick mais velho que a janela não conta na agressão da regra."""
    agora = [1000.0]
    s = SessaoA9("WINZ26", relogio=lambda: agora[0])
    s.ligar("paper")

    s.empurra_tick(1000.0, +1)
    assert s.agressao() == (1, 0)

    # 35 s depois: o tick de 1000.0 já saiu da janela de 30 s
    agora[0] = 1035.0
    s.empurra_tick(1035.0, 0)      # tick indefinido, mas dispara a poda
    assert s.agressao() == (0, 0)


def test_agressao_separa_compra_e_venda():
    """+1 e -1 contam em contadores distintos; 0 não entra em nenhum."""
    s = SessaoA9("WINZ26")
    s.ligar("paper")
    t = 1000.0

    for _ in range(7):
        s.empurra_tick(t, +1)
    for _ in range(3):
        s.empurra_tick(t, -1)
    s.empurra_tick(t, 0)           # indefinido não conta

    assert s.agressao() == (7, 3)


def test_agressao_poda_e_o_que_impede_crescimento_no_dia():
    """Sem poda a contagem só cresceria; com ela, a janela é o teto."""
    agora = [1000.0]
    s = SessaoA9("WINZ26", relogio=lambda: agora[0])
    s.ligar("paper")

    # 100 ticks espalhados por 100 s
    for i in range(100):
        agora[0] = 1000.0 + i
        s.empurra_tick(agora[0], +1)
    # a janela de 30 s retém no máximo ~31
    comp, _ = s.agressao()
    assert 29 <= comp <= 32, f"janela de 30 s reteve {comp}"
