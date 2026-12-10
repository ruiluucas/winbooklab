from __future__ import annotations

import queue
import threading
import time

import pytest

N_SATURADORES = 4
N_EVENTOS = 5_000

def _saturador(parar: threading.Event) -> None:
    x = 0
    while not parar.is_set():
        for i in range(50_000):
            x += i * 3

def _drena(q: "queue.Queue[int | None]", lidos: list[int],
           atrasos: list[float], carimbos: dict[int, float]) -> None:
    while True:
        seq = q.get()
        if seq is None:
            break
        agora = time.perf_counter()
        lidos.append(seq)
        atrasos.append((agora - carimbos[seq]) * 1000)

def test_saturacao_nao_perde_duplica_nem_inverte():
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

    for seq in range(N_EVENTOS):
        carimbos[seq] = time.perf_counter()
        q.put(seq)

    t_ini_drenagem = time.perf_counter()
    q.put(None)
    cons.join(timeout=60)
    tempo_drenagem_s = time.perf_counter() - t_ini_drenagem
    parar.set()
    for t in sat:
        t.join(timeout=1)

    faltando = set(range(N_EVENTOS)) - set(lidos)
    assert not faltando, (
        f"PERDA SILENCIOSA: {len(faltando)} eventos sumiram. "
        f"primeiros: {sorted(faltando)[:10]}")

    assert len(lidos) == len(set(lidos)), (
        f"DUPLICAÇÃO: {len(lidos) - len(set(lidos))} eventos repetidos")

    inversoes = [(a, b) for a, b in zip(lidos, lidos[1:]) if b < a]
    assert not inversoes, (
        f"INVERSÃO TEMPORAL: {len(inversoes)} pares fora de ordem. "
        f"primeiros: {inversoes[:5]}")

    pior = max(atrasos) if atrasos else 0.0
    mediana = sorted(atrasos)[len(atrasos) // 2] if atrasos else 0.0
    print(f"\n[saturacao] {N_EVENTOS} eventos, {N_SATURADORES} threads de CPU")
    print(f"  drenagem: {tempo_drenagem_s * 1000:.1f} ms para zerar a fila")
    print(f"  atraso: mediana {mediana:.2f} ms, maior {pior:.2f} ms")

    assert pior < 60_000, f"atraso de {pior:.0f} ms indica travamento"

def test_fila_limitada_descarta_o_mais_antigo_e_avisa():
    teto = 100
    descartados = 0
    q: queue.Queue[int] = queue.Queue(maxsize=teto)
    for seq in range(500):
        try:
            q.put_nowait(seq)
        except queue.Full:
            descartados += 1
            q.get_nowait()
            q.put_nowait(seq)

    assert q.full()
    assert descartados == 500 - teto, (
        f"descarte não contabilizado: esperado {500 - teto}, veio {descartados}")
    restantes = sorted(q.queue)
    assert restantes[0] == 500 - teto
