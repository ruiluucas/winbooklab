"""Equivalência numérica: incremental vs. varredura completa.

GATE DE FIDELIDADE (23/11/2026)
    `_recalcula` custava ~156 ms por chamada sobre os 150.379 mids do dia e
    o motor roda a 10 Hz (orçamento de 100 ms) — estourava sempre.

    A otimização só é aceitável se produzir EXATAMENTE o mesmo resultado:
    o A9 foi validado sobre o zigzag com defeito congelado, e "consertar"
    muda o histórico de pernadas em silêncio.

    Aqui a prova é por comparação direta: para cada caso, a versão
    incremental e a função pura original têm de dar a mesma lista.

O QUE ESTES TESTES NÃO COBREM
    Janela deslizante (`mids_dia` no teto de 200.000). Nesse caso o
    acumulador incremental continua somando mids que saíram da janela, e o
    resultado DIVERGE da varredura. Está documentado em
    `SessaoA9._recalc_incremental_valido` e no teste
    `test_janela_cheia_usa_varredura`.
"""
from __future__ import annotations

import os
import random
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio import a9  # noqa: E402
from winbookcore.dominio.a9_incremental import (  # noqa: E402
    DesvioIncremental, ZigZagIncremental, ZonasIncrementais,
)


def _serra(n: int, passo: int = 5, seed: int = 7) -> list[float]:
    """Preço oscilando — gera pernadas de verdade."""
    rng = random.Random(seed)
    v = 170_000.0
    out = []
    for _ in range(n):
        v += rng.choice([-passo, passo, 0, passo * 2, -passo * 2])
        out.append(v)
    return out


def _tendencia(n: int, passo: float = 2.5) -> list[float]:
    return [170_000 + i * passo for i in range(n)]


@pytest.mark.parametrize("mids", [
    _serra(500),
    _serra(5_000),
    _tendencia(2_000),
    [170_000.0] * 300,                      # parado: nenhuma pernada
    [170_000, 170_100, 170_000],            # V puro
    [170_000, 169_900, 170_000],            # Λ puro
])
def test_zigzag_incremental_identico(mids):
    """A máquina de estados alimentada aos poucos = varredura do começo."""
    z = ZigZagIncremental(a9.FILTRO_ZIG)
    for m in mids:
        z.add(m)
    assert z.pernadas() == a9.zigzag(mids, a9.FILTRO_ZIG)


def test_zigzag_incremental_identico_em_dado_real_sintetico():
    """10 mil mids com ruído: comparação completa, não só o tamanho."""
    mids = _serra(10_000, passo=5, seed=42)
    z = ZigZagIncremental(a9.FILTRO_ZIG)
    for m in mids:
        z.add(m)
    assert z.pernadas() == a9.zigzag(mids, a9.FILTRO_ZIG)


@pytest.mark.parametrize("mids", [
    _serra(500),
    _serra(3_000),
    _tendencia(1_000),
    [170_000.0] * 100,
])
def test_zonas_incremental_identico(mids):
    """Histograma alimentado aos poucos = contagem sobre a lista inteira."""
    zn = ZonasIncrementais()
    for m in mids:
        zn.add(m)
    assert zn.zonas() == a9.zonas_de(mids)


def test_zonas_incremental_preserva_ordem_e_largura():
    """Zonas são listas [min, max] ordenadas, com gap > 2 ticks separando."""
    zn = ZonasIncrementais()
    for m in _serra(4_000, seed=11):
        zn.add(m)
    zs = zn.zonas()
    for lo, hi in zs:
        assert lo <= hi
        assert hi - lo >= a9.TICK * 2
    assert zs == a9.zonas_de(_serra(4_000, seed=11))


def test_desvio_incremental_igual_a_varredura():
    """Igual a `sessao._desvio`: variância AMOSTRAL (n-1) e 1 decimal.

    O teste antigo comparava com a variância POPULACIONAL (n) e sem
    arredondar — ou seja, cravava a definição errada. Era ele que divergia
    de `_desvio`, não o acumulador. Ver auditoria de 01/12/2026 e o teste de
    equivalência ponta a ponta em `research/testes/test_a9_equivalencia.py`.
    """
    mids = _serra(20_000, seed=3)
    d = DesvioIncremental()
    for m in mids:
        d.add(m)

    n = len(mids)
    media = sum(mids) / n
    var = sum((x - media) ** 2 for x in mids) / (n - 1)
    assert d.sigma() == round(var ** 0.5, 1)


def test_desvio_com_poucos_pontos_nao_quebra():
    d = DesvioIncremental()
    assert d.sigma() == 0.0
    d.add(170_000.0)
    assert d.sigma() == 0.0
    d.add(170_010.0)
    # Variância AMOSTRAL: sqrt(50) = 7,07 -> 7,1. Com a populacional seria 5,0
    # — que era o valor cravado pelo teste antigo (auditoria 01/12/2026).
    assert d.sigma() == 7.1


def test_percentis_nao_mudam():
    """O que o A9 consome: p60 e p30 das pernadas."""
    mids = _serra(8_000, seed=5)
    z = ZigZagIncremental(a9.FILTRO_ZIG)
    for m in mids:
        z.add(m)
    inc = z.pernadas()
    ref = a9.zigzag(mids, a9.FILTRO_ZIG)

    assert a9.pct(inc, a9.ALVO_PCT) == a9.pct(ref, a9.ALVO_PCT)
    assert a9.pct(inc, a9.STOP_PCT) == a9.pct(ref, a9.STOP_PCT)


def test_incremental_custa_o_do_mid_novo_nao_o_dia():
    """Regressão de performance: alimentar 100 mil mids não pode re-varrer.

    POR QUE COMPARA COM UMA BASELINE, E NÃO COM UM LIMITE EM SEGUNDOS
        A versão anterior media tempo de parede e exigia `< 2.0 s`. Medido:
        o laço leva **0,10 s** — margem de 20×. Parecia folgado.

        Não era. Rodando 4 suítes do projeto em paralelo (o `pytest.ini` passa
        `-n auto`, e na máquina há outras coisas acontecendo), este teste
        FALHA. O código não regrediu: a máquina ficou 20× mais lenta por
        contenção de CPU. Um teste de parede mede a MÁQUINA, não o algoritmo.

        Agora o cronômetro é de uma carga de referência conhecida (somar um
        array de 100 mil floats em Python puro), medida no mesmo instante. O
        que se compara é a RAZÃO entre os dois — que não depende de CPU livre.

    O QUE ISSO AINDA PEGA
        A regressão que motivou o teste: re-varrer o dia a cada mid. Com
        `ZigZag`/`Zonas` refeitos do zero, 100 mil mids viram O(n²) e a razão
        sobe para milhares, não para dezenas. A razão medida em máquina livre
        é ~20x; o teto de 60x deixa margem para 3x de degradação de máquina e
        ainda recusa qualquer recálculo quadrático.
    """
    import time

    mids = _serra(100_000, seed=9)

    # Carga de referência: MESMO TIPO de trabalho que o alvo (laço Python puro
    # sobre os mesmos 100 mil floats, com comparação e acumulação). Não usar
    # `sum()` do builtin — medido: ele é ~5x mais rápido que um laço Python e
    # faria a razão parecer 100x, estourando o teto com o código correto.
    def _carga_de_referencia() -> None:
        acc = 0.0
        prev = 0.0
        for m in mids:
            if m > prev:
                acc += m - prev
            prev = m

    t0 = time.perf_counter()
    _carga_de_referencia()
    dt_ref = time.perf_counter() - t0

    z = ZigZagIncremental(a9.FILTRO_ZIG)
    zn = ZonasIncrementais()
    d = DesvioIncremental()

    t0 = time.perf_counter()
    for m in mids:
        z.add(m)
        zn.add(m)
        d.add(m)
    dt = time.perf_counter() - t0

    # `dt_ref` pode ser minúsculo; o piso evita divisão por ~0 em máquina
    # rápida e mantém a razão comparável.
    razao = dt / max(dt_ref, 1e-6)

    assert razao < 60, (
        f"100 mil mids custaram {razao:.0f}x a carga de referência "
        f"({dt:.3f}s vs {dt_ref:.4f}s) — deixou de ser O(1). Medido em "
        f"máquina livre: ~20x.")

