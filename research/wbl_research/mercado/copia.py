from __future__ import annotations

import numpy as np

_ASSINATURA = b"PGCOPY\n\xff\r\n\x00"

_TICK_COLS = (
    ("ts", ">i8"),
    ("time_msc", ">i8"),
    ("bid", ">f8"),
    ("ask", ">f8"),
    ("last", ">f8"),
    ("volume", ">f8"),
    ("lado", ">i2"),
)

class LeituraInvalida(ValueError):
    pass

def _cabecalho(raw: bytes) -> tuple[int, int]:
    if raw[:11] != _ASSINATURA:
        raise LeituraInvalida(f"nao e PGCOPY: {raw[:11]!r}")
    pos = 19
    ncampos = int.from_bytes(raw[pos:pos + 2], "big")
    return ncampos, pos + 2

def _layout(raw: bytes, ncampos: int, inicio: int) -> tuple[int, int, tuple[int, ...]]:
    pos = inicio
    lens0 = []
    for _ in range(ncampos):
        ln = int.from_bytes(raw[pos:pos + 4], "big", signed=True)
        pos += 4
        lens0.append(ln)
        pos += max(ln, 0)

    if any(ln < 0 for ln in lens0):
        raise LeituraInvalida("linha 0 tem NULL: caminho rapido nao serve")

    offs = []
    acc = 0
    for ln in lens0:
        acc += 4
        offs.append(acc)
        acc += ln
    stride = 2 + acc

    if pos + 2 + 4 * ncampos > len(raw):
        raise LeituraInvalida("buffer curto demais para conferir o stride")
    n1 = int.from_bytes(raw[pos:pos + 2], "big", signed=True)
    if n1 != ncampos:
        raise LeituraInvalida(f"linha 1 com {n1} campos, esperado {ncampos}")
    p = pos + 2
    lens1 = []
    for _ in range(ncampos):
        ln = int.from_bytes(raw[p:p + 4], "big", signed=True)
        p += 4
        lens1.append(ln)
        p += max(ln, 0)
    if tuple(lens1) != tuple(lens0):
        raise LeituraInvalida(
            f"largura variavel: linha0={lens0} linha1={lens1}. "
            f"Nao e layout fixo — use decodifica_colunas.")

    return pos, stride, tuple(offs)

def colunas_por_stride(raw: bytes, ncampos: int = 7) -> dict[str, np.ndarray]:
    nc, inicio = _cabecalho(raw)
    if nc != ncampos:
        raise LeituraInvalida(f"{nc} colunas, esperado {ncampos}")
    if len(_TICK_COLS) != ncampos:
        raise LeituraInvalida("tabela de colunas fora de sincronia com a query")

    ini1, stride, offs = _layout(raw, nc, inicio)
    n_resto = (len(raw) - ini1) // stride
    if n_resto <= 0:
        raise LeituraInvalida("buffer sem linhas completas a partir da linha 1")

    primeira = _linha_zero(raw, inicio, nc)

    saida: dict[str, np.ndarray] = {}
    for k, (nome, dtype) in enumerate(_TICK_COLS):
        nativo = dtype[1:] if dtype[0] in "<>" else dtype
        v0 = _converte(primeira[k], dtype)
        arr = np.ndarray(shape=(n_resto,), dtype=dtype, buffer=raw,
                         offset=ini1 + 2 + offs[k], strides=(stride,))
        bloco = arr.astype(nativo, copy=True).reshape(-1)
        saida[nome] = np.concatenate(
            (np.array([v0], dtype=bloco.dtype), bloco))
    return saida

def _linha_zero(raw: bytes, inicio: int, ncampos: int) -> list[bytes | None]:
    pos = inicio
    campos: list[bytes | None] = []
    for _ in range(ncampos):
        ln = int.from_bytes(raw[pos:pos + 4], "big", signed=True)
        pos += 4
        if ln < 0:
            campos.append(None)
        else:
            campos.append(raw[pos:pos + ln])
            pos += ln
    return campos

def _converte(bruto: bytes, dtype: str):
    if bruto is None:
        raise LeituraInvalida("coluna com NULL no caminho rapido")
    if dtype[0] == ">" and dtype[1] == "f":
        import struct
        return struct.unpack(">d", bruto)[0]
    return int.from_bytes(bruto, "big", signed=True)

_EPOCH_PG = 946_684_800

def ts_para_datetime_us(us: np.ndarray):
    from datetime import datetime, timezone, timedelta
    seg = us / 1_000_000.0 + _EPOCH_PG
    base = datetime(1970, 1, 1, tzinfo=timezone.utc)
    return [base + timedelta(seconds=float(s)) for s in seg]

def decodifica_colunas(raw: bytes) -> list[list[bytes | None]]:
    nc, pos = _cabecalho(raw)
    colunas: list[list] = [[] for _ in range(nc)]
    total = len(raw)
    primeira = True
    while pos + 2 <= total:
        if not primeira:
            n = int.from_bytes(raw[pos:pos + 2], "big", signed=True)
            pos += 2
            if n == -1:
                break
            if n != nc:
                raise LeituraInvalida(f"linha com {n} campos, esperado {nc}")
        primeira = False
        for k in range(nc):
            ln = int.from_bytes(raw[pos:pos + 4], "big", signed=True)
            pos += 4
            colunas[k].append(raw[pos:pos + ln] if ln >= 0 else None)
            pos += max(ln, 0)
    return colunas

def copia_binaria(cur, sql: str) -> bytes:
    buf = bytearray()
    with cur.copy(f"COPY ({sql}) TO STDOUT WITH (FORMAT binary)") as cp:
        for pedaco in cp:
            buf += pedaco
    return bytes(buf)
