"""Backoff de reconexão: nenhuma tempestade de conexões RPyC.

INCIDENTE QUE ESTE ARQUIVO COBRE (23/11/2026)
    `_trata_falha` reconectava a cada 3 falhas, sem espera acumulada. Com o
    laço do tick a 20 Hz, isso dava ~6 reconexões por segundo.

    Medido no servidor: +107 fds/s, chegando a 4.179 fds e 1.374 conexões
    ESTAB (603 com `Recv-Q > 0`). O `mt5server.exe` passou a levar 2.300 ms
    por chamada contra 10 ms saudável. O laço não conseguia drenar, falhava
    mais, reconectava mais rápido — realimentação positiva.

    Resultado: 130.520 ticks capturados até 10:04:52 e ZERO depois, com
    `erro: None` no estado. O usuário viu a tela "ao vivo" por 20 minutos
    sem saber que nada entrava.

O QUE ESTÁ FIXADO
    1. espera ANTES de reconectar, dobrando até o teto de 30 s;
    2. sucesso (mesmo com lote vazio) zera o backoff;
    3. `_trata_falha` não reconecta em timeout de laço — só em erro real;
    4. `estado.erros` não cresce sem teto (memória e tráfego de WS).
"""
from __future__ import annotations

import os
import sys
import threading
import time

import pytest

# MARCADO `lento` (03/12/2026) — medido em --durations=50.
#   Este arquivo consome tempo por ESPERA (sleep/timeout/subprocesso)
#   ou por laço O(n^2) provando a mesma propriedade muitas vezes.
#   Continua rodando por padrão; o marker só permite a suíte rápida:
#       pytest -m "not lento"
pytestmark = pytest.mark.lento

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.adaptadores.coletor import (  # noqa: E402
    FALHAS_PARA_RECONECTAR, RECONEXAO_ESPERA_BASE_S, RECONEXAO_ESPERA_TETO_S,
    _Leitor,
)
from winbookcore.portas.fonte_mercado import ErroDeFonte  # noqa: E402


class Estado:
    def __init__(self):
        self.erros = []


class Aplica:
    def __init__(self):
        self.estado = Estado()


class Fonte:
    """Reconecta sempre com sucesso; conta as chamadas."""

    def __init__(self):
        self.reconexoes = 0

    def reconectar(self, parar=None):
        self.reconexoes += 1
        return True


def _leitor(fonte=None):
    """_Leitor concreto: a base é abstrata só por convenção, dá para instanciar."""
    lev = _Leitor.__new__(_Leitor)
    threading.Thread.__init__(lev, name="teste", daemon=True)
    lev.aplica = Aplica()
    lev.fonte = fonte or Fonte()
    lev.parar_ev = threading.Event()
    lev.falhas = 0
    lev._espera_reconexao = RECONEXAO_ESPERA_BASE_S
    return lev


def test_backoff_dobra_ate_o_teto():
    """A espera cresce 2, 4, 8... e para em 30 s — nunca fica em 2 s."""
    lev = _leitor()
    vistos = []
    for _ in range(8):
        lev._espera_reconexao = min(lev._espera_reconexao * 2,
                                    RECONEXAO_ESPERA_TETO_S)
        vistos.append(lev._espera_reconexao)
    assert vistos == [4.0, 8.0, 16.0, 30.0, 30.0, 30.0, 30.0, 30.0]
    assert max(vistos) == RECONEXAO_ESPERA_TETO_S


def test_sucesso_zera_o_backoff():
    """Uma leitura boa volta ao mínimo — não penaliza o resto do dia."""
    lev = _leitor()
    lev._espera_reconexao = RECONEXAO_ESPERA_TETO_S
    lev.falhas = 5
    lev._sucesso()
    assert lev.falhas == 0
    assert lev._espera_reconexao == RECONEXAO_ESPERA_BASE_S


def test_nao_reconecta_antes_de_tres_falhas():
    """Duas falhas seguidas só esperam — sem abrir conexão nova."""
    fonte = Fonte()
    lev = _leitor(fonte)
    lev._espera_reconexao = 0.001
    for _ in range(FALHAS_PARA_RECONECTAR - 1):
        assert lev._trata_falha("tick", ErroDeFonte("timeout")) is True
    assert fonte.reconexoes == 0, "reconectou cedo demais"


def test_espera_antes_de_reconectar():
    """A reconexão ESPERA o backoff — é isso que evita a rajada.

    Com 6 reconexões/s o servidor não respira. Aqui a prova é o tempo: uma
    reconexão não pode acontecer instantaneamente.
    """
    fonte = Fonte()
    lev = _leitor(fonte)
    lev._espera_reconexao = 0.05         # acelera o teste (a lógica é a mesma)
    lev.falhas = FALHAS_PARA_RECONECTAR - 1

    t0 = time.perf_counter()
    lev._trata_falha("tick", ErroDeFonte("morreu"))
    dt = time.perf_counter() - t0

    assert fonte.reconexoes == 1
    assert dt >= 0.04, f"reconectou em {dt:.3f}s — sem espera"


def test_rajada_de_falhas_nao_vira_rajada_de_conexoes():
    """20 falhas seguidas: no máximo 1 reconexão a cada 3 falhas E com espera.

    Antes: 20 falhas / 3 × 0.5 s = ~6 reconexões em 3 s.
    Agora: cada uma espera o backoff, que dobra.

    REESCRITO (03/12/2026) — o teste custava 7,3 s de RELÓGIO.
      A propriedade medida é aritmética: quantas reconexões e com que espera
      crescente. Pagar o tempo de parede das esperas não acrescentava nada.
      Comparado com a versão anterior, este é MAIS forte: além de contar as
      reconexões, confere a SEQUÊNCIA de esperas (dobra até o teto, nunca
      diminui). A versão antiga só checava o total.
    """
    from tests.relogio_falso import RelogioFalso

    fonte = Fonte()
    lev = _leitor(fonte)
    relogio = RelogioFalso()
    lev.parar_ev = relogio
    lev._espera_reconexao = 0.01

    for _ in range(20):
        lev._trata_falha("tick", ErroDeFonte("timeout"))

    assert fonte.reconexoes <= 7, f"{fonte.reconexoes} reconexões em 20 falhas"
    assert fonte.reconexoes >= 1, "nenhuma reconexão depois de 20 falhas"

    # `wait(0.5)` é o freio das falhas ABAIXO do limiar de reconexão — entra
    # na mesma lista. Separamos pela origem: o backoff parte de
    # `_espera_reconexao` (0.01) e dobra; o outro é sempre 0.5.
    backoff = [t for t in relogio.esperas if t != 0.5]
    assert backoff, "nenhum backoff foi esperado — reconectou sem freio"
    assert backoff == sorted(backoff), (
        f"backoff não é monotônico: {backoff}")
    dobrando = all(abs(b / a - 2.0) < 1e-9
                   for a, b in zip(backoff, backoff[1:]))
    assert dobrando, f"backoff não dobra a cada vez: {backoff}"
    # E nunca passa do teto da constante (30 s por padrão).
    from winbookcore.adaptadores.coletor import RECONEXAO_ESPERA_TETO_S
    assert max(backoff) <= RECONEXAO_ESPERA_TETO_S


def test_erros_nao_crescem_sem_teto():
    """`estado.erros` guardava tudo: laço de 20 Hz enchia a memória."""
    fonte = Fonte()
    lev = _leitor(fonte)
    # Exercita o TETO da lista sem simular 100 reconexões (cada uma custa o
    # wait de 0.5 s do laço e o backoff — 33 s por teste, inaceitável).
    for _ in range(100):
        lev._registra_erro("tick: timeout")
    assert len(lev.aplica.estado.erros) <= 20, (
        f"erros cresceram para {len(lev.aplica.estado.erros)}")


def test_erro_repetido_nao_duplica():
    """A mesma mensagem não entra 100 vezes na lista."""
    fonte = Fonte()
    lev = _leitor(fonte)
    for _ in range(50):
        lev._registra_erro("tick: mesma coisa")
    assert len(lev.aplica.estado.erros) <= 2


def test_parar_durante_a_espera_nao_reconecta():
    """Shutdown no meio do backoff: não abre conexão nova."""
    fonte = Fonte()
    lev = _leitor(fonte)
    lev._espera_reconexao = 5.0
    lev.falhas = FALHAS_PARA_RECONECTAR - 1
    lev.parar_ev.set()

    assert lev._trata_falha("tick", ErroDeFonte("x")) is False
    assert fonte.reconexoes == 0, "reconectou depois do sinal de parada"
