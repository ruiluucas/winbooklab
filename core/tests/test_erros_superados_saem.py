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

    def __init__(self, rotulo: str, estado: _Estado):
        self.aplica = type("A", (), {"estado": estado})()
        self.fonte = None
        self.parar_ev = threading.Event()
        self.falhas = 0
        self._espera_reconexao = 1.0
        self.rotulo = rotulo

    def run(self):        # pragma: no cover - nunca chamado
        raise AssertionError("teste nao inicia a thread")

def test_sucesso_limpa_o_proprio_erro():
    est = _Estado()
    t = _LeitorFalso("tick", est)
    t._registra_erro("tick: copy_ticks_from no Wine: result expired")
    assert len(est.erros) == 1

    t._sucesso()
    assert est.erros == [], (
        "erro de tick sobreviveu a uma leitura boa — e o aviso que ficava fixo")

def test_sucesso_de_um_fluxo_nao_esconde_o_erro_do_outro():
    est = _Estado()
    t_tick = _LeitorFalso("tick", est)
    t_book = _LeitorFalso("book", est)
    t_tick._registra_erro("tick: result expired")
    t_book._registra_erro("book: result expired")

    t_tick._sucesso()

    assert est.erros == ["book: result expired"], (
        f"erro do book foi apagado pelo sucesso do tick: {est.erros}")
    t_book._sucesso()
    assert est.erros == []

def test_erro_que_persiste_volta_a_aparecer():
    est = _Estado()
    t = _LeitorFalso("tick", est)
    t._registra_erro("tick: result expired")
    t._sucesso()
    assert est.erros == []
    t._registra_erro("tick: result expired")
    assert est.erros == ["tick: result expired"]

def test_sucesso_sem_erro_nao_quebra():
    est = _Estado()
    t = _LeitorFalso("book", est)
    t._sucesso()
    assert est.erros == []

def test_sucesso_zera_falhas_e_backoff():
    est = _Estado()
    t = _LeitorFalso("tick", est)
    t.falhas = 7
    t._espera_reconexao = 9.5
    t._sucesso()
    assert t.falhas == 0
    assert t._espera_reconexao < 9.5
