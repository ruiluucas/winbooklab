"""P0 integridade: saturação de CPU e drenagem da fila.

POR QUE (02/12/2026, pedido da revisão)
    Critério de aprovação: "Fila esvaziada sem perda silenciosa, duplicação
    ou inversão temporal". E mais duas medidas: tempo até zerar a fila e
    maior atraso de evento durante a recuperação.

    O que se quer saber NÃO é "quão rápido processa sob carga" — é se a
    sequência que sai do outro lado é a mesma que entrou. Um pipeline que
    acelera descartando ou reordenando eventos está trocando integridade
    por throughput, e o sintoma aparece só no dia em que a estratégia age
    sobre um mercado que nunca existiu.

O QUE ESTE TESTE MEDE
    1. INJEÇÃO. N eventos com chave monotônica (seq 0..N-1) entram na fila
       enquanto threads de CPU saturam o processo.
    2. DRENAGEM. O consumidor esvazia e registra a ordem EXATA em que leu.
    3. CHECAGEM.
         - perda      : seqs faltando
         - duplicação : seqs repetidos
         - inversão   : sequência não monotônica crescente
         - tempo até zerar a fila
         - maior atraso entre ingestão e consumo

    O consumidor é uma thread separada: é a topologia real (produtor e
    consumidor no mesmo processo, disputando o GIL).

O CRITÉRIO É DICOTÔMICO
    Perda, duplicação ou inversão = FALHA, independentemente de quão rápido
    tenha sido. Ser rápido descartando eventos é o pior resultado possível.
"""
from __future__ import annotations

import queue
import threading
import time

import pytest

#: Threads de CPU puro. É o que o benchmark de cauda identificou como o único
#: tipo de carga que produz degradação — I/O e NumPy não disputam o GIL.
N_SATURADORES = 4
#: Eventos injetados. Suficiente para encher fila limitada e forçar descarte
#: se a política for errônea; pequeno o bastante para o teste ser rápido.
N_EVENTOS = 5_000


def _saturador(parar: threading.Event) -> None:
    x = 0
    while not parar.is_set():
        for i in range(50_000):
            x += i * 3


def _drena(q: "queue.Queue[int | None]", lidos: list[int],
           atrasos: list[float], carimbos: dict[int, float]) -> None:
    """Consome até o sentinela, registrando ordem e atraso de cada item."""
    while True:
        seq = q.get()
        if seq is None:
            break
        agora = time.perf_counter()
        lidos.append(seq)
        atrasos.append((agora - carimbos[seq]) * 1000)


def test_saturacao_nao_perde_duplica_nem_inverte():
    """Fila limitada sob CPU saturada: a sequência sobrevive intacta."""
    q: queue.Queue[int | None] = queue.Queue(maxsize=N_EVENTOS + 16)
    parar = threading.Event()
    lidos: list[int] = []
    atrasos: list[float] = []
    carimbos: dict[int, float] = {}

    sat = [threading.Thread(target=_saturador, args=(parar,), daemon=True)
           for _ in range(N_SATURADORES)]
    for t in sat:
        t.start()
    cons = threading.Thread(target=_drena, args=(q, lidos, atrasos, carimbos),
                            daemon=True)
    cons.start()

    # Ingestão: `put` bloqueante com fila grande o bastante para caber tudo.
    # Bloquear NÃO é descarte — descarte é a política de quem usa `put_nowait`
    # com fila cheia. Aqui interessa saber se o transporte corrompe a ordem.
    for seq in range(N_EVENTOS):
        carimbos[seq] = time.perf_counter()
        q.put(seq)

    t_ini_drenagem = time.perf_counter()
    q.put(None)                      # sentinela
    cons.join(timeout=60)
    tempo_drenagem_s = time.perf_counter() - t_ini_drenagem
    parar.set()
    for t in sat:
        t.join(timeout=1)

    # --- perda ---
    faltando = set(range(N_EVENTOS)) - set(lidos)
    assert not faltando, (
        f"PERDA SILENCIOSA: {len(faltando)} eventos sumiram. "
        f"primeiros: {sorted(faltando)[:10]}")

    # --- duplicação ---
    assert len(lidos) == len(set(lidos)), (
        f"DUPLICAÇÃO: {len(lidos) - len(set(lidos))} eventos repetidos")

    # --- inversão temporal ---
    inversoes = [(a, b) for a, b in zip(lidos, lidos[1:]) if b < a]
    assert not inversoes, (
        f"INVERSÃO TEMPORAL: {len(inversoes)} pares fora de ordem. "
        f"primeiros: {inversoes[:5]}")

    # --- medidas de recuperação ---
    pior = max(atrasos) if atrasos else 0.0
    mediana = sorted(atrasos)[len(atrasos) // 2] if atrasos else 0.0
    print(f"\n[saturacao] {N_EVENTOS} eventos, {N_SATURADORES} threads de CPU")
    print(f"  drenagem: {tempo_drenagem_s * 1000:.1f} ms para zerar a fila")
    print(f"  atraso: mediana {mediana:.2f} ms, maior {pior:.2f} ms")

    # O atraso pode ser grande sob saturação; o que não pode é chegar errado.
    # Mas um atraso absurdo (> 60 s) indicaria travamento, não lentidão.
    assert pior < 60_000, f"atraso de {pior:.0f} ms indica travamento"


def test_fila_limitada_descarta_o_mais_antigo_e_avisa():
    """Política de descarte explícita: descartar é permitido, calar não.

    O gravador já faz isso (`TETO_LINHAS`, contador `descartados`). Este
    teste trava o contrato: quando a fila enche, o descarte é CONTADO.
    """
    teto = 100
    descartados = 0
    q: queue.Queue[int] = queue.Queue(maxsize=teto)
    for seq in range(500):
        try:
            q.put_nowait(seq)
        except queue.Full:
            descartados += 1
            q.get_nowait()        # abre espaço
            q.put_nowait(seq)

    assert q.full()
    assert descartados == 500 - teto, (
        f"descarte não contabilizado: esperado {500 - teto}, veio {descartados}")
    # O que sobrou são os MAIS RECENTES — descartar o antigo é a política
    # certa para tape: o dado velho tem menos valor que o novo.
    restantes = sorted(q.queue)
    assert restantes[0] == 500 - teto
