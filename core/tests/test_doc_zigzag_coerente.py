from __future__ import annotations

import os
import re
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
RAIZ = CORE.parent
A9 = CORE / "python/winbookcore/dominio/a9.py"
AGENTS = RAIZ / "AGENTS.md"

sys.path.insert(0, str(CORE / "python"))

def _docstring_do_zigzag() -> str:
    fonte = A9.read_text()
    i = fonte.find("def zigzag(")
    assert i > 0, "`zigzag` sumiu"
    j = fonte.find('"""', i)
    k = fonte.find('"""', j + 3)
    return fonte[j:k]

def test_a_docstring_nao_manda_preservar_o_defeito():
    doc = _docstring_do_zigzag().lower()

    cabeca = doc.split("o que a documentação dizia")[0]

    afirma_preservar = (
        "inclusive um defeito" in cabeca
        or "mantém o defeito" in cabeca
        or "mantem o defeito" in cabeca
    )

    assert not afirma_preservar, (
        "a docstring de `zigzag` volta a afirmar que o defeito do JS está "
        "preservado. O código usa `tend = 1` (corrigido) e o teste de "
        "referência trava o número da versão corrigida. Documentação que "
        "manda o próximo leitor desfazer a correção é um defeito.")

def test_o_codigo_usa_direcao_explicita():
    fonte = A9.read_text()
    i = fonte.find("def zigzag(")
    corpo = fonte[i:i + 4000]

    assert re.search(r"^\s+tend = 1\s*$", corpo, re.M), (
        "`tend` deixou de começar em 1: o defeito do JS voltou")
    assert not re.search(r"^\s+tend = 0\s*$", corpo, re.M), (
        "`tend = 0` de volta — é o defeito do JS (duas seções por barra)")

def test_o_numero_de_referencia_e_da_versao_corrigida():
    ref = (CORE / "tests/test_referencia_a9.py").read_text()

    assert "340" in ref, (
        "a referência não trava 340: ou mudou de dia, ou foi ancorada no "
        "número errado")
    assert "245" not in ref, (
        "a referência passou a travar 245 — esse é o número COM o defeito, "
        "e travá-lo exige reintroduzi-lo")
