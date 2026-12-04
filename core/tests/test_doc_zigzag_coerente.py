"""A documentação do zigzag não pode contradizer o código.

O DEFEITO (auditoria 04/12/2026)
    Duas fontes diziam uma coisa e o código fazia outra:

        dominio/a9.py docstring : "PORTE LITERAL ... INCLUSIVE UM DEFEITO
                                   CONHECIDO. Não conserte isso sem medir" —
                                   e descrevia `tend` começando em 0.
        AGENTS.md:103           : "mantém o defeito do JS (`tend` preso em 0)"
        dominio/a9.py CÓDIGO    : `tend = 1` com direção explícita, um ramo
                                   por barra — o defeito CORRIGIDO.
        test_referencia_a9      : trava 340 pernadas, número da versão
                                   corrigida.

    Quem lesse a documentação concluiria que precisa REINTRODUZIR o defeito
    para "estar fiel ao porte" — quando o teste de referência reprovaria essa
    mudança em seguida.

POR QUE ISSO IMPORTA MAIS QUE UM COMENTÁRIO ERRADO
    A docstring dava uma instrução: "não conserte sem medir". Seguida ao pé
    da letra, ela desfaz uma correção já medida. Documentação que instrui o
    próximo leitor a quebrar o código é um defeito, não uma imprecisão.

O QUE ESTES TESTES TRAVAM
    1. A docstring NÃO afirma que o defeito está preservado.
    2. O AGENTS.md NÃO afirma o mesmo.
    3. O código continua com `tend = 1` (a versão correta).
    4. O número de referência é coerente com a versão corrigida.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
RAIZ = CORE.parent
A9 = CORE / "python/winbookcore/dominio/a9.py"
AGENTS = RAIZ / "AGENTS.md"

sys.path.insert(0, str(CORE / "python"))


def _docstring_do_zigzag() -> str:
    fonte = A9.read_text()
    i = fonte.find("def zigzag(")
    assert i > 0, "`zigzag` sumiu"
    j = fonte.find('"""', i)
    k = fonte.find('"""', j + 3)
    return fonte[j:k]


def test_a_docstring_nao_manda_preservar_o_defeito():
    """'mantém o defeito' / 'inclusive um defeito' na docstring = mentira."""
    doc = _docstring_do_zigzag().lower()

    # O QUE SE VERIFICA: a INSTRUÇÃO, não a menção.
    #
    #   A docstring nova cita a frase antiga entre aspas, em várias linhas,
    #   para explicar o que estava errado — e uma citação em várias linhas
    #   atravessa o `re.sub` de aspas. Além disso a própria seção "NÃO
    #   conserte mudando limiar" contém "conserte", o que confundiria uma
    #   busca por palavra.
    #
    #   O teste confiável é o TÍTULO: a docstring tem de declarar que o
    #   defeito NÃO está mais ali. Se voltar a dizer "INCLUSIVE UM DEFEITO
    #   CONHECIDO" no cabeçalho (antes de qualquer explicação), é regressão.
    cabeca = doc.split("o que a documentação dizia")[0]

    afirma_preservar = (
        "inclusive um defeito" in cabeca
        or "mantém o defeito" in cabeca
        or "mantem o defeito" in cabeca
    )

    assert not afirma_preservar, (
        "a docstring de `zigzag` volta a afirmar que o defeito do JS está "
        "preservado. O código usa `tend = 1` (corrigido) e o teste de "
        "referência trava o número da versão corrigida. Documentação que "
        "manda o próximo leitor desfazer a correção é um defeito.")


def test_o_agents_md_nao_diz_que_o_defeito_ficou():
    texto = AGENTS.read_text()
    linha = next((l for l in texto.splitlines()
                  if "zigzag" in l.lower() and "|" in l
                  and ("defeito" in l.lower() or "tend" in l.lower())), None)

    assert linha is not None, "a invariante do zigzag sumiu do AGENTS.md"

    baixa = linha.lower()
    afirma_preservado = ("mantém o defeito" in baixa
                         or "mantem o defeito" in baixa
                         or "preso em 0" in baixa)

    assert not afirma_preservado, (
        f"AGENTS.md ainda diz que o defeito foi mantido:\n  {linha.strip()}")


def test_o_codigo_usa_direcao_explicita():
    """A correção continua no lugar: `tend = 1`, nunca 0."""
    fonte = A9.read_text()
    i = fonte.find("def zigzag(")
    corpo = fonte[i:i + 4000]

    assert re.search(r"^\s+tend = 1\s*$", corpo, re.M), (
        "`tend` deixou de começar em 1: o defeito do JS voltou")
    assert not re.search(r"^\s+tend = 0\s*$", corpo, re.M), (
        "`tend = 0` de volta — é o defeito do JS (duas seções por barra)")


def test_a_docstring_agora_diz_qual_e_o_numero_verdadeiro():
    """Documentação útil: diz o que mudou e por que não invalida o A9."""
    doc = _docstring_do_zigzag()

    assert "340" in doc or "245" in doc, (
        "a docstring não cita a medição que justifica a correção: sem os "
        "números, o próximo leitor não tem como decidir se pode mexer")
    assert "percenti" in doc.lower() or "p60" in doc.lower(), (
        "a docstring não explica POR QUE a correção não invalida o A9 — é "
        "o fato que autoriza manter `tend = 1`")


def test_o_numero_de_referencia_e_da_versao_corrigida():
    """340 pernadas é o número da versão CORRIGIDA (o defeito dá 245)."""
    ref = (CORE / "tests/test_referencia_a9.py").read_text()

    assert "340" in ref, (
        "a referência não trava 340: ou mudou de dia, ou foi ancorada no "
        "número errado")
    assert "245" not in ref, (
        "a referência passou a travar 245 — esse é o número COM o defeito, "
        "e travá-lo exige reintroduzi-lo")
