"""Entidades e objetos de valor do WIN Book Lab — PUROS.

REGRA DE OURO DESTE PACOTE
    Nada aqui importa biblioteca de fora (nem `psycopg2`, nem `rpyc`, nem
    `websockets`, nem `asyncio`, nem `numpy`). Só `dataclasses`, `enum`,
    `typing` e `math` da stdlib. Isso é verificado por
    `core/tests/test_arquitetura.py`, que falha se alguém furar a regra.

    Se você precisa de rede, disco, relógio ou socket para escrever algo
    neste pacote, o código pertence a `aplicacao/` ou `adaptadores/`.
"""
