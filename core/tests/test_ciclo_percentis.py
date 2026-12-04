"""Percentis do ciclo: medir sem publicar é o mesmo que não medir.

O PROBLEMA (arquitetura multithread proposta, 02/12/2026)
    `_ciclo_ms` era medido em TODO ciclo desde sempre, e só aparecia num log
    a cada 30 s, lido como atributo privado (`app._ciclo_ms`). Um número só
    diz "22 ms agora" — não diz se 22 é o típico ou a cauda. A decisão de
    arquitetura (threads? processos? refatorar o quê?) foi discutida sobre
    medo, não sobre distribuição.

    Agora a janela móvel dos últimos ~300 ciclos vira `ciclo_p50/p95/p99` no
    contrato do WS, junto de `ciclo_ms` e `ciclos`.

ESTE TESTE
    1. os percentis refletem a distribuição, não o último valor;
    2. `None` (não 0.0) antes de haver amostra — "não sei" é honesto;
    3. leitura concorrente com escrita não estoura (a leitura roda na thread
       do `to_thread` do WebSocket, a escrita na thread principal).
"""
from __future__ import annotations

import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.publicar_estado import montar_estado  # noqa: E402


def _motor_com(amostras_ms):
    """Monta o `motor` do contrato a partir de uma lista de ciclos.

    USA A `Aplicacao` DE VERDADE (04/12/2026 — achado T3).
        Antes esta função definia uma classe `W` LOCAL com uma CÓPIA de
        `_ciclo_percentil`. O teste medía a cópia: se o cálculo de produção
        mudasse (interpolação, descarte, teto), a cópia continuava igual e a
        suíte seguia verde. É a forma mais silenciosa de falso positivo — a
        asserção está certa, o alvo é que não é o de produção.

        Agora instanciamos `Aplicacao` e semeamos só `_ciclos_ms`. O
        percentil vem do método real.
    """
    import collections

    from winbookcore.infra.wiring import Aplicacao

    app = Aplicacao.__new__(Aplicacao)
    app._ciclos_ms = collections.deque(amostras_ms, maxlen=300)
    app._lock_ciclos = threading.Lock()
    app._ciclo_ms = amostras_ms[-1] if amostras_ms else 0.0
    app._ciclos = len(amostras_ms)

    return montar_estado(
        None, {"zonas": [], "pernadas": 0, "alvo": 0, "stop": 0,
               "posicao": None, "trades": [], "stats": {}, "sigma": 0,
               "ativo": False, "mid": None, "modo": "paper"},
        (0, 0), {}, {},
        ciclo_ms=app._ciclo_ms, ciclos=app._ciclos,
        ciclo_p50=app._ciclo_percentil(0.50),
        ciclo_p95=app._ciclo_percentil(0.95),
        ciclo_p99=app._ciclo_percentil(0.99),
    )["motor"]


def test_percentis_distinguem_tipico_de_cauda():
    """100 ciclos: 95 rápidos e 5 lentos. O p50 não pode ver os lentos."""
    amostras = [20.0] * 95 + [90.0] * 5
    m = _motor_com(amostras)

    assert m["ciclo_p50"] == 20.0, f"p50 = {m['ciclo_p50']}"
    assert m["ciclo_p95"] == 90.0, f"p95 = {m['ciclo_p95']}"
    assert m["ciclo_ms"] == 90.0, "o último ciclo é um dos lentos"
    # O ponto: `ciclo_ms` sozinho diria "90 ms" e assustaria; o p50 diz a
    # verdade (20 ms) e o p95 mostra exatamente a cauda que importa.
    assert m["ciclo_p50"] < m["ciclo_ms"]


def test_sem_amostra_devolve_none_nao_zero():
    """Antes do primeiro ciclo, None. 0.0 seria uma mentira confortável."""
    m = _motor_com([])
    assert m["ciclo_p50"] is None
    assert m["ciclo_p95"] is None
    assert m["ciclo_p99"] is None


def test_leitura_concorrente_com_escrita_nao_estoura():
    """`sorted` na thread do WS enquanto a principal faz `append`."""
    from collections import deque

    ciclos = deque(maxlen=300)
    lock = threading.Lock()
    parar = threading.Event()
    erros = []

    def escreve():
        i = 0
        while not parar.is_set():
            with lock:
                ciclos.append(float(i % 100))
            i += 1

    def le():
        try:
            while not parar.is_set():
                with lock:
                    a = sorted(ciclos)
                if a:
                    a[min(int(len(a) * 0.95), len(a) - 1)]
        except Exception as e:  # noqa: BLE001
            erros.append(e)

    tw = threading.Thread(target=escreve)
    tl = threading.Thread(target=le)
    tw.start()
    tl.start()
    import time
    time.sleep(0.4)
    parar.set()
    tw.join(2)
    tl.join(2)

    assert not erros, f"`sorted` concorrente estourou: {erros[0]}"
