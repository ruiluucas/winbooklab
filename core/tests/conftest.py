import os
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(RAIZ, "python")
if PY not in sys.path:
    sys.path.insert(0, PY)

@pytest.fixture(autouse=True)
def _filtro_de_sessao_aberto(monkeypatch):
    try:
        from winbookcore.adaptadores import filtro_sessao as F
    except ImportError:
        return

    original = F.FiltroDeSessao

    class _SempreAberto(original):  # type: ignore[misc,valid-type]
        def __init__(self, *a, **kw):
            kw.setdefault("sempre_aceita", True)
            super().__init__(*a, **kw)

    monkeypatch.setattr(F, "FiltroDeSessao", _SempreAberto)
