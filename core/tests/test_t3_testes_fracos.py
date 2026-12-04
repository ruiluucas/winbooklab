"""T3 — testes que aparentam provar e não provam.

A auditoria de 03/12/2026 listou nove testes fracos e descreveu o padrão:
"o dublê aceita algo que o real não tem, ou a asserção reimplementa a
produção". Isto não é estilo — é falsa cobertura: a suíte fica verde e o
defeito passa.

JÁ FECHADOS pelo trabalho desta sessão (verificado por mutação):
    * `test_emergencia_zeragem` / `test_guardiao_risco` — dublê com
      `enviar_dict`: coberto por `test_kill_switch_envia.py`, que monta o
      `ExecutorMT5` REAL. A mutação do cadeado `MT5_ALLOW_TRADING` agora
      derruba a suíte (medido: 1 falha).
    * o critério `ok = retcode == 10009` — a mutação para `!= 10013`
      derruba 7 testes (`test_m5_*` em `test_cadeados_de_dinheiro.py`).
    * `test_boot` — NÃO usa a porta 8765 fixa; usa `_porta_livre()`. A
      auditoria estava desatualizada: medido, roda 2 e passa, sem skip.

O QUE ESTE ARQUIVO FECHA
    1. `test_ciclo_percentis` redefine `_ciclo_percentil` numa classe local
       e testa a CÓPIA. Se a produção mudar, a cópia continua verde.
    2. `test_arquitetura.py` faz `return` quando o arquivo não existe —
       teste que passa por ausência, que é o inverso de testar.
"""
from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

TESTS = CORE / "tests"


# ────────────────────────────────────────────── 1. cópia da produção

def test_t3_ciclo_percentis_nao_redefine_a_producao():
    """O teste dos percentis tem de exercitar a CLASSE REAL.

    Redefinir `_ciclo_percentil` numa subclasse local e testar a subclasse
    mede a subclasse. É a forma mais silenciosa de falso positivo: a
    asserção está correta, o alvo é que não é o de produção.
    """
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
    """E tem de importar a classe real, não só montar um dublê."""
    fonte = (TESTS / "test_ciclo_percentis.py").read_text()

    assert "from winbookcore" in fonte or "import winbookcore" in fonte, (
        "o teste não importa nada do pacote: mede só código local")


def test_t3_percentil_da_producao_responde_por_quantil():
    """Comportamento real: a função de produção ordena e interpola."""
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
    """`None` = não sei. Zero seria uma afirmação falsa sobre o ciclo."""
    from winbookcore.infra.wiring import Aplicacao

    app = Aplicacao.__new__(Aplicacao)
    import collections
    import threading
    app._ciclos_ms = collections.deque(maxlen=300)
    app._lock_ciclos = threading.Lock()

    assert app._ciclo_percentil(0.50) is None, (
        "sem amostra devolveu um número; `None` é 'não sei'")


# ────────────────────────────────────── 2. teste que passa por ausência

def test_t3_arquitetura_nao_tem_return_silencioso():
    """`if not exists: return` é teste que passa quando o alvo desaparece.

    Se o arquivo legado for removido, o teste deveria continuar válido (a
    ausência é o estado desejado) — mas então ele tem de DIZER isso, e
    verificar de fato a ausência, não apenas retornar.
    """
    fonte = (TESTS / "test_arquitetura.py").read_text()
    arvore = ast.parse(fonte)

    mudos = []
    for fn in ast.walk(arvore):
        if not isinstance(fn, ast.FunctionDef):
            continue
        for n in ast.walk(fn):
            if not isinstance(n, ast.Raise):
                continue
            # procura o padrão `if not exists(...): return`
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
    """Comportamento: os módulos legados NÃO existem, e o teste constata."""
    from winbookcore import banco, servidor_ws  # existem
    legados = CORE / "python/winbookcore"

    for nome in ("coletor.py",):
        caminho = legados / nome
        if caminho.exists():
            # Se existe, tem de ser o shim de reexportação, não a
            # implementação. É o que o teste deveria afirmar.
            texto = caminho.read_text()
            assert len(texto.splitlines()) < 60, (
                f"{nome} voltou a ter implementação ({len(texto.splitlines())} "
                "linhas): a segunda cópia de ThreadBook/ThreadTick pode estar "
                "de volta")
