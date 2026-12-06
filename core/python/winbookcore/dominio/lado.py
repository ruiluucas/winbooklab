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

# --- flags nativas do MT5/B3 ---------------------------------------------
# Os valores são os do `MetaTrader5` (`TICK_FLAG_*`). NÃO invente: são
# constantes do servidor, não escolha deste projeto.
TICK_FLAG_BID = 2
TICK_FLAG_ASK = 4
TICK_FLAG_LAST = 8
TICK_FLAG_VOLUME = 16
TICK_FLAG_BUY = 32       # negócio agressor de COMPRA
TICK_FLAG_SELL = 64      # negócio agressor de VENDA


def lado_das_flags(flags: int, last: float, bid: float, ask: float) -> int:
    """+1 compra agressiva, -1 venda agressiva, 0 indeterminado/neutro.

    POR QUE ISSO SUBSTITUI A INFERÊNCIA (quando as flags existem)
        `lado_inferido()` compara o preço do negócio com o book do mesmo
        instante. Quando o negócio é varredura de vários níveis, o `bid`/`ask`
        capturado pode ser de outro instante e a comparação erra — o
        bid-ask bounce documentado em `docs/legado/ETAPA5_AUDITORIA_DELTA.md`.

        O MT5 (e portanto a B3) MARCA o agressor no próprio negócio. Usar a
        marca é medir; inferir é adivinhar.

    REGRA (ordem importa)
        1. BUY e SELL ativos ao mesmo tempo -> leilão / cross trade /
           negócio direto. Lado NEUTRO (0): não houve agressor, e fingir que
           houve distorce o Delta.
        2. Só BUY  -> +1
        3. Só SELL -> -1
        4. Nenhum dos dois (`flags & 96 == 0`) -> cai em `lado_inferido`.

        O caso 4 é o do dado antigo (flags_tick = 0 em todo o histórico
        anterior a 20/11/2026) e o de servidores que não marcam agressor.
    """
    if (flags & TICK_FLAG_BUY) and (flags & TICK_FLAG_SELL):
        return 0
    if flags & TICK_FLAG_BUY:
        return 1
    if flags & TICK_FLAG_SELL:
        return -1
    return lado_inferido(last, bid, ask)


def lado_inferido(last: float, bid: float, ask: float) -> int:
    """+1 compra agressiva, -1 venda agressiva, 0 indeterminado.

    O MT5 nem sempre expõe flag de agressor, então há um caminho de
    INFERÊNCIA comparando o preço do negócio com o book do mesmo instante:

        last >= ask  ->  +1   (negócio bateu na oferta: alguém comprou)
        last <= bid  ->  -1   (negócio bateu na demanda: alguém vendeu)
        ao contrário ->   0   (negócio dentro do spread: lado não observável)

    BOOK INVÁLIDO -> 0, SEM EXCEÇÃO (corrigido em 21/11/2026)
        Quando `bid >= ask` o book está cruzado — leilão de abertura,
        fechamento ou volatility call. Nesse estado `last >= ask` e
        `last <= bid` deixam de significar agressão: com `bid=170010` e
        `ask=170005`, um negócio a 170000 satisfazia `last <= bid` e saía
        como VENDA (-1) sem ninguém ter vendido.

        Isso injetava Delta negativo em todo leilão. Uma proporção grande do
        histórico tem `flags_tick = 0`, então o fallback é o caminho padrão
        nesses dias — e era ele que mentia.

    A coluna `tick.lado_inferido` no banco carrega essa inferência, e toda
    análise sobre ela tem de declarar isso — não é dado do servidor.
    """
    # Book cruzado ou ausente: não há lado observável por preço.
    if bid <= 0 or ask <= 0 or bid >= ask:
        return 0
    if last >= ask:
        return 1
    if last <= bid:
        return -1
    return 0
