from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
RAIZ = CORE.parent
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(RAIZ / "research"))

RUNNER = RAIZ / "research/wbl_research/runner.py"
A9 = RAIZ / "research/wbl_research/estrategias/a9.py"

def test_e3_o_passo_da_sessao_nao_depende_do_mid_mudar():
    fonte = RUNNER.read_text()

    i = fonte.find("so_mid_distinto and ev.mid == ultimo_mid_chamado")
    assert i > 0, (
        "não achei a guarda `so_mid_distinto` — rever o achado E3")

    trecho = fonte[i:i + 1200]

    assert "posicao is None" in trecho or "posicao is not None" in trecho, (
        "o descarte por mid não consulta `posicao`: com posição aberta o "
        "stop não é avaliado (E3)")

def test_e3_ao_livro_e_chamado_quando_ha_posicao_aberta():
    fonte = RUNNER.read_text()

    i = fonte.find("so_mid_distinto and ev.mid == ultimo_mid_chamado")
    trecho = fonte[i:i + 1400]

    assert "posicao" in trecho, (
        "o descarte por mid não consulta `posicao`: com posição aberta o "
        "stop precisa ser avaliado a cada evento, como no live (E3)")

def test_e3_a_economia_continua_quando_nao_ha_posicao():
    fonte = RUNNER.read_text()
    i = fonte.find("so_mid_distinto and ev.mid == ultimo_mid_chamado")
    trecho = fonte[i:i + 1400]

    assert "posicao" in trecho, (
        "sem referência a `posicao`, não há como preservar a economia "
        "quando ela é segura")

def test_e3_o_live_recalcula_por_mid_mas_GERENCIA_sempre():
    fonte = (CORE / "python/winbookcore/aplicacao/sessao.py").read_text()
    arvore = ast.parse(fonte)

    passo = next(
        (n for n in ast.walk(arvore)
         if isinstance(n, ast.FunctionDef) and n.name == "passo"),
        None)
    assert passo is not None, "`passo` sumiu da sessão"

    def contem_gerencia(no) -> bool:
        return any(isinstance(n, ast.Attribute) and n.attr == "_gerencia"
                   for n in ast.walk(no))

    ifs_com_mid = [
        stmt for stmt in passo.body
        if isinstance(stmt, ast.If)
        and any(isinstance(n, ast.Attribute) and n.attr == "_ultimo_mid_calculado"
                for n in ast.walk(stmt))
    ]
    assert ifs_com_mid, (
        "o `passo` do live não compara mais `_ultimo_mid_calculado`; a "
        "premissa deste teste mudou")

    for stmt in ifs_com_mid:
        assert not contem_gerencia(stmt), (
            "`_gerencia` (stop/alvo) está DENTRO do `if` de mid: ele deixaria "
            "de rodar quando o preço não se mexe — exatamente o E3, agora no "
            "live")

    fora = [s for s in passo.body if s not in ifs_com_mid]
    assert any(contem_gerencia(s) for s in fora), (
        "`_gerencia` não roda em TODO passo: o stop só seria avaliado quando "
        "o mid muda")
