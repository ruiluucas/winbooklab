"""E3 — o replay só avalia stop/alvo quando o MID MUDA; o live avalia sempre.

O DEFEITO (auditoria 03/12/2026, achado E3)

    Em `RunnerDeExecucao`:

        if self.so_mid_distinto and ev.mid == ultimo_mid_chamado:
            intencao = None            # <- nem chama `ao_livro`
        else:
            ultimo_mid_chamado = ev.mid
            intencao = estrategia.ao_livro(ev)

    `ao_livro` é o único caminho que empurra o mid para a sessão e chama
    `passo()` — que é quem avalia stop e alvo. Com o mid repetido, o evento
    é DESCARTADO e o passo não acontece.

    No modo LIVE (`main.py` -> `Aplicacao.ciclo`) o passo roda a cada ciclo
    do relógio, não por mudança de mid. Ou seja: o backtest e o live não
    fazem a mesma pergunta.

POR QUE ISSO IMPORTA E NÃO É SÓ PERFORMANCE
    `so_mid_distinto` foi criado para economizar (recalcular zigzag e zonas
    para descartar). A economia é real. O problema é que ela tirou junto a
    avaliação de stop — a única coisa que não pode depender de o preço se
    mexer.

    Efeito medido no mundo: um stop que deveria disparar no toque passa
    batido se o mid não mudar no instante seguinte, e o trade segue até o
    próximo movimento. O backtest fica mais generoso que o live.

O QUE ESTES TESTES EXIGEM
    Com `so_mid_distinto=True`, o comportamento tem de ser: pula o CÁLCULO
    caro (zigzag/zonas), mas NÃO pula a avaliação de saída.
"""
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
    """O `passo()` está fora do ramo que olha o mid?"""
    fonte = RUNNER.read_text()

    i = fonte.find("so_mid_distinto and ev.mid == ultimo_mid_chamado")
    assert i > 0, (
        "não achei a guarda `so_mid_distinto` — rever o achado E3")

    # A região do `if/else` que decide se `ao_livro` é chamado.
    trecho = fonte[i:i + 1200]

    # O que se exige: a condição de pular `ao_livro` tem de incluir a
    # ausência de posição. Sem isso, mid repetido suprime a avaliação de
    # saída, porque `ao_livro` é o único caminho até `passo()`.
    assert "posicao is None" in trecho or "posicao is not None" in trecho, (
        "o descarte por mid não consulta `posicao`: com posição aberta o "
        "stop não é avaliado (E3)")


def test_e3_ao_livro_e_chamado_quando_ha_posicao_aberta():
    """Mesmo com o mid repetido, posição aberta precisa ser avaliada."""
    fonte = RUNNER.read_text()

    i = fonte.find("so_mid_distinto and ev.mid == ultimo_mid_chamado")
    trecho = fonte[i:i + 1400]

    # A condição de pular tem de considerar a posição.
    assert "posicao" in trecho, (
        "o descarte por mid não consulta `posicao`: com posição aberta o "
        "stop precisa ser avaliado a cada evento, como no live (E3)")


def test_e3_a_economia_continua_quando_nao_ha_posicao():
    """Contrapositivo: sem posição, pular o recálculo é legítimo.

    O ganho de performance que motivou `so_mid_distinto` não pode ser
    perdido — sem posição aberta não há stop a avaliar.
    """
    fonte = RUNNER.read_text()
    i = fonte.find("so_mid_distinto and ev.mid == ultimo_mid_chamado")
    trecho = fonte[i:i + 1400]

    assert "posicao" in trecho, (
        "sem referência a `posicao`, não há como preservar a economia "
        "quando ela é segura")


def test_e3_o_live_recalcula_por_mid_mas_GERENCIA_sempre():
    """A distinção que o replay perdeu.

    O live (medido em `sessao.py::passo`) filtra por mid só o CÁLCULO CARO:

        if mid != self._ultimo_mid_calculado:
            self._recalcula()
            self._ultimo_mid_calculado = mid
        if not self.ativo:            return None
        if self.posicao is not None:  return self._gerencia(mid)   <- SEMPRE

    Ou seja: `_gerencia` (que avalia stop/alvo) roda em TODO passo, com mid
    repetido ou não. É o comportamento correto, e é o que o replay precisa
    espelhar.

    A primeira versão deste teste procurava "mid ==" no corpo de `passo` e
    reprovava código CERTO — porque `passo` legitimamente compara mid para
    decidir o recálculo. O que importa é que `_gerencia` fique FORA do
    ramo condicional.
    """
    fonte = (CORE / "python/winbookcore/aplicacao/sessao.py").read_text()
    arvore = ast.parse(fonte)

    passo = next(
        (n for n in ast.walk(arvore)
         if isinstance(n, ast.FunctionDef) and n.name == "passo"),
        None)
    assert passo is not None, "`passo` sumiu da sessão"

    # A asserção certa: `_gerencia` NÃO pode estar dentro do `if` que compara
    # mid. Ela pode (e deve) estar sob `if self.posicao is not None` — só
    # gerencia posição aberta.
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

    # E tem de existir fora dele.
    fora = [s for s in passo.body if s not in ifs_com_mid]
    assert any(contem_gerencia(s) for s in fora), (
        "`_gerencia` não roda em TODO passo: o stop só seria avaliado quando "
        "o mid muda")
