"""Erro superado sai do dashboard; erro que persiste fica.

POR QUE (02/12/2026 — "os dois avisos ficam fixos no dashboard")
    Medido ao vivo, com a coleta COMPLETAMENTE saudável:

        tick_ok=True  book_ok=True  idade_tick_s=0.3  n_tick=852828
        erros=["tick: copy_ticks_from no Wine: result expired",
               "book: result expired"]

    Dois avisos de um problema que já tinha passado. O operador não tinha
    como saber que eram históricos — a tela dizia que havia erro.

    A causa: `_registra_erro` acrescenta a `estado.erros` (publicada no WS),
    e NADA nunca removia. `_sucesso` zerava `falhas` e o backoff, mas
    deixava a lista intacta.

O QUE ESTES TESTES TRAVAM
    1. Sucesso limpa o erro daquele fluxo.
    2. Sucesso de um fluxo NÃO esconde o erro do outro — se o Book ainda
       falha, o aviso dele tem de continuar na tela.
    3. Erro que persiste volta a aparecer (nada é escondido para sempre).
    4. Sem erro, o sucesso não quebra nada.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "python"))

from winbookcore.adaptadores.coletor import _Leitor  # noqa: E402


class _Estado:
    def __init__(self):
        self.erros: list[str] = []


class _LeitorFalso(_Leitor):
    """`_Leitor` sem thread: exercita só `_sucesso`/`_registra_erro`."""

    def __init__(self, rotulo: str, estado: _Estado):
        # Não chama `Thread.__init__`: não queremos uma thread viva para
        # testar bookkeeping.
        self.aplica = type("A", (), {"estado": estado})()
        self.fonte = None
        self.parar_ev = threading.Event()
        self.falhas = 0
        self._espera_reconexao = 1.0
        self.rotulo = rotulo

    def run(self):        # pragma: no cover - nunca chamado
        raise AssertionError("teste nao inicia a thread")


def test_sucesso_limpa_o_proprio_erro():
    """O caso que motivou: erro de tick sai quando o tick volta a ler bem."""
    est = _Estado()
    t = _LeitorFalso("tick", est)
    t._registra_erro("tick: copy_ticks_from no Wine: result expired")
    assert len(est.erros) == 1

    t._sucesso()
    assert est.erros == [], (
        "erro de tick sobreviveu a uma leitura boa — e o aviso que ficava fixo")


def test_sucesso_de_um_fluxo_nao_esconde_o_erro_do_outro():
    """Book continuar falhando tem de continuar VISÍVEL.

    Limpar a lista inteira seria a correção errada: o Tick lendo bem não diz
    nada sobre o Book, e apagar o aviso dele esconderia uma falha real.
    """
    est = _Estado()
    t_tick = _LeitorFalso("tick", est)
    t_book = _LeitorFalso("book", est)
    t_tick._registra_erro("tick: result expired")
    t_book._registra_erro("book: result expired")

    t_tick._sucesso()          # tick voltou; book ainda nao

    assert est.erros == ["book: result expired"], (
        f"erro do book foi apagado pelo sucesso do tick: {est.erros}")
    t_book._sucesso()
    assert est.erros == []


def test_erro_que_persiste_volta_a_aparecer():
    """Limpar no sucesso não pode significar esconder falha recorrente."""
    est = _Estado()
    t = _LeitorFalso("tick", est)
    t._registra_erro("tick: result expired")
    t._sucesso()
    assert est.erros == []
    # falha de novo DEPOIS do sucesso: mesmo texto, tem de reaparecer
    t._registra_erro("tick: result expired")
    assert est.erros == ["tick: result expired"]


def test_sucesso_sem_erro_nao_quebra():
    est = _Estado()
    t = _LeitorFalso("book", est)
    t._sucesso()
    assert est.erros == []


def test_sucesso_zera_falhas_e_backoff():
    """O comportamento original, que não pode regredir na correção."""
    est = _Estado()
    t = _LeitorFalso("tick", est)
    t.falhas = 7
    t._espera_reconexao = 9.5
    t._sucesso()
    assert t.falhas == 0
    assert t._espera_reconexao < 9.5
