from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402

def test_agressao_poda_janela_de_30s():
    agora = [1000.0]
    s = SessaoA9("WINZ26", relogio=lambda: agora[0])
    s.ligar("paper")

    s.empurra_tick(1000.0, +1)
    assert s.agressao() == (1, 0)

    agora[0] = 1035.0
    s.empurra_tick(1035.0, 0)
    assert s.agressao() == (0, 0)

def test_agressao_separa_compra_e_venda():
    s = SessaoA9("WINZ26")
    s.ligar("paper")
    t = 1000.0

    for _ in range(7):
        s.empurra_tick(t, +1)
    for _ in range(3):
        s.empurra_tick(t, -1)
    s.empurra_tick(t, 0)

    assert s.agressao() == (7, 3)

def test_agressao_poda_e_o_que_impede_crescimento_no_dia():
    agora = [1000.0]
    s = SessaoA9("WINZ26", relogio=lambda: agora[0])
    s.ligar("paper")

    for i in range(100):
        agora[0] = 1000.0 + i
        s.empurra_tick(agora[0], +1)
    comp, _ = s.agressao()
    assert 29 <= comp <= 32, f"janela de 30 s reteve {comp}"
