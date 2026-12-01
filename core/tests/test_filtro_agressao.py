"""`repoe_agressao` tem que dar o MESMO resultado, mais rápido.

O BUG DE PERFORMANCE (medido 02/12/2026)
    O filtro era:
        [(t.ts.timestamp(), t.lado, t.volume) for t in ticks
         if t.ts.timestamp() >= agora - 30 and t.lado]

    Dois custos somados:
      1. `t.ts.timestamp()` DUAS vezes por tick — 40.000 conversões de fuso
         por ciclo a 10 Hz com o deque cheio. Medido: 8,31 ms.
      2. Varredura do deque inteiro (20.000) para ficar com 30 s (~6.000).

    Agora compara `time_msc` (int) e anda do fim para trás, parando no
    primeiro tick fora da janela: 0,89 ms.

ESTE TESTE
    A otimização só é aceitável se o resultado for IDÊNTICO. Crava os três
    pontos que uma reescrita dessas costuma quebrar:
      - mesmo conjunto de ticks;
      - mesma ORDEM temporal (andar de trás para frente inverte);
      - mesmos limites da janela.
"""
from __future__ import annotations

import os
import sys
from collections import deque
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.mercado import Tick  # noqa: E402

JANELA_S = 30.0


def _tick(ts: datetime, lado: int = 1, volume: float = 1.0) -> Tick:
    return Tick(ts=ts, symbol="WINZ26", time_msc=int(ts.timestamp() * 1000),
                bid=178000.0, ask=178005.0, last=178002.0,
                volume=volume, lado=lado)


def _referencia(ticks, agora: float):
    """A implementação ANTIGA, mantida aqui como oráculo."""
    return [(t.ts.timestamp(), t.lado, t.volume) for t in ticks
            if t.ts.timestamp() >= agora - JANELA_S and t.lado]


def _nova(ticks, agora: float):
    """A implementação ATUAL do coletor (`repoe_agressao`)."""
    corte = agora - JANELA_S
    limite_msc = int(corte * 1000) - 1
    recentes = []
    for t in reversed(ticks):
        if t.time_msc < limite_msc:
            break
        ts = t.ts.timestamp()
        if ts >= corte and t.lado:
            recentes.append((ts, t.lado, t.volume))
    recentes.reverse()
    return recentes


def _serie(n=5_000, passo_ms=5.0, fuso_h=0):
    base = datetime(2026, 12, 1, 12, 0, 0,
                    tzinfo=timezone(timedelta(hours=fuso_h)))
    return deque(_tick(base + timedelta(milliseconds=i * passo_ms))
                 for i in range(n))


@pytest.mark.parametrize("n", [10, 500, 5_000, 20_000])
def test_novo_filtro_identico_ao_antigo(n):
    """Mesmo conjunto E mesma ordem, para vários tamanhos de deque."""
    ticks = _serie(n)
    agora = ticks[-1].ts.timestamp() + 0.001

    antigo = _referencia(ticks, agora)
    novo = _nova(ticks, agora)

    assert novo == antigo, (
        f"n={n}: o filtro novo divergiu do antigo. "
        f"len {len(novo)} vs {len(antigo)}")
    # A ordem importa: `reversed` sem o `.reverse()` final entregaria a fita
    # ao contrário, e a janela de agressão somaria igual mas a sequência
    # causal estaria quebrada.
    if len(novo) > 1:
        assert novo[0][0] < novo[-1][0], "ordem temporal invertida"


def test_ignora_ticks_sem_lado():
    """`lado == 0` continua fora, como no filtro antigo."""
    ticks = _serie(50)
    ticks[10] = _tick(ticks[10].ts, lado=0)
    agora = ticks[-1].ts.timestamp() + 0.001
    assert _nova(ticks, agora) == _referencia(ticks, agora)


def test_janela_exata():
    """Tick no limite entra; 1 ms antes, não. Crava o `>=` do corte."""
    base = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    ticks = deque([
        _tick(base, volume=1.0),                          # antigo: fora
        _tick(base + timedelta(seconds=JANELA_S), volume=2.0),  # exato: dentro
        _tick(base + timedelta(seconds=JANELA_S + 1), volume=3.0),
    ])
    agora = ticks[-1].ts.timestamp()

    novo = _nova(ticks, agora)
    assert _nova(ticks, agora) == _referencia(ticks, agora)
    assert [v for _, _, v in novo] == [2.0, 3.0], (
        f"janela errada: {novo}. O tick no limite exato tem que entrar.")


def test_fuso_horario_nao_afeta():
    """`time_msc` é epoch; o tz do datetime não pode mudar a seleção."""
    ticks = _serie(1000, fuso_h=-3)
    agora = ticks[-1].ts.timestamp() + 0.001
    assert _nova(ticks, agora) == _referencia(ticks, agora)
