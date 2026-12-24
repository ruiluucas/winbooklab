from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .lado import Lado

@dataclass(frozen=True, slots=True)
class Snapshot:

    ts: datetime
    t_recv_ns: int
    bid: float
    ask: float
    ladder: tuple[tuple[Lado, int, int], ...] = ()
    t_ponte_ns: int = 0
    t_commit_ns: int = 0
    rtt_ponte_ns: int = 0

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2.0

    @property
    def spread(self) -> float:
        return self.ask - self.bid

    @property
    def em_leilao(self) -> bool:
        return self.bid > 0 and self.ask > 0 and self.bid >= self.ask

    @property
    def valido(self) -> bool:
        return bool(self.ladder) and 0 < self.bid < self.ask

    def ladder_por_nivel(self) -> dict[tuple[Lado, int], int]:
        return {(lado, preco): vol for lado, preco, vol in self.ladder}

    def por_lado(self) -> list[tuple[Lado, int, int]]:
        bids = sorted((x for x in self.ladder if x[0] == Lado.BID),
                      key=lambda t: -t[1])
        asks = sorted((x for x in self.ladder if x[0] == Lado.ASK),
                      key=lambda t: t[1])
        return bids + asks

@dataclass(frozen=True, slots=True)
class Tick:

    ts: datetime
    symbol: str
    time_msc: int
    bid: float
    ask: float
    last: float
    volume: float
    lado: int
    t_recv_ns: int = 0
    t_ponte_ns: int = 0
    t_commit_ns: int = 0
    rtt_ponte_ns: int = 0
    flags_tick: int = 0

    @property
    def agressivo(self) -> bool:
        return self.lado != 0

@dataclass(frozen=True, slots=True)
class AgregadoSegundo:

    ts: int
    bid: float
    ask: float
    mid: float
    nivel_bid: float = 0.0
    nivel_ask: float = 0.0
    vol_bid: int = 0
    vol_ask: int = 0
    n_snap: int = 0

@dataclass(frozen=True, slots=True)
class ResultadoOrdem:

    etapa: str
    ok: bool
    detalhe: str | None = field(default=None)
    preco_exec: float | None = field(default=None)
    volume_exec: float | None = field(default=None)

    @property
    def confirmada(self) -> bool:
        return bool(self.ok and self.preco_exec and self.preco_exec > 0)
