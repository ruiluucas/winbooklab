"""Relógio falso para testes que medem backoff.

POR QUE (03/12/2026 — o teste de 7,3 s)
    `_Leitor._trata_falha` faz `self.parar_ev.wait(t)` para esperar o backoff
    entre reconexões. É `threading.Event.wait`, então ele DORME de verdade.

    `test_rajada_de_falhas_nao_vira_rajada_de_conexoes` exercita 20 falhas
    seguidas; mesmo reduzindo `_espera_reconexao` para 0,01 s e o teto para
    0,08 s, o backoff dobra e somam 7,3 s medidos de relógio — para testar
    uma propriedade que é puramente aritmética: "20 falhas geram <= 7
    reconexões, com espera dobrando até o teto".

O QUE ESTE DUBLÊ FAZ
    Substitui o `Event` só no que diz respeito a ESPERAR: `wait(t)` registra
    `t` e devolve `False` (não interrompido) imediatamente.

    Assim o teste mede a SEQUÊNCIA DE ESPERAS (que é a propriedade real) em
    vez de pagar o tempo de parede delas. `is_set()`, `set()` e `clear()`
    continuam funcionando, porque outros caminhos do leitor usam esses.

LIMITE DECLARADO
    Isto NÃO acelera testes que dependem de um efeito externo acontecer
    durante a espera (ex.: a thread de leitura voltar a responder depois de
    N ms). Para esses, o relógio falso mentiria. Só usar onde a espera é o
    próprio objeto do teste.
"""
from __future__ import annotations

import threading


class RelogioFalso(threading.Event):
    """`Event` cujo `wait` não dorme: registra a duração e volta na hora."""

    def __init__(self):
        super().__init__()
        #: Cada espera pedida, em segundos, na ordem em que foi pedida.
        self.esperas: list[float] = []

    def wait(self, timeout=None):  # noqa: D401 — mesma assinatura da stdlib
        if timeout is not None:
            self.esperas.append(float(timeout))
        # Devolve o mesmo contrato: True = o evento foi setado (deve parar).
        return self.is_set()

    @property
    def total_esperado(self) -> float:
        return sum(self.esperas)
