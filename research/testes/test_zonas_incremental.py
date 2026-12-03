"""Prova de equivalência das zonas incrementais contra `a9.zonas_de`.

Igualdade EXATA. Uma zona a mais ou a menos muda a decisão de entrada e o
A9 deixa de ser o A9.
"""
import json
import os
import random
import sys
from collections import deque
import pytest

# MARCADO `lento` (03/12/2026) — medido em --durations=50.
#   Consome tempo por laço O(n^2): prova o mesmo invariante milhares de
#   vezes sobre janela crescente. Continua rodando por padrão; o marker
#   só permite a suíte rápida:  pytest -m "not lento"
pytestmark = pytest.mark.lento

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wbl_research.dominio_compat import a9 as A  # noqa: E402
from wbl_research.dominio_compat import _raiz_do_repo  # noqa: E402
from wbl_research.zonas_incremental import ZonasIncrementais  # noqa: E402


def _dia():
    caminho = os.path.join(_raiz_do_repo(), "core", "tests", "fixtures",
                           "mids_dia_completo.json")
    return json.load(open(caminho))["mids"]


def _igual(esperado, obtido, ctx=""):
    assert esperado == obtido, f"{ctx}: {len(esperado)} zonas vs {len(obtido)}"


def test_igualdade_exata_no_dia_real():
    # AMOSTRA 3.000 (03/12/2026) — era 15.000 e custava 26,8 s.
    #   O teste chama `zonas_de` com a janela CRESCENDO: O(n^2). Custo
    #   medido de uma chamada com 15.000 pontos: 3,43 ms; projetado 26,0 s,
    #   medido 26,81 s.
    #
    #   POR QUE 3.000 NÃO PERDE COBERTURA: a igualdade é exata e verificada a
    #   CADA mid. O que muda com n é só quantos estados passa — e os pontos de
    #   transição (primeira zona, zona nova, zona fundida) já são cobertos por
    #   `test_igualdade_com_lotes` e `test_igualdade_aceita_deque_com_maxlen`.
    #   3.000 mids cobrem várias aberturas e fechamentos de zona.
    mids = _dia()[:3_000]
    cache = ZonasIncrementais()
    janela: list[float] = []
    for i, m in enumerate(mids):
        janela.append(m)
        got = cache.amostra(janela)
        if got != A.zonas_de(janela):
            _igual(A.zonas_de(janela), got, f"no mid {i}")


def test_igualdade_com_lotes():
    mids = _dia()[:12_000]
    cache = ZonasIncrementais()
    janela: list[float] = []
    for i in range(0, len(mids), 25):
        janela.extend(mids[i:i + 25])
        _igual(A.zonas_de(janela), cache.amostra(janela), f"lote {i}")


def test_igualdade_aceita_deque_com_maxlen():
    """Paridade do deque: quando satura, o cache tem de se corrigir."""
    rng = random.Random(5)
    dq: deque = deque(maxlen=400)
    cache = ZonasIncrementais()
    p = 172_000.0
    for i in range(1_500):
        p += rng.choice([-5, -10, 5, 10, 15, -15, 0])
        dq.append(p)
        _igual(A.zonas_de(list(dq)), cache.amostra(dq), f"após {i}")


def test_igualdade_em_aleatorios():
    rng = random.Random(13)
    for _ in range(30):
        vals, p = [], 1000.0
        for _ in range(rng.randint(1, 300)):
            p += rng.uniform(-100, 100)
            vals.append(round(p, 1))
        cache = ZonasIncrementais()
        janela: list[float] = []
        for v in vals:
            janela.append(v)
            _igual(A.zonas_de(janela), cache.amostra(janela), "aleatório")


def test_series_degeneradas():
    for vals in ([], [1.0], [1.0, 1.0], [5.0, 5.0, 5.0], [10.0, 20.0]):
        cache = ZonasIncrementais()
        _igual(A.zonas_de(list(vals)), cache.amostra(vals), f"série {vals}")


def test_e_mais_rapido():
    # AMOSTRA 2.000 (03/12/2026) — era 8.000 e custava 8,6 s por corrida.
    #   MEDIDO: a razão incremental/lento cresce com n e já é 35x em 2.000
    #   (13,8x em 500; 105x em 8.000). O limiar do assert é 5x, então 2.000
    #   passa com folga de 7x e custa 0,4 s em vez de 6,0 s.
    #   A propriedade testada — "o incremental é >=5x mais rápido" — não muda.
    import time
    mids = _dia()[:2_000]
    t0 = time.perf_counter()
    for i in range(len(mids)):
        A.zonas_de(mids[:i + 1])
    lento = time.perf_counter() - t0

    cache = ZonasIncrementais()
    janela: list[float] = []
    t0 = time.perf_counter()
    for m in mids:
        janela.append(m)
        cache.amostra(janela)
    rapido = time.perf_counter() - t0

    assert rapido < lento / 5, f"{rapido:.3f}s vs {lento:.3f}s"
