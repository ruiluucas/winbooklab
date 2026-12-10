from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.adaptadores import mt5 as M  # noqa: E402

def linha(msc: int, last: float = 100.0) -> tuple:
    return (msc // 1000, last, last + 5.0, last, 1.0, msc, 56, 1.0)

class ClienteFalso:

    def __init__(self, ticks, count):
        self.ticks = sorted(ticks, key=lambda t: t[5])
        self.count = count
        self.pedidos: list[tuple[int, int | None]] = []

    def copy_ticks_from(self, desde_s, count=None, flags=None, **_):
        self.pedidos.append((desde_s, count))
        n = count or self.count
        alvo = [t for t in self.ticks if t[5] >= desde_s * 1000]
        return alvo[:n]

def _fonte(cli):
    f = M.FonteMT5.__new__(M.FonteMT5)
    f._c = cli
    f.ultimo_rtt_ns = 0
    f.lotes_saturados = 0
    f.ultimo_lote = 0
    return f

def test_lote_cheio_pagina_e_recupera_o_excedente(monkeypatch):
    msc0 = 1796378400000
    ticks = [linha(msc0 + i) for i in range(1800)]
    cli = ClienteFalso(ticks, count=M.COUNT_TICKS)
    f = _fonte(cli)

    saida = f.ler_ticks_janela(msc0 // 1000, count=None)

    assert len(saida) == 1800, (
        f"chegaram {len(saida)} de 1800. Sem paginacao, o teto de "
        f"{M.COUNT_TICKS} devolve so o inicio da rajada e o fim se perde — "
        f"foi o que deixou 82% da fita de fora. pedidos={cli.pedidos}")
    assert len(cli.pedidos) > 1, "nao paginou: fez um pedido so"

def test_paginacao_avanca_no_ultimo_time_msc(monkeypatch):
    msc0 = 1796378400000
    n = M.PAGINA_COUNT * 2
    ticks = [linha(msc0 + i) for i in range(n)]
    cli = ClienteFalso(ticks, count=M.COUNT_TICKS)
    f = _fonte(cli)

    saida = f.ler_ticks_janela(msc0 // 1000, count=None)

    assert len({t[5] for t in saida}) == n, (
        f"perdeu time_msc distintos: {len({t[5] for t in saida})} de {n}")
    assert cli.pedidos[0][0] == msc0 // 1000, (
        f"o primeiro pedido nao partiu do segundo pedido: {cli.pedidos[0]}")
    assert any(p[1] == M.PAGINA_COUNT for p in cli.pedidos[1:]), (
        f"pagina nao pediu PAGINA_COUNT: {cli.pedidos}")

def test_lote_curto_nao_pagina(monkeypatch):
    msc0 = 1796378400000
    ticks = [linha(msc0 + i) for i in range(50)]
    cli = ClienteFalso(ticks, count=M.COUNT_TICKS)
    f = _fonte(cli)

    saida = f.ler_ticks_janela(msc0 // 1000, count=None)

    assert len(saida) == 50
    assert len(cli.pedidos) == 1, (
        f"paginar um lote curto gasta round-trip a toa: {cli.pedidos}")
    assert f.lotes_saturados == 0

def test_fonte_que_repete_o_mesmo_lote_nao_entra_em_laco(monkeypatch):

    class ClienteTeimoso(ClienteFalso):
        def copy_ticks_from(self, desde_s, count=None, flags=None, **_):
            self.pedidos.append(desde_s)
            n = count or self.count
            return self.ticks[:n]

    msc0 = 1796378400000
    ticks = [linha(msc0 + i) for i in range(M.COUNT_TICKS)]
    cli = ClienteTeimoso(ticks, count=M.COUNT_TICKS)
    f = _fonte(cli)

    saida = f.ler_ticks_janela(msc0 // 1000, count=None)

    assert len(cli.pedidos) <= M.PAGINAS_MAX + 1, (
        f"{len(cli.pedidos)} pedidos: a paginacao entrou em laco com uma "
        f"fonte que devolve o mesmo conjunto")
    assert f.lotes_saturados >= 1, (
        "lote cheio sem progresso tem de contar em lotes_saturados — senao a "
        "perda volta a ser silenciosa, que era o defeito original")
    assert len(saida) >= M.COUNT_TICKS

def test_paginacao_tem_teto_de_paginas():
    assert isinstance(M.PAGINAS_MAX, int) and M.PAGINAS_MAX >= 1
    assert M.SATURACAO_LOTE == M.COUNT_TICKS
