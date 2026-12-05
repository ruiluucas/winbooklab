"""A paginação da fita: lote cheio deixa de ser perda silenciosa.

O DEFEITO (medido 05/12/2026)
    `COUNT_TICKS = 600` foi calibrado com o feed BTG (p50 544/s). A Clear
    entrega 1.250.606 ticks na sessão de 04/12, com picos acima de 600/s.

    `copy_ticks_from` devolve os MAIS ANTIGOS a partir de `desde`. Com teto de
    600, a rajada fazia o MT5 devolver 600 e o resto ficava no fim da lista,
    invisível. Resultado no banco: 227.980 de 1.250.606 linhas = **18,2%**.

    A saturação era DETECTADA (`lotes_saturados += 1`) e não recuperada — o
    próprio comentário admitia: "detecção sem paginação ainda não recupera o
    excedente".

O QUE ESTES TESTES EXIGEM
    Lote cheio tem de gerar pedido do resto, a partir do último `time_msc`, e
    parar quando o lote vem curto. Sem laço infinito quando a fonte repete o
    mesmo conjunto.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.adaptadores import mt5 as M  # noqa: E402


def linha(msc: int, last: float = 100.0) -> tuple:
    """Tupla canônica: (time, bid, ask, last, volume, time_msc, flags, vol_real)."""
    return (msc // 1000, last, last + 5.0, last, 1.0, msc, 56, 1.0)


class ClienteFalso:
    """Responde `copy_ticks_from(desde, count, flags)` como o MT5 real.

    Devolve os ticks MAIS ANTIGOS a partir de `desde` (segundos), limitado a
    `count`. É exatamente esse comportamento que fazia a rajada perder o fim.
    """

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
    """1.800 ticks num segundo, teto 600: os 3 lotes têm de chegar."""
    msc0 = 1796378400000
    # 1800 ticks espalhados em 1 segundo (1 ms cada 1,8 tick)
    ticks = [linha(msc0 + i) for i in range(1800)]
    cli = ClienteFalso(ticks, count=M.COUNT_TICKS)
    f = _fonte(cli)

    saida = f.ler_ticks_janela(msc0 // 1000, count=None)

    assert len(saida) == 1800, (
        f"chegaram {len(saida)} de 1800. Sem paginacao, o teto de "
        f"{M.COUNT_TICKS} devolve so o inicio da rajada e o fim se perde — "
        f"foi o que deixou 82% da fita de fora. pedidos={cli.pedidos}")
    # Tem de ter pedido mais de uma vez.
    assert len(cli.pedidos) > 1, "nao paginou: fez um pedido so"


def test_paginacao_avanca_no_ultimo_time_msc(monkeypatch):
    """Rajada que passa de PAGINA_COUNT faz a pagina seguinte avancar."""
    msc0 = 1796378400000
    # 2 x PAGINA_COUNT ticks no primeiro segundo: a primeira pagina enche
    # (5.000) e ainda falta — so entao a paginacao tem o que avancar.
    n = M.PAGINA_COUNT * 2
    ticks = [linha(msc0 + i) for i in range(n)]
    cli = ClienteFalso(ticks, count=M.COUNT_TICKS)
    f = _fonte(cli)

    saida = f.ler_ticks_janela(msc0 // 1000, count=None)

    assert len({t[5] for t in saida}) == n, (
        f"perdeu time_msc distintos: {len({t[5] for t in saida})} de {n}")
    # `pedidos` guarda (desde_s, count).
    assert cli.pedidos[0][0] == msc0 // 1000, (
        f"o primeiro pedido nao partiu do segundo pedido: {cli.pedidos[0]}")
    # A pagina de recuperacao pede mais que o poll normal — e o ponto.
    assert any(p[1] == M.PAGINA_COUNT for p in cli.pedidos[1:]), (
        f"pagina nao pediu PAGINA_COUNT: {cli.pedidos}")


def test_lote_curto_nao_pagina(monkeypatch):
    """Um poll normal (menos que o teto) faz UM pedido so."""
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
    """Ponte muda devolvendo sempre o mesmo lote cheio: para e conta."""

    class ClienteTeimoso(ClienteFalso):
        def copy_ticks_from(self, desde_s, count=None, flags=None, **_):
            self.pedidos.append(desde_s)
            n = count or self.count
            # Ignora `desde_s`: devolve SEMPRE o mesmo conjunto cheio.
            return self.ticks[:n]

    msc0 = 1796378400000
    ticks = [linha(msc0 + i) for i in range(M.COUNT_TICKS)]
    cli = ClienteTeimoso(ticks, count=M.COUNT_TICKS)
    f = _fonte(cli)

    saida = f.ler_ticks_janela(msc0 // 1000, count=None)

    # Nao pode rodar para sempre: no maximo PAGINAS_MAX + 1 pedidos.
    assert len(cli.pedidos) <= M.PAGINAS_MAX + 1, (
        f"{len(cli.pedidos)} pedidos: a paginacao entrou em laco com uma "
        f"fonte que devolve o mesmo conjunto")
    # E a perda continua OBSERVAVEL.
    assert f.lotes_saturados >= 1, (
        "lote cheio sem progresso tem de contar em lotes_saturados — senao a "
        "perda volta a ser silenciosa, que era o defeito original")
    assert len(saida) >= M.COUNT_TICKS


def test_paginacao_tem_teto_de_paginas():
    """`PAGINAS_MAX` existe e e finito — sem ele, fonte patologica pendura."""
    assert isinstance(M.PAGINAS_MAX, int) and M.PAGINAS_MAX >= 1
    assert M.SATURACAO_LOTE == M.COUNT_TICKS
