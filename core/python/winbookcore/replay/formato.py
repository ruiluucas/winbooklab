from __future__ import annotations

import struct
from dataclasses import dataclass, field

MAGIC = 0x5752_424B
VERSAO = 1

HEADER = struct.Struct("<IHHIIIIiiII" + "dd" + "IIII")
assert HEADER.size == 72, HEADER.size

SNAPSHOT = struct.Struct("<ddHHff")
assert SNAPSHOT.size == 28, SNAPSHOT.size

CELULA = struct.Struct("<HHi")
assert CELULA.size == 8, CELULA.size

@dataclass
class Snapshot:
    ts: float
    mid: float
    compra: float
    venda: float
    celulas: list[tuple[int, int, int]] = field(default_factory=list)

@dataclass
class Trade:
    entrada: int
    saida: int
    direcao: int
    pnl: int
    risco: int
    abre: int
    fecha: int
    dur: int
    ordem: int
    motivo: str

@dataclass
class PontoPerfil:
    ts: int
    poc: int
    hvn: list[int] = field(default_factory=list)
    lvn: list[int] = field(default_factory=list)

@dataclass
class Replay:
    snapshots: list[Snapshot] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)
    perfil: list[PontoPerfil] = field(default_factory=list)

    @property
    def n_celulas(self) -> int:
        return sum(len(s.celulas) for s in self.snapshots)

    @property
    def faixa_preco(self) -> tuple[int, int]:
        precos = [c[1] for s in self.snapshots for c in s.celulas]
        if not precos:
            return (0, 0)
        return (min(precos), max(precos))

    @property
    def faixa_ts(self) -> tuple[float, float]:
        if not self.snapshots:
            return (0.0, 0.0)
        return (self.snapshots[0].ts, self.snapshots[-1].ts)
