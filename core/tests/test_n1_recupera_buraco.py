from __future__ import annotations

import ast
import os
import sys
import threading
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

FONTE = CORE / "python/winbookcore/adaptadores/coletor.py"
ALVO = "_recupera_buraco"

def _arvore():
    return ast.parse(FONTE.read_text())

def _metodo(nome):
    return next(
        (n for n in ast.walk(_arvore())
         if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
         and n.name == nome),
        None)

def _menciona_no_corpo(no, nome: str) -> bool:
    for n in ast.walk(no):
        if isinstance(n, ast.Attribute) and n.attr == nome:
            return True
        if isinstance(n, ast.Constant) and isinstance(n.value, str) \
                and n.value == nome:
            return True
    return False

def test_n1_recupera_buraco_tem_chamador():
    assert _metodo(ALVO) is not None, f"`{ALVO}` sumiu do coletor"

    citacoes = [
        n.name for n in ast.walk(_arvore())
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name != ALVO
        and _menciona_no_corpo(n, ALVO)
    ]

    assert citacoes, (
        f"`{ALVO}` continua sem chamador — toda queda de ponte vira LACUNA "
        "permanente, mesmo com o MT5 tendo o histórico (medido: 180 s em "
        "503 ms). É o achado N1.")

def test_n1_e_citado_na_reconexao():
    reconectar = _metodo("_reconectar")
    assert reconectar is not None, (
        "`_reconectar` sumiu — a auditoria precisa ser refeita")

    assert _menciona_no_corpo(reconectar, ALVO), (
        f"`{ALVO}` não é citado em `_reconectar`; é lá que a ponte acabou de "
        "voltar e o intervalo perdido é conhecido")

class _FonteOk:
    def reconectar(self, parar=None):
        return True

def _leitor(method_alvo):
    from winbookcore.adaptadores.coletor import _Leitor

    t = _Leitor.__new__(_Leitor)
    threading.Thread.__init__(t, name="tick", daemon=True)
    t.fonte = _FonteOk()
    t.falhas = 3
    t._espera_reconexao = 2.0
    t.parar_ev = threading.Event()
    t.erros = []
    t._registra_erro = t.erros.append
    setattr(t, ALVO, method_alvo)
    return t

def test_n1_o_metodo_real_roda_na_reconexao():
    chamadas = []
    t = _leitor(lambda: chamadas.append(1))

    t._reconectar()

    assert chamadas == [1], (
        "`_reconectar` não chamou `_recupera_buraco`: a ponte volta e o "
        "buraco continua declarado como irrecuperável (N1)")
    assert t.falhas == 0, "a reconexão não zerou o contador de falhas"

def test_n1_falha_de_recuperacao_nao_derruba_a_reconexao():

    def explode():
        raise RuntimeError("ponte caiu de novo")

    t = _leitor(explode)

    t._reconectar()

    assert t.falhas == 0, "a reconexão não zerou o contador de falhas"
    assert any("recupera" in e for e in t.erros), (
        "a falha da recuperação não ficou registrada: o operador não saberia "
        f"que a lacuna não foi preenchida. erros={t.erros}")
