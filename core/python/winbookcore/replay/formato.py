"""Formato binário do replay: `.wbr` (winbook replay).

Um arquivo por dia. Header fixo + seções. Little-endian, alinhado a 4 bytes
para que o typed array do app leia direto sobre o buffer, sem cópia.

POR QUE BINÁRIO E NÃO JSON
    Um bloco de 1.740 snapshots com 34.800 células é 771 KB em JSON cru.
    Em `.wbr` cru fica ~280 KB e, lido como `Int32Array` sobre o ArrayBuffer,
    vira uma VIEW — nenhum parse de texto. JSON comprimido é menor (117 KB),
    mas exige `JSON.parse` de 771 KB por bloco, que é o custo que dói na
    reprodução do gráfico.

LAYOUT
    HEADER   72 bytes
        0   u32  magic        0x5752_424B  ("WRBK")
        4   u16  versao       1
        6   u16  flags        0 = sem compressão
        8   u32  n_snapshots
        12  u32  n_celulas
        16  u32  n_trades
        20  u32  n_perfil
        24  i32  preco_min    (pontos x 10)
        28  i32  preco_max
        32  u32  off_snapshots   (offset da seção, bytes)
        36  u32  off_celulas
        40  f64  ts_primeiro  (epoch s — alinhado a 8)
        48  f64  ts_ultimo
        56  u32  off_trades
        60  u32  off_perfil
        64  u32  _reservado
        68  u32  _reservado

    SNAPSHOTS  n_snapshots * 20 bytes
        f64 ts, f64 mid, u16 n_celulas, u16 _pad, f32 compra, f32 venda
        (mid = NaN quando não medido)

    CELULAS    n_celulas * 6 bytes  — planas, agrupadas por snapshot
        u16 lado, i32 preco10, ...  -> ver empacotamento abaixo

    TRADES     n_trades * 32 bytes
        i32 entrada, i32 saida, i32 direcao, i32 pnl, i32 risco,
        i64 abre, i64 fecha, u32 dur, u32 ordem
        string motivo vai numa tabela de strings no fim da seção

    PERFIL     n_perfil * 12 bytes
        i64 ts, i32 poc, u16 n_hvn, u16 n_lvn
        (seguido pelos arrays de preços de hvn/lvn, i32 cada)

ORIGEM DOS DADOS
    Gerado do banco (`book` + `trade`), nunca de outro arquivo de replay.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

MAGIC = 0x5752_424B
VERSAO = 1

# <  u32   magic
# <  u16   versao
# <  u16   flags
# <  u32   n_snapshots
# <  u32   n_celulas
# <  u32   n_trades
# <  u32   n_perfil
# <  i32   preco_min
# <  i32   preco_max
# <  f64   ts_primeiro   (offset 40 — alinhado a 8)
# <  f64   ts_ultimo
# <  u32   off_snapshots
# <  u32   off_celulas
# <  u32   off_trades
# <  u32   off_perfil
HEADER = struct.Struct("<IHHIIIIiiII" + "dd" + "IIII")
assert HEADER.size == 72, HEADER.size

SNAPSHOT = struct.Struct("<ddHHff")     # 28 B
assert SNAPSHOT.size == 28, SNAPSHOT.size

# Celula: u16 lado, u16 volume, i32 preco10  => 8 B, sem padding
# ATENÇÃO à ordem: preco10 é i32, então precisa vir primeiro ou depois de
# um par de u16 para fechar 8 bytes. Aqui: lado+volume (4) + preco10 (4).
CELULA = struct.Struct("<HHi")          # 8 B
assert CELULA.size == 8, CELULA.size


@dataclass
class Snapshot:
    ts: float
    mid: float          # use float("nan") quando não medido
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
