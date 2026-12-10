import os
import random
import sys
import pytest

pytestmark = pytest.mark.lento

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wbl_research.dominio_compat import a9 as a9_core  # noqa: E402
from wbl_research.zigzag_incremental import ZigzagIncremental  # noqa: E402

FILTRO = 50

def _igual(a, b, ctx=""):
    assert len(a) == len(b), f"{ctx}: tamanhos {len(a)} vs {len(b)}"
    for i, (x, y) in enumerate(zip(a, b)):
        assert x == y, f"{ctx}: pernada {i} difere: {x!r} vs {y!r}"

def _serie_dia():
    from wbl_research.dominio_compat import _raiz_do_repo
    caminho = os.path.join(_raiz_do_repo(), "core", "tests", "fixtures",
                           "mids_dia_completo.json")
    import json
    return json.load(open(caminho))["mids"]

def test_igualdade_exata_no_dia_real_em_cada_passo():
    mids = _serie_dia()[:3_000]
    cache = ZigzagIncremental(FILTRO)
    janela: list[float] = []
    for i, m in enumerate(mids):
        janela.append(m)
        got = cache.amostra(janela)
        esperado = a9_core.zigzag(janela, FILTRO)
        if got != esperado:
            _igual(esperado, got, f"no mid {i} (janela {len(janela)})")
    assert len(a9_core.zigzag(janela, FILTRO)) > 0, "a amostra não gerou pernada?"

def test_igualdade_em_lotes_de_varios_mids():
    mids = _serie_dia()[:20_000]
    cache = ZigzagIncremental(FILTRO)
    janela: list[float] = []
    for i in range(0, len(mids), 10):
        janela.extend(mids[i:i + 10])
        got = cache.amostra(janela)
        _igual(a9_core.zigzag(janela, FILTRO), got, f"lote terminando em {i}")

def test_igualdade_aceita_deque_com_maxlen():
    from collections import deque
    rng = random.Random(11)
    maxlen = 300
    dq = deque(maxlen=maxlen)
    cache = ZigzagIncremental(FILTRO)
    preco = 172_000.0
    for i in range(2_000):
        preco += rng.choice([-5, -10, 5, 10, 15, -15, 0])
        dq.append(preco)
        _igual(a9_core.zigzag(list(dq), FILTRO), cache.amostra(dq),
               f"após {i} valores (janela {len(dq)})")

def test_igualdade_em_aleatorios_com_muitas_reversoes():
    rng = random.Random(3)
    for _ in range(20):
        n = rng.randint(3, 400)
        vals = []
        p = 1000.0
        for _ in range(n):
            p += rng.uniform(-120, 120)
            vals.append(round(p, 1))
        cache = ZigzagIncremental(FILTRO)
        janela: list[float] = []
        for v in vals:
            janela.append(v)
            _igual(a9_core.zigzag(janela, FILTRO), cache.amostra(janela),
                   f"aleatório n={n}")

def test_series_curtas_e_degeneradas():
    for vals in ([], [1.0], [1.0, 2.0], [1.0, 1.0, 1.0], [5.0, 3.0, 7.0]):
        cache = ZigzagIncremental(FILTRO)
        _igual(a9_core.zigzag(list(vals), FILTRO), cache.amostra(vals),
               f"série {vals}")

def test_zero_e_negativos():
    vals = [0.0, -10.0, -60.0, -20.0, -70.0, -5.0, 10.0]
    cache = ZigzagIncremental(FILTRO)
    janela: list[float] = []
    for v in vals:
        janela.append(v)
        _igual(a9_core.zigzag(janela, FILTRO), cache.amostra(janela), "negativos")

def test_limiar_diferente_tambem_equivale():
    rng = random.Random(9)
    vals = [172_000.0]
    for _ in range(600):
        vals.append(vals[-1] + rng.uniform(-80, 80))
    for limiar in (10, 25, 50, 120, 400):
        cache = ZigzagIncremental(limiar)
        janela: list[float] = []
        for v in vals:
            janela.append(v)
            _igual(a9_core.zigzag(janela, limiar), cache.amostra(janela),
                   f"limiar={limiar}")

def test_incremental_e_de_fato_mais_rapido():
    import time
    mids = _serie_dia()[:2_000]
    t0 = time.perf_counter()
    for i in range(len(mids)):
        a9_core.zigzag(mids[:i + 1], FILTRO)
    lento = time.perf_counter() - t0

    cache = ZigzagIncremental(FILTRO)
    janela: list[float] = []
    t0 = time.perf_counter()
    for m in mids:
        janela.append(m)
        cache.amostra(janela)
    rapido = time.perf_counter() - t0

    assert rapido < lento / 10, (
        f"incremental {rapido:.2f}s vs original {lento:.2f}s — "
        "menos de 10x não justifica o risco")
