"""Configuracao comum dos testes do core.

Coloca `core/python` no sys.path para os testes importarem `winbookcore.*`
sem instalar pacote.

BARREIRA DE SESSÃO ABERTA NOS TESTES (FASE 0, 09/12/2026)
    O `Coletor` passou a criar `FiltroDeSessao()` por padrão, e o filtro
    correto descarta tudo fora do pregão — às 19:24 ele recusa 100% dos
    eventos. Isso é o comportamento CERTO em produção, mas faz 13 testes de
    coletor/shutdown falharem por um motivo que não é o deles: eles testam
    thread, parada e reconexão, não calendário.

    A política de sessão tem o seu próprio arquivo de teste
    (`test_calendario_sessao.py`, 11 casos) e o `FiltroDeSessao` tem o seu.
    Aqui só se evita que a hora do dia determine o resultado dos outros.

    A alternativa — congelar a data em cada um dos 13 — esconderia que o
    filtro está funcionando. Esta deixa explícito que ele foi aberto.
"""
import os
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(RAIZ, "python")
if PY not in sys.path:
    sys.path.insert(0, PY)


@pytest.fixture(autouse=True)
def _filtro_de_sessao_aberto(monkeypatch):
    """`FiltroDeSessao()` nasce aberto durante a suíte.

    Não desliga a barreira: troca o default. Quem testa a barreira
    (`test_calendario_sessao`, `test_filtro_sessao`) constrói o filtro
    explicitamente e continua vendo o comportamento real.
    """
    try:
        from winbookcore.adaptadores import filtro_sessao as F
    except ImportError:  # módulo ainda não existe em algum recorte
        return

    original = F.FiltroDeSessao

    class _SempreAberto(original):  # type: ignore[misc,valid-type]
        def __init__(self, *a, **kw):
            kw.setdefault("sempre_aceita", True)
            super().__init__(*a, **kw)

    monkeypatch.setattr(F, "FiltroDeSessao", _SempreAberto)
