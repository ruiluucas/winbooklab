from __future__ import annotations

import time

import pytest

from winbookcore.aplicacao.coletar_snapshot import EstadoDeMercado
from winbookcore.aplicacao.ligar_ponta import LigarPonta

class EstadoFalso(EstadoDeMercado):

    def __init__(self):
        super().__init__("WINZ26", janela_dia=None)
        self.snap_recv = None
        self.ticks = 0

    def avanca_book(self):
        self.snap_recv = time.time_ns()

    def avanca_tick(self):
        self.ticks += 1

def _vigia(estado, pausa=0.0):
    b_antes = estado.snap_recv
    t_antes = estado.ticks
    return b_antes, t_antes

class TestLeituraMuda:

    def _muda(self, estado, avanca_book=False, avanca_tick=False):
        b_antes, t_antes = _vigia(estado)
        if avanca_book:
            estado.avanca_book()
        if avanca_tick:
            estado.avanca_tick()
        b_depois, t_depois = estado.snap_recv, estado.ticks
        book_mudo = b_depois == b_antes
        tick_mudo = t_depois == t_antes
        return {"book": book_mudo, "tick": tick_mudo,
                "qualquer": book_mudo or tick_mudo,
                "algum": book_mudo and tick_mudo}

    def test_cenario1_book_cai_tick_continua(self):
        e = EstadoFalso()
        e.avanca_book()
        e.avanca_tick()
        m = self._muda(e, avanca_tick=True)
        assert m["book"] is True, "book deveria estar mudo"
        assert m["tick"] is False, "tick está chegando"
        assert m["qualquer"] is True, "houve degradação"
        assert m["algum"] is False, "NÃO pode fechar — a fita funciona"

    def test_cenario2_tick_cai_book_continua(self):
        e = EstadoFalso()
        e.avanca_book()
        e.avanca_tick()
        m = self._muda(e, avanca_book=True)
        assert m["book"] is False
        assert m["tick"] is True
        assert m["qualquer"] is True
        assert m["algum"] is False, "book sozinho não justifica fechar"

    def test_cenario3_os_dois_caem(self):
        e = EstadoFalso()
        e.avanca_book()
        e.avanca_tick()
        m = self._muda(e)
        assert m["book"] is True and m["tick"] is True
        assert m["algum"] is True, "aí sim: fechar é honesto"

    def test_tudo_fluindo_nao_acusa_nada(self):
        e = EstadoFalso()
        e.avanca_book()
        e.avanca_tick()
        m = self._muda(e, avanca_book=True, avanca_tick=True)
        assert m == {"book": False, "tick": False, "qualquer": False,
                     "algum": False}

class TestDegradado:
    def test_agrupa_nao_cria_periodo_por_checagem(self):
        e = EstadoFalso()
        for _ in range(40):
            e.registra_degradado("book")
        assert len(e.degradados) == 1
        assert e.degradados[0]["n"] == 40
        assert e.degradados[0]["qual"] == "book"

    def test_fluxo_diferente_abre_periodo_novo(self):
        e = EstadoFalso()
        e.registra_degradado("book")
        e.registra_degradado("tick")
        assert len(e.degradados) == 2
        assert [d["qual"] for d in e.degradados] == ["book", "tick"]

class TestPedidoDoVigia:

    def _ponta(self):
        p = LigarPonta.__new__(LigarPonta)
        import threading
        p._lock = threading.Lock()
        p._reabrir_depois = None
        p._reabrir_vigia = None
        return p

    def test_vigia_nao_seta_canal_do_operador(self):
        p = self._ponta()
        p._reabrir_vigia = ("paper", None)
        assert p.tem_pedido() is False, "operador não pediu nada"
        assert p.tem_pedido_vigia() is True

    def test_operador_seta_canal_dele(self):
        p = self._ponta()
        p._reabrir_depois = ("paper", None)
        assert p.tem_pedido() is True

    def test_operador_cancela_pedido_do_vigia(self):
        p = self._ponta()
        p._reabrir_vigia = ("paper", None)
        p.cancelar_pedido_vigia()
        assert p.tem_pedido_vigia() is False

class TestTimeoutDerivado:
    def test_timeout_vem_do_p999(self):
        import importlib.util
        from pathlib import Path

        caminho = Path(__file__).resolve().parents[1] / "main.py"
        spec = importlib.util.spec_from_file_location("main_do_core", caminho)
        assert spec is not None and spec.loader is not None
        main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(main)

        assert main.P999_INTERVALO_TICK_S == pytest.approx(0.481)
        assert main.ESPERA_SEM_DADO_S >= max(
            10.0, 20 * main.P999_INTERVALO_TICK_S) * 0.99
        assert main.ESPERA_SEM_DADO_S < 60, (
            "timeout antigo de 60 s era 115x o p99,9 e mascarava falha real")
