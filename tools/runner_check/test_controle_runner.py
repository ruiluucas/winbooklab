import os

def test_falha_sempre():
    assert False, "se você está lendo isto, o runner executou de verdade"

def test_escreve_arquivo_sentinela():
    alvo = os.path.join(os.path.dirname(__file__), "EU_EXECUTEI.txt")
    with open(alvo, "w", encoding="utf-8") as f:
        f.write("este arquivo só existe se o teste rodou\n")
    assert os.path.exists(alvo)
