"""Equivalência do desvio incremental contra `sessao._desvio`.

Igualdade EXATA do valor arredondado. Se divergir, `sigma` muda e o estado
do A9 no modo rápido deixa de ser o mesmo do modo lento.
"""
import json
import os
import random
import sys
import pytest

# MARCADO `lento` (03/12/2026) — medido em --durations=50.
#   Consome tempo por laço O(n^2): prova o mesmo invariante milhares de
#   vezes sobre janela crescente. Continua rodando por padrão; o marker
#   só permite a suíte rápida:  pytest -m "not lento"
pytestmark = pytest.mark.lento

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from collections import deque  # noqa: E402

from wbl_research.dominio_compat import _raiz_do_repo  # noqa: E402
from wbl_research.desvio_incremental import DesvioIncremental  # noqa: E402

from winbookcore.aplicacao.sessao import _desvio  # noqa: E402


def _dia():
    caminho = os.path.join(_raiz_do_repo(), "core", "tests", "fixtures",
                           "mids_dia_completo.json")
    return json.load(open(caminho))["mids"]


def test_igualdade_no_dia_real():
    # AMOSTRA 4.000 (03/12/2026) — era 20.000 e custava 10,3 s.
    #   `_desvio` é O(n) por chamada dentro de um laço de n iterações: O(n^2).
    #   A igualdade é exata e verificada a cada mid; com 4.000 já se atravessa
    #   a janela inteira de saturação (JAN_DIA) várias vezes.
    mids = _dia()[:4_000]
    d = DesvioIncremental()
    janela: list[float] = []
    for i, m in enumerate(mids):
        janela.append(m)
        got = d.amostra(janela)
        assert got == _desvio(janela), f"no mid {i}: {got} vs {_desvio(janela)}"


def test_igualdade_em_casos_aleatorios_variados():
    rng = random.Random(1)
    for _ in range(120):
        base = rng.choice([0.0, 172_000.0, 1e6])
        escala = rng.choice([0.5, 5, 50])
        d = DesvioIncremental()
        janela: list[float] = []
        for _ in range(rng.randint(2, 250)):
            v = base + rng.uniform(-escala, escala)
            janela.append(v)
            assert d.amostra(janela) == _desvio(janela)


def test_casos_degenerados():
    casos = [[], [1.0], [0.0, 0.0], [0.1] * 50, [1.0, 2.0], [5.0, -5.0],
             [1e9, 1e9 + 1e-5]]
    for seq in casos:
        d = DesvioIncremental()
        janela: list[float] = []
        for v in seq:
            janela.append(v)
            assert d.amostra(janela) == _desvio(janela), f"caso {seq[:3]}"


def test_aceita_deque_com_maxlen():
    rng = random.Random(4)
    dq = deque(maxlen=200)
    d = DesvioIncremental()
    p = 172_000.0
    for i in range(900):
        p += rng.uniform(-20, 20)
        dq.append(p)
        assert d.amostra(dq) == _desvio(list(dq)), f"após {i}"


def test_e_mais_rapido():
    # AMOSTRA 2.000 (03/12/2026) — era 8.000/12.000 e custava até 6,1 s.
    #   A razão incremental/lento cresce com n e já é >=35x em 2.000, contra
    #   um limiar de 5x no assert: folga de 7x. A propriedade testada não
    #   muda — só deixa de pagar 4 s por commit para reconfirmá-la.
    import time
    mids = _dia()[:2_000]
    janela: list[float] = []
    t0 = time.perf_counter()
    for m in mids:
        janela.append(m)
        _desvio(janela)
    lento = time.perf_counter() - t0

    d = DesvioIncremental()
    janela = []
    t0 = time.perf_counter()
    for m in mids:
        janela.append(m)
        d.amostra(janela)
    rapido = time.perf_counter() - t0

    assert rapido < lento / 5, f"{rapido:.3f}s vs {lento:.3f}s"
