from __future__ import annotations

import os
import re
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
MT5 = CORE / "python/winbookcore/adaptadores/mt5.py"

sys.path.insert(0, str(CORE / "python"))

INTERVALO_POLL_S = 0.05
RAJADA_MAXIMA_S = 2_318

def _const(nome: str) -> float:
    from winbookcore.adaptadores import mt5
    return getattr(mt5, nome)

def test_o_teto_cobre_a_rajada_POR_POLL_nao_por_segundo():
    teto = _const("COUNT_TICKS")
    necessario = RAJADA_MAXIMA_S * INTERVALO_POLL_S

    assert teto >= necessario, (
        f"COUNT_TICKS={teto} não cobre {necessario:.0f} ticks do pior poll "
        "(rajada × intervalo). O lote cortaria no meio da rajada.")

    folga = teto / necessario
    assert folga >= 3, (
        f"folga de {folga:.1f}x é apertada; o desenho original tinha 5x "
        f"({teto}/{necessario:.0f}). Rever antes de reduzir.")

def test_o_teto_nao_foi_para_2000():
    teto = _const("COUNT_TICKS")

    assert teto < 2_000, (
        f"COUNT_TICKS={teto}. O valor 2.000 JÁ FOI TESTADO e derrubou a "
        "captura: 2.000 × 20 Hz = 40.000 linhas/s atravessando RPyC, ciclo "
        "de 60 s, watchdog disparando, ponte travada. Ver o comentário em "
        "adaptadores/mt5.py antes de subir de novo.")

def test_o_alarme_acompanha_o_teto():
    assert _const("SATURACAO_LOTE") == _const("COUNT_TICKS"), (
        "SATURACAO_LOTE != COUNT_TICKS: o alarme dispara no valor errado")

def test_o_contador_de_saturacao_continua():
    fonte = MT5.read_text()
    assert re.search(r"self\.lotes_saturados\s*=", fonte), (
        "`self.lotes_saturados` não é inicializado")
    assert re.search(r"self\.lotes_saturados\s*\+=", fonte), (
        "`self.lotes_saturados` nunca incrementa: conta zero para sempre e a "
        "saturação volta a ser invisível")

def test_o_15_por_cento_era_com_lote_de_150_nao_600():
    fonte = MT5.read_text()
    i = fonte.find("SATURAÇÃO DETECTADA")
    trecho = fonte[i:i + 900] if i > 0 else fonte

    if "15,3%" in trecho or "15.3%" in trecho:
        assert "150" in trecho, (
            "o comentário cita 15,3% de perda sem dizer que era com lote de "
            "150 — lido isolado, parece a taxa do lote de 600")
