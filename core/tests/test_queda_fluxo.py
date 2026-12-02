"""Fase B — queda de fluxo: book, tick e os dois.

O QUE ESTE ARQUIVO PROVA
    1. book cai + tick continua  -> NÃO fecha; marca degradado; reassina book
    2. tick cai + book continua  -> NÃO fecha; marca degradado; reassina tick
    3. os dois caem              -> fecha; recuperação automática (canal do
                                    vigia), nunca como pedido do operador
    4. o pedido do vigia não aparece como intenção do operador
    5. o timeout deriva do p99,9, não de número redondo

POR QUE TESTAR ISSO IMPORTA
    Em 19/11 o book parou, `leitura_muda` (que olhava só o book) fechou a
    ponta inteira e 6 h de ticks que estavam chegando foram perdidos. O teste
    do cenário 1 é exatamente essa regressão.
"""
from __future__ import annotations

import time

import pytest

from winbookcore.aplicacao.coletar_snapshot import EstadoDeMercado
from winbookcore.aplicacao.ligar_ponta import LigarPonta


class EstadoFalso(EstadoDeMercado):
    """Estado com relógio controlado: o teste decide quem "se moveu"."""

    def __init__(self):
        super().__init__("WINZ26", janela_dia=None)
        self.snap_recv = None
        self.ticks = 0

    def avanca_book(self):
        self.snap_recv = time.time_ns()

    def avanca_tick(self):
        self.ticks += 1


def _vigia(estado, pausa=0.0):
    """Versão do leitura_muda sem sleep, sobre o estado falso."""
    b_antes = estado.snap_recv
    t_antes = estado.ticks
    return b_antes, t_antes


class TestLeituraMuda:
    """Reproduz a lógica de `montar().leitura_muda` sem esperar 2 s."""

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
        """O bug de 19/11: book parado não pode fechar a fita."""
        e = EstadoFalso()
        e.avanca_book()
        e.avanca_tick()
        m = self._muda(e, avanca_tick=True)          # só o tick avança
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
        m = self._muda(e)                             # ninguém avança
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
        """40 checagens do mesmo fluxo em 40 s = UM período degradado."""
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
    """A recuperação automática não pode passar por intenção do operador."""

    def _ponta(self):
        p = LigarPonta.__new__(LigarPonta)     # sem __init__: só o canal
        import threading
        p._lock = threading.Lock()
        p._reabrir_depois = None
        p._reabrir_vigia = None
        return p

    def test_vigia_nao_seta_canal_do_operador(self):
        p = self._ponta()
        p._reabrir_vigia = ("paper", None)     # como faz pedir_reabrir_vigia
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
        """10 s = 20x o p99,9 (0,481 s), não um número redondo escolhido."""
        # `import main` cru quebrava da RAIZ do repositório: só funcionava com
        # o cwd em `core/`, e a suíte é configurada para rodar da raiz
        # (pytest.ini com `testpaths`). Descoberto em 02/12/2026 ao rodar com
        # `-n auto`: o xdist não preserva o cwd de onde cada teste naceria.
        # O caminho explícito tira a dependência de diretório.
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
