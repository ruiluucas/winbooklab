"""Teste de controle: DEVE falhar. Se passar, o runner não está executando.

POR QUE (02/12/2026)
    O `rpytest` reportou `525 passed in 0.05s` enquanto o pytest levava
    116 s na mesma suíte, e `2 passed in 0.02s` num arquivo que o pytest
    mede em 10,10 s. Números assim só são possíveis se ele não executar o
    código — então a prova tem de ser uma falha obrigatória.

    Este arquivo NÃO roda na suíte normal: fica numa pasta que o
    `testpaths` do pytest.ini não inclui. Ele só existe para interrogar um
    runner suspeito.

USO
    pytest tools/runner_check/ -q       -> 1 failed  (esperado)
    rpytest tools/runner_check/ -q      -> 1 failed  (esperado)
    qualquer um reportando "passed"     -> o runner mente
"""
import os


def test_falha_sempre():
    """Falha incondicional. Um runner honesto NUNCA reporta isto como verde."""
    assert False, "se você está lendo isto, o runner executou de verdade"


def test_escreve_arquivo_sentinela():
    """Prova de execução por efeito colateral, não por relatório.

    Um runner que só coleta nunca cria o arquivo; um que executa cria.
    O caminho é ao lado deste teste, para não poluir o repositório.
    """
    alvo = os.path.join(os.path.dirname(__file__), "EU_EXECUTEI.txt")
    with open(alvo, "w", encoding="utf-8") as f:
        f.write("este arquivo só existe se o teste rodou\n")
    assert os.path.exists(alvo)
