"""N1 — `_recupera_buraco` existe, está medido e NUNCA é chamado.

O DEFEITO (auditoria 03/12/2026, achado N1)
    `ThreadTick._recupera_buraco()` tem docstring com medição real
    ("10 s em 40 ms, 60 s em 151 ms, 180 s em 503 ms"), orçamento de parede
    documentado e trata falha sem derrubar a coleta. ZERO chamadores — a AST
    dava um único match, a própria definição.

    Efeito: toda queda de ponte vira LACUNA declarada para sempre. O MT5 tem
    o histórico e ele é barato; não recuperar é escolha, e a escolha nunca
    foi tomada — o método simplesmente não roda.

ONDE DEVE ENTRAR
    `_reconectar()` (em `_Leitor`). É o único ponto em que a ponte acabou de
    voltar e o intervalo perdido ainda é conhecido.

    NÃO no laço de leitura: `desde()` roda 20×/s e responde pelo presente.
    Recuperação é evento de FALHA — uma vez por queda.

O ERRO QUE COMETI NESTE TESTE, E POR QUE ELE MUDOU
    A primeira versão procurava a chamada LITERAL `self._recupera_buraco()`
    na AST. A implementação usa `getattr(self, "_recupera_buraco", None)`
    — porque o método só existe em `ThreadTick`, não em `ThreadBook` — e o
    teste REPROVAVA código correto.

    É o mesmo erro que já apareceu no teste do fechamento do app: exigir a
    GRAFIA em vez do COMPORTAMENTO. O teste correto instancia a classe e
    observa se o método rodou.

    Os dois testes de comportamento abaixo montam um `_Leitor` de verdade
    (via `Thread.__init__`, para o objeto ser consistente) e verificam pelo
    efeito, não pelo fonte.
"""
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
    """O corpo cita `nome` como atributo (`self.nome`) OU como string?"""
    for n in ast.walk(no):
        if isinstance(n, ast.Attribute) and n.attr == nome:
            return True
        if isinstance(n, ast.Constant) and isinstance(n.value, str) \
                and n.value == nome:
            return True
    return False


# --------------------------------------------------------------- estrutural

def test_n1_recupera_buraco_tem_chamador():
    """O achado, direto: algum método do arquivo cita `_recupera_buraco`?"""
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
    """O chamador tem de estar em `_reconectar`.

    `desde()` roda 20×/s e responde pelo presente; recuperação é evento de
    falha. Chamar no laço pagaria o custo em toda leitura.
    """
    reconectar = _metodo("_reconectar")
    assert reconectar is not None, (
        "`_reconectar` sumiu — a auditoria precisa ser refeita")

    assert _menciona_no_corpo(reconectar, ALVO), (
        f"`{ALVO}` não é citado em `_reconectar`; é lá que a ponte acabou de "
        "voltar e o intervalo perdido é conhecido")


# ------------------------------------------------------------- comportamento

class _FonteOk:
    def reconectar(self, parar=None):
        return True


def _leitor(method_alvo):
    """`_Leitor` real, com `_reconectar` utilizável e um método espionável.

    `Thread.__init__` é chamado porque `Thread.name` tem setter que exige
    inicialização — atribuir `c.name = "tick"` num objeto criado com
    `__new__` levanta `AssertionError` dentro do próprio threading.
    """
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
    """Comportamento: `_reconectar` chama `_recupera_buraco` de verdade."""
    chamadas = []
    t = _leitor(lambda: chamadas.append(1))

    t._reconectar()

    assert chamadas == [1], (
        "`_reconectar` não chamou `_recupera_buraco`: a ponte volta e o "
        "buraco continua declarado como irrecuperável (N1)")
    assert t.falhas == 0, "a reconexão não zerou o contador de falhas"


def test_n1_falha_de_recuperacao_nao_derruba_a_reconexao():
    """Recuperar é OPCIONAL: se estourar, a reconexão tem de seguir.

    Perder o passado é ruim; perder o presente junto é pior.
    """

    def explode():
        raise RuntimeError("ponte caiu de novo")

    t = _leitor(explode)

    t._reconectar()          # não deve levantar

    assert t.falhas == 0, "a reconexão não zerou o contador de falhas"
    assert any("recupera" in e for e in t.erros), (
        "a falha da recuperação não ficou registrada: o operador não saberia "
        f"que a lacuna não foi preenchida. erros={t.erros}")
