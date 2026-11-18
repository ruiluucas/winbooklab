"""Lado do book e regra de inferência de agressão — domínio puro.

INVARIANTE QUE NÃO SE DOBRA
    `LADO_BID = 2` e `LADO_ASK = 1`. Não é escolha deste projeto: é a
    convenção do MT5 (`SYMBOL_BOOK_TYPE`), herdada do coletor v5 e gravada em
    `core/sql/01-schema.sql`. Inverter isso troca compra por venda em todo o
    sistema sem levantar erro nenhum.
"""
from __future__ import annotations

from enum import IntEnum


class Lado(IntEnum):
    """Lado de um nível do livro. Os valores são a convenção do MT5."""

    ASK = 1   # venda  (oferta)
    BID = 2   # compra (demanda)


LADO_BID = Lado.BID
LADO_ASK = Lado.ASK


def lado_inferido(last: float, bid: float, ask: float) -> int:
    """+1 compra agressiva, -1 venda agressiva, 0 indeterminado.

    O MT5 não expõe flag de agressor e `copy_ticks_from` devolve 0 nesse
    servidor, então a agressão é INFERIDA comparando o preço do negócio
    com o book no mesmo instante:

        last >= ask  ->  +1   (negócio bateu na oferta: alguém comprou)
        last <= bid  ->  -1   (negócio bateu na demanda: alguém vendeu)
        ao contrário ->   0   (negócio dentro do spread: lado não observável)

    A coluna `tick.lado_inferido` no banco carrega essa inferência, e toda
    análise sobre ela tem de declarar isso — não é dado do servidor.
    """
    if last >= ask:
        return 1
    if last <= bid:
        return -1
    return 0
