from __future__ import annotations

from enum import IntEnum

class Lado(IntEnum):

    ASK = 1
    BID = 2

LADO_BID = Lado.BID
LADO_ASK = Lado.ASK

TICK_FLAG_BID = 2
TICK_FLAG_ASK = 4
TICK_FLAG_LAST = 8
TICK_FLAG_VOLUME = 16
TICK_FLAG_BUY = 32
TICK_FLAG_SELL = 64

def lado_das_flags(flags: int, last: float, bid: float, ask: float) -> int:
    if (flags & TICK_FLAG_BUY) and (flags & TICK_FLAG_SELL):
        return 0
    if flags & TICK_FLAG_BUY:
        return 1
    if flags & TICK_FLAG_SELL:
        return -1
    return lado_inferido(last, bid, ask)

def lado_inferido(last: float, bid: float, ask: float) -> int:
    if bid <= 0 or ask <= 0 or bid >= ask:
        return 0
    if last >= ask:
        return 1
    if last <= bid:
        return -1
    return 0
