"""Escrita e leitura do `.wbr` (formato binário do replay).

`escrever` monta o arquivo em memória e grava atômico (tmp + rename): um
replay em geração não pode aparecer pela metade para quem estiver lendo.

`ler` existe para o próprio core conferir o que gravou — o app lê com o
decoder TypeScript, mas o teste de ida-e-volta roda aqui.
"""
from __future__ import annotations

import os
import struct
from pathlib import Path

from .formato import (CELULA, HEADER, MAGIC, SNAPSHOT, VERSAO, PontoPerfil,
                      Replay, Snapshot, Trade)

_MOTIVO_MAX = 24
_TRADE = struct.Struct("<iiiiiqqII")   # 5*i + 2*q + 2*I = 20+16+8 = 44
assert _TRADE.size == 44, _TRADE.size
_PERFIL = struct.Struct("<qihh")       # 8+4+2+2 = 16
assert _PERFIL.size == 16, _PERFIL.size


def escrever(replay: Replay, destino: str | Path) -> int:
    """Grava o replay e devolve o tamanho do arquivo em bytes."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)

    pmin, pmax = replay.faixa_preco
    ts0, ts1 = replay.faixa_ts
    n_celulas = replay.n_celulas

    off_snap = HEADER.size
    off_cel = off_snap + SNAPSHOT.size * len(replay.snapshots)
    off_trade = off_cel + CELULA.size * n_celulas
    # Cada trade = struct fixo + 4 bytes de tamanho + motivo UTF-8 truncado.
    # O offset do perfil PRECISA contar o motivo, senão a seção sai deslocada.
    tam_trades = sum(_TRADE.size + 4 + len(t.motivo.encode("utf-8")[:_MOTIVO_MAX])
                     for t in replay.trades)
    off_perfil = off_trade + tam_trades

    partes: list[bytes] = []

    partes.append(HEADER.pack(
        MAGIC, VERSAO, 0,
        len(replay.snapshots), n_celulas, len(replay.trades), len(replay.perfil),
        pmin, pmax,
        off_snap, off_cel,
        ts0, ts1,
        off_trade, off_perfil, 0, 0,
    ))

    for s in replay.snapshots:
        n = len(s.celulas)
        if n > 0xFFFF:
            raise ValueError(f"snapshot com {n} células excede u16")
        partes.append(SNAPSHOT.pack(s.ts, s.mid, n, 0, s.compra, s.venda))

    for s in replay.snapshots:
        for lado, preco10, vol in s.celulas:
            if not 0 <= vol <= 0xFFFF:
                raise ValueError(f"volume {vol} fora de u16")
            partes.append(CELULA.pack(int(lado), int(vol), int(preco10)))

    for t in replay.trades:
        motivo = t.motivo.encode("utf-8")[:_MOTIVO_MAX]
        partes.append(_TRADE.pack(t.entrada, t.saida, t.direcao, t.pnl, t.risco,
                                  t.abre, t.fecha, t.dur, t.ordem))
        partes.append(struct.pack("<I", len(motivo)) + motivo)

    for p in replay.perfil:
        partes.append(_PERFIL.pack(p.ts, p.poc, len(p.hvn), len(p.lvn)))
        if p.hvn:
            partes.append(struct.pack(f"<{len(p.hvn)}i", *p.hvn))
        if p.lvn:
            partes.append(struct.pack(f"<{len(p.lvn)}i", *p.lvn))

    blob = b"".join(partes)
    tmp = destino.with_suffix(destino.suffix + ".tmp")
    tmp.write_bytes(blob)
    os.replace(tmp, destino)
    return len(blob)


def ler(caminho: str | Path) -> Replay:
    """Lê um `.wbr` de volta. Usado no teste de ida-e-volta."""
    dados = Path(caminho).read_bytes()
    if len(dados) < HEADER.size:
        raise ValueError("arquivo menor que o header")

    (magic, versao, _flags, n_snap, n_cel, n_trade, n_perfil,
     _pmin, _pmax, off_snap, off_cel, _ts0, _ts1, off_trade, off_perf,
     _r0, _r1) = HEADER.unpack_from(dados, 0)

    if magic != MAGIC:
        raise ValueError(f"magic inválido: {magic:#x}")
    if versao != VERSAO:
        raise ValueError(f"versão {versao} não suportada (esperado {VERSAO})")

    snapshots: list[Snapshot] = []
    pos = off_snap
    for _ in range(n_snap):
        ts, mid, n, _pad, compra, venda = SNAPSHOT.unpack_from(dados, pos)
        snapshots.append(Snapshot(ts=ts, mid=mid, compra=compra, venda=venda,
                                  celulas=[]))
        pos += SNAPSHOT.size

    pos = off_cel
    contadores = []
    p = off_snap
    for _ in range(n_snap):
        contadores.append(SNAPSHOT.unpack_from(dados, p)[2])
        p += SNAPSHOT.size

    for s, n in zip(snapshots, contadores):
        for _ in range(n):
            lado, vol, preco10 = CELULA.unpack_from(dados, pos)
            s.celulas.append((lado, preco10, vol))
            pos += CELULA.size

    trades: list[Trade] = []
    pos = off_trade
    for _ in range(n_trade):
        entrada, saida, direcao, pnl, risco, abre, fecha, dur, ordem = \
            _TRADE.unpack_from(dados, pos)
        pos += _TRADE.size
        (n_mot,) = struct.unpack_from("<I", dados, pos)
        pos += 4
        motivo = dados[pos:pos + n_mot].decode("utf-8")
        pos += n_mot
        trades.append(Trade(entrada=entrada, saida=saida, direcao=direcao,
                            pnl=pnl, risco=risco, abre=abre, fecha=fecha,
                            dur=dur, ordem=ordem, motivo=motivo))

    perfil: list[PontoPerfil] = []
    pos = off_perf
    for _ in range(n_perfil):
        ts, poc, n_hvn, n_lvn = _PERFIL.unpack_from(dados, pos)
        pos += _PERFIL.size
        hvn = list(struct.unpack_from(f"<{n_hvn}i", dados, pos)) if n_hvn else []
        pos += 4 * n_hvn
        lvn = list(struct.unpack_from(f"<{n_lvn}i", dados, pos)) if n_lvn else []
        pos += 4 * n_lvn
        perfil.append(PontoPerfil(ts=ts, poc=poc, hvn=hvn, lvn=lvn))

    return Replay(snapshots=snapshots, trades=trades, perfil=perfil)
