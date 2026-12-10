from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
RAIZ = CORE.parent
RUNNER = RAIZ / "research/wbl_research/runner.py"

sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(RAIZ / "research"))

def _arvore():
    return ast.parse(RUNNER.read_text())

def test_e4_latencia_livro_idx_e_LIDO_nao_apenas_guardado():
    arvore = _arvore()
    leituras = []

    for node in ast.walk(arvore):
        if isinstance(node, ast.Attribute) \
                and node.attr == "latencia_livro_idx" \
                and isinstance(node.ctx, ast.Load):
            leituras.append(node.lineno)
        elif isinstance(node, ast.Constant) \
                and node.value == "latencia_livro_idx":
            leituras.append(getattr(node, "lineno", 0))

    assert leituras, (
        "`self.latencia_livro_idx` é atribuído e NUNCA lido: o simulador "
        "preenche no livro que motivou o sinal, ignorando a latência que "
        "`PerfilDeExecucao` declara imprimir. É o achado E4 — look-ahead no "
        "teste de execução.")

def test_e4_o_livro_do_fill_nao_e_o_do_sinal_quando_ha_latencia():
    fonte = RUNNER.read_text()

    i = fonte.find("executa_mercado(")
    assert i > 0, "não achei a chamada de executa_mercado"
    nivel, fim = 0, i
    for j in range(i, len(fonte)):
        if fonte[j] == "(":
            nivel += 1
        elif fonte[j] == ")":
            nivel -= 1
            if nivel == 0:
                fim = j + 1
                break
    chamada = fonte[i:fim]

    assert "LivroParaExecucao" in chamada, (
        f"a chamada não monta `LivroParaExecucao` — rever o teste:\n{chamada}")

    defasado = ("janela_livros" in chamada or "livro_do_fill" in chamada
                or "livro_lat" in chamada or "_livro_da_latencia" in chamada)

    assert defasado, (
        "`executa_mercado` recebe `ultimo_livro` — o livro do próprio sinal. "
        "Sem defasar pela latência, o fill acontece sem custo de informação "
        "(achado E4).")

def test_e4_ou_a_premissa_nao_e_impressa():
    relatorio = (RAIZ / "research/wbl_research/relatorio.py").read_text()
    runner = RUNNER.read_text()

    arvore = ast.parse(runner)
    modela = any(
        (isinstance(n, ast.Attribute) and n.attr == "latencia_livro_idx"
         and isinstance(n.ctx, ast.Load))
        or (isinstance(n, ast.Constant) and n.value == "latencia_livro_idx")
        for n in ast.walk(arvore))

    if modela:
        return

    assert "latência" not in relatorio and "latencia" not in relatorio, (
        "o relatório imprime 'latência 50 ms' nas premissas, mas o simulador "
        "não aplica latência nenhuma. Ou modela, ou não anuncia (E4).")

def test_e4_o_perfil_continua_declarando_latencia():
    from wbl_research.execucao.simulador import PerfilDeExecucao
    p = PerfilDeExecucao()
    assert p.latencia_ms >= 0, (
        "`latencia_ms` desapareceu: a premissa some do relatório e o "
        "problema fica invisível")
