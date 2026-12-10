from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.adaptadores.mt5 import _normaliza_linha  # noqa: E402
from winbookcore.dominio.cursor_fita import (  # noqa: E402
    I_ASK, I_BID, I_FLAGS, I_LAST, I_MS, I_TIME, I_VOL, I_VOL_REAL, CursorFita,
)

PONTE = (1_763_600_000, 170_000.0, 170_005.0, 170_005.0,
         7.0, 1_763_600_000_123, 56, 7.0)

def test_normaliza_preserva_ordem_canonica():
    out = _normaliza_linha(PONTE)
    assert len(out) == 8
    for i, (a, b) in enumerate(zip(PONTE, out)):
        assert float(a) == float(b), f"campo {i} mudou de posição: {a} -> {b}"

@pytest.mark.parametrize("idx,nome", [
    (I_TIME, "time"), (I_BID, "bid"), (I_ASK, "ask"), (I_LAST, "last"),
    (I_VOL, "volume"), (I_MS, "time_msc"), (I_FLAGS, "flags"),
    (I_VOL_REAL, "volume_real"),
])
def test_cada_indice_do_cursor_aponta_para_o_campo_certo(idx, nome):
    out = _normaliza_linha(PONTE)
    esperado = {
        "time": PONTE[0], "bid": PONTE[1], "ask": PONTE[2], "last": PONTE[3],
        "volume": PONTE[4], "time_msc": PONTE[5], "flags": PONTE[6],
        "volume_real": PONTE[7],
    }[nome]
    assert float(out[idx]) == float(esperado), (
        f"I_{nome.upper()} = {idx} aponta para {out[idx]}, esperado {esperado}")

def test_cursor_avanca_o_ponto_de_referencia():
    cur = CursorFita(fallback_s=1_763_600_000)
    primeiro = cur.desde()
    lote = [
        _normaliza_linha((1_763_600_000, 170_000, 170_005, 170_000,
                          3.0, 1_763_600_000_100, 56, 3.0)),
        _normaliza_linha((1_763_600_001, 170_000, 170_005, 170_005,
                          5.0, 1_763_600_001_400, 56, 5.0)),
    ]
    aceitos = cur.novos(lote)
    assert len(aceitos) == 2
    assert cur.ultimo_msc == 1_763_600_001_400, (
        f"ultimo_msc={cur.ultimo_msc} — se for 3.0 ou 5.0 é o bug de reordenação")
    assert cur.desde() > primeiro, "o cursor TEM de avançar entre polls"

def test_cursor_nao_congela_depois_do_primeiro_lote():
    cur = CursorFita(fallback_s=1_763_600_000)
    total = 0
    for i in range(300):
        msc = 1_763_600_001_000 + i * 7
        cur.agora_s = 1_763_600_001 + (i * 7) // 1000
        lote = [_normaliza_linha((1_763_600_001, 170_000, 170_005, 170_005,
                                  2.0, msc, 56, 2.0))]
        total += len(cur.novos(lote))
    assert total == 300, f"parou em {total} de 300 — sintoma do congelamento"
    assert cur.desde() == cur.agora_s - 1, "janela acompanha o relógio, não o negócio"

def test_volume_e_time_msc_nao_se_confundem():
    linha = _normaliza_linha((1_763_600_000, 1.0, 2.0, 2.0,
                              24.0, 1_700_000_000_999, 56, 24.0))
    assert linha[I_MS] == 1_700_000_000_999
    assert linha[I_VOL_REAL] == 24.0
    assert linha[I_MS] > linha[I_VOL_REAL]

def test_tick_de_linha_le_a_mesma_ordem():
    from winbookcore.adaptadores.mt5 import FonteMT5

    linha = _normaliza_linha(PONTE)
    f = FonteMT5.__new__(FonteMT5)
    f.simbolo = "WINZ26"
    f.ultimo_rtt_ns = 0
    t = f.tick_de_linha(linha)
    assert t.time_msc == PONTE[5]
    assert t.last == PONTE[3]
    assert t.volume == PONTE[7]
