"""A ordem dos 8 campos da tupla de tick, ponta a ponta.

BUG QUE ESTE ARQUIVO COBRE (23/11/2026 — 3 dias de coleta perdidos)
    `_normaliza_linha` REORDENAVA a tupla da ponte:

        ponte/MT5 : (time, bid, ask, last, volume, time_msc, flags, volume_real)
        saída dela: (time, bid, ask, last, volume, volume_real, time_msc, flags)

    Mas o `CursorFita` lê `I_MS = 5`, que na ordem canônica é `time_msc`.
    Resultado: o cursor guardava `volume_real` (24.0) como se fosse
    `time_msc`. Como `desde()` deriva de `ultimo_time_s`, ele NUNCA avançava —
    pedia sempre a mesma janela. A thread capturava os primeiros ~200
    negócios e PARAVA, sem exceção, sem log, sem morrer. O `n_tick` congelava
    e o book seguia: exatamente o sintoma que parecia "captura funcionando".

    Os testes do `CursorFita` passavam porque montavam a tupla na ordem
    canônica — nenhum exercitava o caminho real (ponte → normaliza → cursor).

REGRA QUE ESTE ARQUIVO FIXA
    Uma ordem só, em todo o caminho:
        (time, bid, ask, last, volume, time_msc, flags, volume_real)
    Se alguém reordenar de novo, estes testes quebram.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.adaptadores.mt5 import _normaliza_linha  # noqa: E402
from winbookcore.dominio.cursor_fita import (  # noqa: E402
    I_ASK, I_BID, I_FLAGS, I_LAST, I_MS, I_TIME, I_VOL, I_VOL_REAL, CursorFita,
)

# Tupla exatamente como sai de `bridge/_converte_ticks` / `_CONV_FONTE`.
PONTE = (1_763_600_000, 170_000.0, 170_005.0, 170_005.0,
         7.0, 1_763_600_000_123, 56, 7.0)


def test_normaliza_preserva_ordem_canonica():
    """Não reordenar: os 8 campos têm de sair na mesma posição que entraram."""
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
    """O índice que o cursor usa tem de ler o campo com o mesmo nome."""
    out = _normaliza_linha(PONTE)
    esperado = {
        "time": PONTE[0], "bid": PONTE[1], "ask": PONTE[2], "last": PONTE[3],
        "volume": PONTE[4], "time_msc": PONTE[5], "flags": PONTE[6],
        "volume_real": PONTE[7],
    }[nome]
    assert float(out[idx]) == float(esperado), (
        f"I_{nome.upper()} = {idx} aponta para {out[idx]}, esperado {esperado}")


def test_cursor_avanca_o_ponto_de_referencia():
    """O bug: `ultimo_msc` recebia volume_real e `desde()` nunca andava.

    Com a ordem correta, dois lotes consecutivos fazem o cursor avançar — e a
    segunda chamada a `desde()` é posterior à primeira.
    """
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
    """A thread travava após ~200 negócios. Aqui: 300 lotes, todos aceitos."""
    cur = CursorFita(fallback_s=1_763_600_000)
    total = 0
    for i in range(300):
        msc = 1_763_600_001_000 + i * 7
        # o relógio do servidor avança junto (a thread atualiza a cada poll)
        cur.agora_s = 1_763_600_001 + (i * 7) // 1000
        lote = [_normaliza_linha((1_763_600_001, 170_000, 170_005, 170_005,
                                  2.0, msc, 56, 2.0))]
        total += len(cur.novos(lote))
    assert total == 300, f"parou em {total} de 300 — sintoma do congelamento"
    assert cur.desde() == cur.agora_s - 3, "janela acompanha o relógio, não o negócio"


def test_volume_e_time_msc_nao_se_confundem():
    """Volume 24 virando time_msc foi o defeito exato. Grande e pequeno juntos."""
    linha = _normaliza_linha((1_763_600_000, 1.0, 2.0, 2.0,
                              24.0, 1_700_000_000_999, 56, 24.0))
    assert linha[I_MS] == 1_700_000_000_999
    assert linha[I_VOL_REAL] == 24.0
    assert linha[I_MS] > linha[I_VOL_REAL]


def test_tick_de_linha_le_a_mesma_ordem():
    """A ponta de saída (tupla → Tick) tem de concordar com a ordem canônica."""
    from winbookcore.adaptadores.mt5 import FonteMT5

    linha = _normaliza_linha(PONTE)
    # `tick_de_linha` não usa a conexão: dá para chamar num objeto sem abrir.
    f = FonteMT5.__new__(FonteMT5)
    f.simbolo = "WINZ26"
    f.ultimo_rtt_ns = 0
    t = f.tick_de_linha(linha)
    assert t.time_msc == PONTE[5]
    assert t.last == PONTE[3]
    assert t.volume == PONTE[7]  # volume_real vence o volume bruto
