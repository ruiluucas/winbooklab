"""Testes do replay: ausência de lookahead é estrutural, não prometida."""
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wbl_research.mercado.replay import (  # noqa: E402
    AberturaSessao, EventoBook, EventoTick, FechaSessao, intercalar,
)

T0 = datetime(2026, 11, 18, 10, 0, 0)


def _book(s, mid=172_000):
    return EventoBook(ts=T0 + timedelta(seconds=s), bid=mid - 2, ask=mid + 3,
                      ladder=((2, mid - 2, 10), (1, mid + 3, 10)))


def _tick(s, veio_antes=False):
    return EventoTick(ts=T0 + timedelta(seconds=s), time_msc=int(s * 1000),
                      bid=171_998, ask=172_003, last=172_003, volume=1,
                      lado=1)


def test_nao_existe_caminho_para_o_futuro():
    """O cursor não expõe a lista: sem `dados`, sem `__getitem__`, sem peek."""
    c = intercalar([_book(0), _book(1)], [_tick(1)], "d")
    for nome in ("dados", "eventos", "lista", "peek", "olhar_frente",
                 "_restantes"):
        assert not hasattr(c, nome), f"cursor expõe {nome}: caminho p/ o futuro"
    assert not hasattr(c, "__getitem__"), "cursor permite indexar o futuro"


def test_cursor_entrega_em_ordem_cronologica():
    c = intercalar([_book(0), _book(2), _book(4)],
                   [_tick(1), _tick(3)], "d")
    eventos = [e for e in c if not isinstance(e, (AberturaSessao, FechaSessao))]
    assert len(eventos) == 5
    ts = [e.ts for e in eventos]
    assert ts == sorted(ts)


def test_tick_vem_antes_do_book_do_mesmo_instante():
    """Empate a favor do tick: o livro do mesmo ms já é PÓS-negócio.

    Usar o livro do mesmo milissegundo para decidir sobre o negócio é o
    erro clássico de lookahead em tape reading.
    """
    c = intercalar([_book(1)], [_tick(1)], "d")
    eventos = [e for e in c if not isinstance(e, (AberturaSessao, FechaSessao))]
    assert isinstance(eventos[0], EventoTick), "book veio antes do tick"
    assert isinstance(eventos[1], EventoBook)


def test_abertura_e_fechamento_delimitam_a_sessao():
    c = intercalar([_book(0), _book(5)], [], "2026-11-18")
    tudo = list(c)
    assert isinstance(tudo[0], AberturaSessao)
    assert isinstance(tudo[-1], FechaSessao)
    assert tudo[-1].sessao_id == "2026-11-18"


def test_replay_fora_de_ordem_levanta():
    """Entrada desordenada é erro, não reordenação silenciosa."""
    from wbl_research.mercado.replay import CursorDeReplay
    c = CursorDeReplay([_book(5), _book(1)], "d")
    c.proximo()
    try:
        c.proximo()
    except RuntimeError as e:
        assert "fora de ordem" in str(e)
    else:
        raise AssertionError("aceitou evento fora de ordem")


def test_sessao_vazia_e_erro_explicito():
    try:
        intercalar([], [], "d")
    except ValueError as e:
        assert "sem eventos" in str(e)
    else:
        raise AssertionError("sessão vazia passou calada")


def test_cursor_nao_pode_ser_reesgotado():
    """Depois do fim o cursor continua no fim — não reinicia sozinho."""
    c = intercalar([_book(0)], [], "d")
    list(c)
    assert c.proximo() is None
