"""Paridade JS x Python sobre o dia real.

O contrato do porte e: mesma serie de mids -> mesmas pernadas, mesmas zonas,
mesmo alvo/stop. Este script calcula as tres coisas nos DOIS lados e compara.

    cd core && python -m pytest tests/test_paridade_js.py -q

Por que vale: o A9 foi validado com o codigo JS. Se o Python divergir em um
ponto, todo o historico de resultados das hipoteses deixa de valer para o core.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "python"))

from winbookcore.estrategia import (  # noqa: E402
    ALVO_PCT, FILTRO_ZIG, STOP_PCT, pct, zigzag, zonas_de,
)

JS = os.path.join(
    AQUI, "..", "..", "research", "referencia", "win-book-lab", "app-lib", "estrategia.js")
JS = os.path.normpath(JS)
DIA = json.load(open(os.path.join(AQUI, "fixtures", "mids_dia_completo.json")))


pytestmark = pytest.mark.skipif(
    not (shutil.which("node") and os.path.exists(JS)),
    reason="node ou estrategia.js ausente")


def _js(mids, limiar):
    programa = f"""
const {{zigzag, zonasDe, pct}} = require({json.dumps(JS)});
const mids = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const amps = zigzag(mids, {limiar});
// zonasDe opera na janela curta (JAN_MEMORIA = 6000), como o Runner
const jan = mids.slice(-6000);
process.stdout.write(JSON.stringify({{
  amps, zonas: zonasDe(jan),
  p60: pct(amps, {ALVO_PCT}), p30: pct(amps, {STOP_PCT})
}}));
"""
    r = subprocess.run(["node", "-e", programa], input=json.dumps(mids),
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        pytest.fail(f"node falhou: {r.stderr[:500]}")
    return json.loads(r.stdout)


def test_paridade_pernadas_zonas_percentis_no_dia_inteiro():
    esperado = _js(DIA["mids"], FILTRO_ZIG)

    amps_py = zigzag(DIA["mids"], FILTRO_ZIG)
    zonas_py = zonas_de(DIA["mids"][-6000:])

    assert len(amps_py) == len(esperado["amps"]), (
        f"pernadas: py={len(amps_py)} js={len(esperado['amps'])}")
    assert [round(a, 6) for a in amps_py] == [round(a, 6) for a in esperado["amps"]]
    assert zonas_py == esperado["zonas"]
    assert round(pct(amps_py, ALVO_PCT), 6) == round(esperado["p60"], 6)
    assert round(pct(amps_py, STOP_PCT), 6) == round(esperado["p30"], 6)


def test_paridade_zonas_com_ruido_sintetico():
    """Varios desenhos de distribuicao: a paridade tem de valer em todos."""
    casos = {
        "uniforme": [172_000 + i * 5 for i in range(400)],
        "um_pico": [172_000] * 300 + [172_000 + i * 5 for i in range(100)],
        "dois_picos": ([172_300] * 120 + [172_400] * 120
                       + [172_000 + i * 5 for i in range(120)]),
        "faixa_larga": ([172_300 + i * 5 for i in range(40) for _ in range(10)]
                        + [170_000 + i * 5 for i in range(100)]),
    }
    for nome, mids in casos.items():
        esperado = _js(mids, FILTRO_ZIG)
        assert zonas_de(mids[-6000:]) == esperado["zonas"], f"zonas diferem em {nome}"
        assert zigzag(mids, FILTRO_ZIG) == esperado["amps"], f"pernadas diferem em {nome}"


def test_paridade_pct_em_varios_tamanhos():
    for n in (1, 2, 3, 7, 50, 999):
        amostra = [(i * 37) % 211 for i in range(n)]
        # compara direto via node em uma chamada so
        programa = f"""
const {{pct}} = require({json.dumps(JS)});
const a = JSON.parse(require('fs').readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify([0,10,30,50,60,90,100].map(p=>pct(a,p))));
"""
        r = subprocess.run(["node", "-e", programa], input=json.dumps(amostra),
                           capture_output=True, text=True, timeout=60)
        js = json.loads(r.stdout)
        py = [pct(amostra, p) for p in (0, 10, 30, 50, 60, 90, 100)]
        for a, b in zip(py, js):
            if a is None or b is None:
                assert a == b
            else:
                assert abs(a - b) < 1e-9, f"n={n}: py={a} js={b}"
