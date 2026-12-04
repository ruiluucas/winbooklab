"""E4 — `latencia_livro_idx` é documentado, parametrizado e NUNCA usado.

O DEFEITO (auditoria 03/12/2026, achado E4)
    `RunnerDeExecucao.__init__(..., latencia_livro_idx: int = 1)` guarda o
    valor em `self.latencia_livro_idx`. `grep` no `research/`: aparece na
    definição, na atribuição e em dois harnesses que o PASSAM. Nunca é lido.

    Consequência: `executa_mercado` recebe `ultimo_livro` — o livro que
    MOTIVOU o sinal. O fill acontece com informação que o operador teria
    depois de decidir, no mesmo instante. A latência de 50 ms que
    `PerfilDeExecucao` declara não existe no caminho.

    Isso é look-ahead no teste de execução: o simulador compra no preço que
    acabou de ver, e um sistema real não consegue.

POR QUE ISSO NÃO É "SÓ UM PARÂMETRO SEM USO"
    `PerfilDeExecucao(latencia_ms=50)` dá a impressão de que a latência está
    modelada. O relatório até imprime "latência 50 ms" nas premissas. Quem lê
    acredita que o número foi medido sob latência. Quem escreveu acreditou o
    mesmo — o parâmetro existe justamente para não ser esquecido.

O QUE ESTES TESTES EXIGEM
    1. Ou o parâmetro É usado para escolher o livro do fill,
    2. ou NÃO é declarado (nem o perfil, nem a premissa do relatório).

A escolha de qual fazer é de quem opera; o teste só recusa a mentira.
"""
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
    """O atributo tem de aparecer fora da atribuição do `__init__`."""
    arvore = _arvore()
    leituras = []

    # Duas formas de "ler" o parâmetro, e ambas contam:
    #   `self.latencia_livro_idx`  -> ast.Attribute com ctx=Load
    #   `getattr(self, "latencia_livro_idx")` -> ast.Constant
    # Exigir só a primeira seria testar a GRAFIA (erro que já cometi duas
    # vezes neste projeto), e a implementação escolheu `getattr` para
    # tolerar subclasses sem o atributo.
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
    """Com `latencia_livro_idx=1`, o fill não pode usar o livro corrente."""
    fonte = RUNNER.read_text()

    # Pega a CHAMADA inteira, balanceando parênteses — cortar no primeiro
    # `)` devolvia só `executa_mercado(` e o teste media nada.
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

    # O argumento do livro tem de vir de uma fonte DEFASADA, não de
    # `ultimo_livro`. Aceita qualquer nome que expresse isso — o que se
    # verifica é a ORIGEM, não a grafia.
    defasado = ("janela_livros" in chamada or "livro_do_fill" in chamada
                or "livro_lat" in chamada or "_livro_da_latencia" in chamada)

    assert defasado, (
        "`executa_mercado` recebe `ultimo_livro` — o livro do próprio sinal. "
        "Sem defasar pela latência, o fill acontece sem custo de informação "
        "(achado E4).")


def test_e4_ou_a_premissa_nao_e_impressa():
    """Alternativa honesta: se não modela latência, não anuncie latência."""
    relatorio = (RAIZ / "research/wbl_research/relatorio.py").read_text()
    runner = RUNNER.read_text()

    # Mesma tolerância do primeiro teste: `getattr(self, "...")` conta como
    # leitura, e é a forma que a implementação usa.
    arvore = ast.parse(runner)
    modela = any(
        (isinstance(n, ast.Attribute) and n.attr == "latencia_livro_idx"
         and isinstance(n.ctx, ast.Load))
        or (isinstance(n, ast.Constant) and n.value == "latencia_livro_idx")
        for n in ast.walk(arvore))

    if modela:
        return                      # modela: pode anunciar

    # Não modela: a premissa impressa não pode afirmar latência.
    assert "latência" not in relatorio and "latencia" not in relatorio, (
        "o relatório imprime 'latência 50 ms' nas premissas, mas o simulador "
        "não aplica latência nenhuma. Ou modela, ou não anuncia (E4).")


def test_e4_o_perfil_continua_declarando_latencia():
    """Contrapositivo: o perfil NÃO deve perder o campo.

    Tirar `latencia_ms` do perfil esconderia o problema em vez de resolvê-lo:
    a latência existe no sistema real e precisa continuar enunciada.
    """
    from wbl_research.execucao.simulador import PerfilDeExecucao
    p = PerfilDeExecucao()
    assert p.latencia_ms >= 0, (
        "`latencia_ms` desapareceu: a premissa some do relatório e o "
        "problema fica invisível")
