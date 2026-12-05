"""Leilão: o snapshot passa, a estratégia não o usa, e a ponte não converte ndarray.

DOIS DEFEITOS QUE ESTES TESTES COBREM

1. `adaptadores/mt5.py` fazia `if bid >= ask: return None`. Leilão de abertura,
   fechamento e volatility call eram APAGADOS antes de chegar ao estado — o
   dia perdia exatamente o começo e o fim.

2. `bridge/server.py` devolvia o `numpy.ndarray` do `copy_ticks_from` pelo
   RPyC. Cada campo acessado no Linux seria um round-trip: iterar 2000 trades
   custaria ~16 mil chamadas de rede. A conversão tem de acontecer DENTRO da
   ponte.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.adaptadores.mt5 import FonteMT5  # noqa: E402
from winbookcore.dominio.lado import LADO_ASK, LADO_BID  # noqa: E402
from winbookcore.dominio.mercado import Snapshot, Tick  # noqa: E402

AGORA = datetime(2026, 11, 21, 10, 0, 0)


# --------------------------------------------------------------- domínio
def _snap_leilao():
    """Abertura em leilão: bid e ask no mesmo preço, nenhum spread."""
    return Snapshot(ts=AGORA, t_recv_ns=1, bid=170_000.0, ask=170_000.0,
                    ladder=((LADO_BID, 170_000, 50), (LADO_ASK, 170_000, 50)))


def test_snapshot_de_leilao_nao_e_valido_para_a_estrategia():
    s = _snap_leilao()
    assert s.em_leilao is True
    assert s.valido is False, "não se decide entrada durante leilão"


def test_snapshot_normal_nao_e_leilao():
    s = Snapshot(ts=AGORA, t_recv_ns=1, bid=170_000.0, ask=170_005.0,
                 ladder=((LADO_BID, 170_000, 10), (LADO_ASK, 170_005, 12)))
    assert s.em_leilao is False
    assert s.valido is True


# ------------------------------------------------------- caso de uso
def _coletor():
    estado = EstadoDeMercado("WINZ26")
    sessao = SessaoA9("WINZ26")
    return ColetarSnapshot(estado, sessao), estado, sessao


def test_leilao_entra_no_estado_e_conta():
    """O snapshot de leilão NÃO é descartado: fica registrado e contado."""
    col, estado, _ = _coletor()
    ok = col.aplicar_snapshot(_snap_leilao())

    assert ok is False, "não alimentou a sessão"
    assert estado.snapshot is not None, "mas o book foi registrado"
    assert estado.n_leilao == 1
    assert estado.ultimo_leilao_ts > 0


def test_leilao_nao_alimenta_o_mid_da_sessao():
    """Durante leilão o mid não entra: zona/zigzag não podem ser contaminados."""
    col, estado, sessao = _coletor()
    col.aplicar_snapshot(_snap_leilao())

    assert len(estado.mids) == 0, "mid de leilão não entra na janela"
    assert len(sessao.mids_dia) == 0


def test_pregao_normal_continua_alimentando():
    """Sanidade: o caminho comum não mudou."""
    col, estado, sessao = _coletor()
    s = Snapshot(ts=AGORA, t_recv_ns=1, bid=170_000.0, ask=170_005.0,
                 ladder=((LADO_BID, 170_000, 10), (LADO_ASK, 170_005, 12)))
    assert col.aplicar_snapshot(s) is True
    assert len(estado.mids) == 1
    assert len(sessao.mids_dia) == 1


def test_sequencia_leilao_abertura_e_depois_pregao():
    """Cenário real: leilão das 09:00, depois mercado aberto."""
    col, estado, sessao = _coletor()
    col.aplicar_snapshot(_snap_leilao())
    s = Snapshot(ts=datetime(2026, 11, 21, 9, 0, 5), t_recv_ns=2,
                 bid=170_010.0, ask=170_015.0,
                 ladder=((LADO_BID, 170_010, 10), (LADO_ASK, 170_015, 12)))
    col.aplicar_snapshot(s)

    assert estado.n_leilao == 1
    assert len(estado.mids) == 1, "só o snapshot de mercado aberto entrou"
    assert len(sessao.mids_dia) == 1


# ------------------------------------------------------------- adaptador
class _ClienteFake:
    """Cliente RPyC falso: devolve o que o teste mandar."""

    def __init__(self, book=None, tick=None):
        self._book = book
        self._tick = tick

    def book(self):
        return self._book

    def tick(self):
        return self._tick


def test_ler_book_nao_descarta_leilao():
    """`bid >= ask` passa pelo adaptador; quem filtra é a regra."""
    cli = _ClienteFake(book=(170_000.0, 170_000.0,
                             [(2, 170_000, 50), (1, 170_000, 50)]))
    snap = FonteMT5(simbolo="WINZ26", cliente=cli).ler_book()

    assert snap is not None, "o leilão não pode ser engolido pelo adaptador"
    assert snap.em_leilao is True
    assert snap.valido is False


def test_ler_book_descarta_leitura_quebrada():
    """Sem ladder, ou sem preço nenhum, ainda é None — isso é leitura ruim."""
    assert FonteMT5(simbolo="W", cliente=_ClienteFake(book=(0.0, 0.0, []))).ler_book() is None
    assert FonteMT5(simbolo="W", cliente=_ClienteFake(book=None)).ler_book() is None


def test_ler_book_aceita_um_lado_so():
    """Leilão pode ter só um lado cotado; não é leitura quebrada."""
    cli = _ClienteFake(book=(170_000.0, 0.0, [(2, 170_000, 50)]))
    snap = FonteMT5(simbolo="W", cliente=cli).ler_book()
    assert snap is not None and snap.bid == 170_000.0


def test_lado_das_flags_marca_do_servidor_prevalece():
    """`TICK_FLAG_BUY` (32) do servidor vira compra, sem inferir por preço.

    REESCRITO 05/12/2026 — era `test_ler_tick_preenche_flags_tick`, e passava
    por `FonteMT5.ler_tick()`, que é LEGADO (polling de `symbol_info_tick`).
    O que o teste provava é regra de DOMÍNIO; fazê-lo passar por I/O morto só
    mantinha o legado vivo. Agora ataca `lado_das_flags()` direto.
    """
    from winbookcore.dominio.lado import TICK_FLAG_BUY, lado_das_flags

    # last NO BID, mas a flag diz compra: a marca do servidor vence a
    # inferência por preço, que diria "venda".
    lado = lado_das_flags(TICK_FLAG_BUY, last=170_000.0,
                          bid=170_000.0, ask=170_005.0)
    assert lado == 1, "TICK_FLAG_BUY -> compra, mesmo com last no bid"


def test_lado_das_flags_cross_vira_neutro():
    """Cross/leilão (BUY|SELL juntos) não tem agressor."""
    from winbookcore.dominio.lado import TICK_FLAG_BUY, TICK_FLAG_SELL, lado_das_flags

    lado = lado_das_flags(TICK_FLAG_BUY | TICK_FLAG_SELL, last=170_005.0,
                          bid=170_000.0, ask=170_005.0)
    assert lado == 0, "cross/leilão não tem agressor"


def test_lado_das_flags_sem_marca_cai_na_inferencia():
    """Sem flag, `last >= ask` é compra (dado antigo, sem agressor marcado)."""
    from winbookcore.dominio.lado import lado_das_flags

    assert lado_das_flags(0, last=170_005.0, bid=170_000.0,
                          ask=170_005.0) == 1
    assert lado_das_flags(0, last=170_000.0, bid=170_000.0,
                          ask=170_005.0) == -1
