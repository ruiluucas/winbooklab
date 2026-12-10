from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

class LookaheadProibido(RuntimeError):
    pass

@dataclass(frozen=True, slots=True)
class EventoBook:
    ts: datetime
    bid: float
    ask: float
    ladder: tuple[tuple[int, int, int], ...]

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2.0

    @property
    def spread(self) -> float:
        return self.ask - self.bid

class EventoTick:

    __slots__ = ("ts", "time_msc", "bid", "ask", "last", "volume", "lado")

    ts: datetime
    time_msc: int
    bid: float
    ask: float
    last: float
    volume: float
    lado: int

    def __init__(self, ts: datetime, time_msc: int, bid: float, ask: float,
                 last: float, volume: float, lado: int) -> None:
        self.ts = ts
        self.time_msc = time_msc
        self.bid = bid
        self.ask = ask
        self.last = last
        self.volume = volume
        self.lado = lado

    def __eq__(self, outro) -> bool:
        if not isinstance(outro, EventoTick):
            return NotImplemented
        return (self.ts, self.time_msc, self.bid, self.ask, self.last,
                self.volume, self.lado) == (
                outro.ts, outro.time_msc, outro.bid, outro.ask, outro.last,
                outro.volume, outro.lado)

    def __repr__(self) -> str:
        return (f"EventoTick(ts={self.ts!r}, bid={self.bid}, ask={self.ask}, "
                f"last={self.last}, volume={self.volume}, lado={self.lado})")

@dataclass(frozen=True, slots=True)
class AberturaSessao:
    sessao_id: str
    inicio: datetime

@dataclass(frozen=True, slots=True)
class FechaSessao:
    sessao_id: str
    fim: datetime

class CursorDeReplay:

    def __init__(self, eventos, sessao_id: str):
        self._eventos = eventos
        self._i = 0
        self.sessao_id = sessao_id
        self._ultimo_ts: datetime | None = None

    def proximo(self):
        if self._i >= len(self._eventos):
            return None
        ev = self._eventos[self._i]
        self._i += 1
        ts = getattr(ev, "ts", None) or getattr(ev, "fim", None)
        if ts is not None and self._ultimo_ts is not None and ts < self._ultimo_ts:
            raise RuntimeError(
                f"replay fora de ordem: {ts} depois de {self._ultimo_ts}. "
                "Ordem cronológica é a base da ausência de lookahead.")
        self._ultimo_ts = ts
        return ev

    def __iter__(self):
        while True:
            ev = self.proximo()
            if ev is None:
                return
            yield ev

def intercalar(book, ticks, sessao_id: str) -> CursorDeReplay:
    ordenado = sorted(
        [(t.ts, 0, t) for t in ticks] + [(b.ts, 1, b) for b in book],
        key=lambda x: (x[0], x[1]))
    if not ordenado:
        raise ValueError(f"sessão {sessao_id}: sem eventos")

    eventos = [AberturaSessao(sessao_id=sessao_id, inicio=ordenado[0][0])]
    eventos += [obj for _, _, obj in ordenado]
    eventos.append(FechaSessao(sessao_id=sessao_id, fim=ordenado[-1][0]))
    return CursorDeReplay(eventos, sessao_id)

def sessoes(por_sessao: dict[str, tuple[list, list]]):
    for sessao_id in sorted(por_sessao):
        book, ticks = por_sessao[sessao_id]
        yield intercalar(book, ticks, sessao_id)

__all__ = [
    "EventoBook", "EventoTick", "AberturaSessao", "FechaSessao",
    "CursorDeReplay", "intercalar", "sessoes", "LookaheadProibido",
]
