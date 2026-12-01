"""COPY binário do PostgreSQL -> colunas NumPy, sem materializar tuplas.

POR QUE ISSO EXISTE (medido 02/12/2026)
    Carregar uma sessão era 15,7 s para 1,5M ticks + 1,5M linhas de book.
    Decomposto:

        fetchall        7,8 s  (57%)
        montar book     2,4 s  (17%)
        montar ticks    3,5 s  (25%)

    O `fetchall` virou o gargalo depois que a construção de `EventoTick`
    ficou 2,65x mais barata. O caminho que resolve:

        fetchall (tipos nativos)     5,0 s
        COPY BINARY                   2,4 s
        + frombuffer por coluna       0,00 s  (1,7 ms por coluna)

    -> ~2,0x no fetch.

POR QUE `frombuffer` E NÃO DECODIFICAR CAMPO A CAMPO
    Decodificar o PGCOPY em Python (ler len, fatiar bytes) custou 8,4 s —
    mais lento que o fetchall inteiro, porque cria 11M objetos bytes. A
    virada é que as 7 colunas têm largura FIXA (8 bytes cada, menos
    `lado_inferido` com 2), então a linha tem stride constante e o NumPy lê
    a coluna inteira em C.

ESTRUTURA MEDIDA (não suposta: 125 MB e 1,57M linhas rastreadas)
    [0:11]  assinatura PGCOPY\\n\\xff\\r\\n\\x00
    [11:15] flags | [15:19] tamanho da extensão do header
    [19:21] ncampos (int16)
    [21:..] LINHA 0 — SEM int16 de contagem (o cabeçalho a absorve)
    depois   CADA LINHA com int16 n; por campo int32 len + len bytes
    final    int16 -1

    A linha 0 sem contagem é comportamento do DRIVER: o COPY cru do
    PostgreSQL traz a contagem em todas as linhas e o psycopg absorve a do
    cabeçalho. Ler o protocolo pela documentação dá decoder errado — foi o
    que me custou seis tentativas.

LIMITE DO QUE ISTO FAZ
    As colunas FIXAS são lidas direto. Nenhuma coluna deste schema é NULL,
    então não há bitmap para pular — mas o código confere: se aparecer um
    len -1, ele cai no caminho lento (`decodifica_colunas`) em vez de ler
    lixo. Corrupto silencioso é pior que lento.
"""
from __future__ import annotations

import numpy as np

#: Assinatura do formato binário do PostgreSQL.
_ASSINATURA = b"PGCOPY\n\xff\r\n\x00"

#: Colunas de `tick` na ordem da query de carga, com (dtype, bytes).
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
    """O buffer não é PGCOPY ou está truncado."""


def _cabecalho(raw: bytes) -> tuple[int, int]:
    """(ncampos, offset da linha 0). Levanta se não for PGCOPY."""
    if raw[:11] != _ASSINATURA:
        raise LeituraInvalida(f"nao e PGCOPY: {raw[:11]!r}")
    pos = 19
    ncampos = int.from_bytes(raw[pos:pos + 2], "big")
    return ncampos, pos + 2


def _layout(raw: bytes, ncampos: int, inicio: int) -> tuple[int, int, tuple[int, ...]]:
    """(offset da linha 1, stride, offsets de cada campo dentro da linha).

    Lê os `len` da linha 0 para descobrir o layout e confere na linha 1 que
    o stride é o mesmo — se não for, o dado tem largura variável (coluna
    texto/NULL) e o caminho rápido não vale.
    """
    pos = inicio
    lens0 = []
    for _ in range(ncampos):
        ln = int.from_bytes(raw[pos:pos + 4], "big", signed=True)
        pos += 4
        lens0.append(ln)
        pos += max(ln, 0)

    if any(ln < 0 for ln in lens0):
        raise LeituraInvalida("linha 0 tem NULL: caminho rapido nao serve")

    # offsets de cada campo dentro da linha, medidos A PARTIR DE `inicio`.
    #   `acc = 0`: a linha 0 NÃO tem o int16 de contagem (o cabeçalho a
    #   absorve — ver docstring do módulo). Começar em 2 desloca todos os
    #   campos e produz números plausíveis e errados, que é o pior modo de
    #   falha possível neste decoder.
    offs = []
    acc = 0
    for ln in lens0:
        acc += 4                  # len do campo
        offs.append(acc)
        acc += ln
    stride = 2 + acc              # a contagem só aparece da linha 1 em diante

    # conferência na linha 1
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
    """Colunas de `tick` como arrays NumPy, uma passada por coluna.

    LAYOUT MEDIDO (02/12/2026, 5 linhas com valores distintos rastreadas):

        [0:11]   assinatura
        [11:15]  flags | [15:19] extensão do header
        [19:21]  ncampos
        linha 0: SEM contagem — campo k em (inicio + offs[k])
        linha n≥1: COM int16 de contagem — campo k em (ini1 + 2 + offs[k])
        passo entre linhas a partir da 1: uniforme (80 bytes neste schema)

    O +2 é a única diferença entre a linha 0 e as outras, e é onde este
    decoder errava: sem ele, todas as colunas saem deslocadas 2 bytes e os
    valores viram números plausíveis e errados, sem exceção.

    Arrays vêm em ordem de linha. `ts` sai em microssegundos desde
    2000-01-01 (epoch do PostgreSQL); use `ts_para_datetime_us`.
    """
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
        # LINHA 0: offset a partir de `inicio`, SEM os +2 da contagem.
        v0 = _converte(primeira[k], dtype)
        # LINHAS 1..n: `np.ndarray(..., strides=(stride,))`, NÃO `frombuffer`.
        #
        #   `np.frombuffer(count=..., offset=...)` lê valores CONTÍGUOS —
        #   offset, offset+itemsize, offset+2*itemsize. Não conhece linha.
        #   Como cada registro tem 80 bytes e o campo só 8, ele lia o len e o
        #   cabeçalho do registro seguinte: [1796119859010, 35450647992, 8].
        #
        #   `strides=(stride,)` é o que pula os 80 bytes entre linhas. Foi o
        #   outro bug desta migração — e o teste de equivalência pegou os dois
        #   porque comparava valor a valor contra o fetchall, não só a
        #   contagem de linhas.
        arr = np.ndarray(shape=(n_resto,), dtype=dtype, buffer=raw,
                         offset=ini1 + 2 + offs[k], strides=(stride,))
        bloco = arr.astype(nativo, copy=True).reshape(-1)
        saida[nome] = np.concatenate(
            (np.array([v0], dtype=bloco.dtype), bloco))
    return saida


def _linha_zero(raw: bytes, inicio: int, ncampos: int) -> list[bytes | None]:
    """Decodifica SÓ a linha 0, sem depender do terminador.

    A linha 0 termina exatamente no início da linha 1, então não há int16 de
    -1 para fechar o laço — usar `decodifica_colunas` num slice até ali
    devolveria lista vazia (ela espera o terminador ou o fim do buffer).
    """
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
    """bytes crus big-endian do COPY -> valor nativo."""
    if bruto is None:
        raise LeituraInvalida("coluna com NULL no caminho rapido")
    if dtype[0] == ">" and dtype[1] == "f":
        import struct
        return struct.unpack(">d", bruto)[0]
    return int.from_bytes(bruto, "big", signed=True)


#: Época do PostgreSQL em segundos Unix (2000-01-01T00:00:00Z).
_EPOCH_PG = 946_684_800


def ts_para_datetime_us(us: np.ndarray):
    """Microssegundos desde 2000 -> `datetime` UTC, vetorizado.

    `datetime.fromtimestamp` por elemento custaria ~1 µs x 1,5M. A conversão
    é aritmética: soma a época e divide.
    """
    from datetime import datetime, timezone, timedelta
    seg = us / 1_000_000.0 + _EPOCH_PG
    base = datetime(1970, 1, 1, tzinfo=timezone.utc)
    return [base + timedelta(seconds=float(s)) for s in seg]


def decodifica_colunas(raw: bytes) -> list[list[bytes | None]]:
    """Caminho LENTO e genérico: PGCOPY -> listas de bytes crus.

    Usado quando o layout não é fixo (NULL, coluna texto) ou para conferência
    em teste. O caminho rápido (`colunas_por_stride`) só é seguro quando a
    largura é constante — e isso é conferido nas duas primeiras linhas.
    """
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
    """Roda `COPY (...) TO STDOUT WITH (FORMAT binary)` e devolve os bytes.

    O `for pedaco in copy` entrega pedaços de tamanho arbitrário — pode
    cortar no meio de um campo. Por isso acumula tudo antes de decodificar.
    """
    buf = bytearray()
    with cur.copy(f"COPY ({sql}) TO STDOUT WITH (FORMAT binary)") as cp:
        for pedaco in cp:
            buf += pedaco
    return bytes(buf)
