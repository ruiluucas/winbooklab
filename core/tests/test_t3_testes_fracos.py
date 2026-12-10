from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

TESTS = CORE / "tests"

def test_t3_ciclo_percentis_nao_redefine_a_producao():
    fonte = (TESTS / "test_ciclo_percentis.py").read_text()
    arvore = ast.parse(fonte)

    redefinicoes = [
        n.name for n in ast.walk(arvore)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name == "_ciclo_percentil"
    ]

    assert not redefinicoes, (
        "`test_ciclo_percentis.py` redefine `_ciclo_percentil` — o teste "
        "mede a cópia, não a produção. Se o cálculo real mudar, a suíte "
        "continua verde (achado T3).")

def test_t3_ciclo_percentis_usa_a_aplicacao_de_verdade():
    fonte = (TESTS / "test_ciclo_percentis.py").read_text()

    assert "from winbookcore" in fonte or "import winbookcore" in fonte, (
        "o teste não importa nada do pacote: mede só código local")

def test_t3_percentil_da_producao_responde_por_quantil():
    from winbookcore.infra.wiring import Aplicacao

    app = Aplicacao.__new__(Aplicacao)
    import collections
    import threading
    app._ciclos_ms = collections.deque([1.0, 2.0, 3.0, 4.0, 100.0],
                                       maxlen=300)
    app._lock_ciclos = threading.Lock()

    p50 = app._ciclo_percentil(0.50)
    p100 = app._ciclo_percentil(1.00)

    assert p50 is not None and 1.0 <= p50 <= 4.0, (
        f"p50={p50} fora do esperado para [1,2,3,4,100]")
    assert p100 == 100.0, f"p100={p100}, esperado o máximo"
    assert p50 < p100, "o percentil não distingue típico de cauda"

def test_t3_sem_amostra_e_none_nao_zero():
    from winbookcore.infra.wiring import Aplicacao

    app = Aplicacao.__new__(Aplicacao)
    import collections
    import threading
    app._ciclos_ms = collections.deque(maxlen=300)
    app._lock_ciclos = threading.Lock()

    assert app._ciclo_percentil(0.50) is None, (
        "sem amostra devolveu um número; `None` é 'não sei'")

def test_t3_arquitetura_nao_tem_return_silencioso():
    fonte = (TESTS / "test_arquitetura.py").read_text()
    arvore = ast.parse(fonte)

    mudos = []
    for fn in ast.walk(arvore):
        if not isinstance(fn, ast.FunctionDef):
            continue
        for n in ast.walk(fn):
            if not isinstance(n, ast.Raise):
                continue
        corpo = fn.body
        for node in corpo:
            if not isinstance(node, ast.If):
                continue
            tem_return = any(isinstance(x, ast.Return) for x in node.body)
            tem_assert = any(isinstance(x, ast.Assert) for x in node.body)
            tem_skip = "skip" in ast.dump(node)
            if tem_return and not (tem_assert or tem_skip):
                mudos.append(f"{fn.name} (linha {node.lineno})")

    assert not mudos, (
        "testes que retornam em silêncio quando o alvo é condicional — "
        "passam sem verificar nada:\n  " + "\n  ".join(mudos))

def test_t3_arquitetura_legado_ausente_e_verificado_nao_ignorado():
    from winbookcore import banco, servidor_ws
    legados = CORE / "python/winbookcore"

    for nome in ("coletor.py",):
        caminho = legados / nome
        if caminho.exists():
            texto = caminho.read_text()
            assert len(texto.splitlines()) < 60, (
                f"{nome} voltou a ter implementação ({len(texto.splitlines())} "
                "linhas): a segunda cópia de ThreadBook/ThreadTick pode estar "
                "de volta")
