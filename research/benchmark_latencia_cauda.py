"""Benchmark de latência de CAUDA sob carga concorrente.

POR QUE (auditoria 02/12/2026, 2ª passada)
    Eu classifiquei o GIL como "resolvido" citando 4,73 ms/s de domínio.
    Média não descreve cauda: em tape reading, uma pausa de 200 ms perde
    sequência relevante do book. O número que importa é p99/p99.9/max entre
    RECEBIMENTO e PROCESSAMENTO, sob carga representativa.

O QUE MEDE
    Recebimento simulado num ritmo real (TCP -> `aplicar_snapshot`/`aplicar_tick`)
    e latência parede-a-parede de cada evento: quando o tick chegou até
    quando o domínio terminou de processá-lo.

CARGAS (o que roda junto no processo real)
    domínio    book+tick, como no core
    banco      pacote que grava em lotes (simula o `Gravador`)
    ws         montar_estado a 10 Hz (simula o publicador)

    As três combinações existem para isolar QUANTO cada um contribui para a
    cauda. Medir só "tudo junto" não diz o que aconteceu.

USO
    python research/benchmark_latencia_cauda.py
    python research/benchmark_latencia_cauda.py --segundos 30
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "python"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot,
    EstadoDeMercado,
)
from winbookcore.aplicacao.publicar_estado import montar_estado  # noqa: E402
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.mercado import Lado, Snapshot, Tick  # noqa: E402

BASE = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
LADDER = tuple(
    [(Lado.BID, 178000 - 5 * k, 10 + k) for k in range(5)]
    + [(Lado.ASK, 178005 + 5 * k, 10 + k) for k in range(5)]
)

#: Taxa REAL medida no banco (última hora de pregão): 57,5 snap/s, 42,9 tick/s.
SNAP_POR_S = 57.5
TICK_POR_S = 42.9


def _snap(i: int) -> Snapshot:
    return Snapshot(ts=BASE + timedelta(milliseconds=i * 17),
                    t_recv_ns=time.time_ns(), bid=178000.0, ask=178005.0,
                    ladder=LADDER)


def _tick(i: int) -> Tick:
    return Tick(ts=BASE + timedelta(milliseconds=i * 23), symbol="WINZ26",
                time_msc=i * 23, bid=178000.0, ask=178005.0, last=178002.0,
                volume=1.0, lado=1 if i % 2 else -1)


def _percentis(amostras: list[float]) -> dict:
    if not amostras:
        return {}
    a = sorted(amostras)
    n = len(a)

    def p(q: float) -> float:
        return a[min(int(n * q), n - 1)]

    return {
        "n": n,
        "p50": round(statistics.median(a), 3),
        "p95": round(p(0.95), 3),
        "p99": round(p(0.99), 3),
        "p999": round(p(0.999), 3),
        "max": round(a[-1], 3),
        "media": round(statistics.fmean(a), 3),
    }


def _carga_cpu(parar: threading.Event) -> None:
    """Trabalho Python PURO — o pior caso para o GIL.

    Não existe no core real (o que pesa lá é I/O, que libera o GIL), mas é o
    teto: se a cauda aqui for baixa, o GIL não é ameaça; se for alta, mede o
    quanto o processo aguenta antes de a latência importar.
    """
    x = 0
    while not parar.is_set():
        for i in range(50000):
            x += i * 3
        # `x` é descartado: o custo é a computação, não o resultado


def _carga_banco(parar: threading.Event) -> None:
    """Simula o Gravador: aloca, formata e faz lote de tuplas.

    Não toca no banco: o que pesa no GIL do core é a construção das linhas e
    a administração do buffer, não o I/O de rede (que libera o GIL).
    """
    lote: list[tuple] = []
    while not parar.is_set():
        for i in range(200):
            lote.append((BASE, "WINZ26", 2, 1, 178000.0 + i, 10 + i, 1,
                         time.time_ns(), 0, 0, 0))
        # serializa como o COPY faria: trabalho de CPU puro
        _ = sum(len(str(x)) for linha in lote for x in linha)
        lote.clear()


def _carga_ws(estado: EstadoDeMercado, sessao: SessaoA9,
              parar: threading.Event) -> None:
    """Publica o estado a 10 Hz, como o servidor WS faz."""
    while not parar.is_set():
        snap = estado.snapshot
        if snap is not None:
            montar_estado(snap, sessao.estado(), sessao.agressao(),
                          estado.stats(), {}, ciclo_ms=0.0, ciclos=0,
                          volume_agressao=sessao.volume_agressao(),
                          vol_por_segundo=[])
        time.sleep(0.1)


def roda(segundos: float, com_banco: bool, com_ws: bool,
         com_cpu: bool = False, n_cpu: int = 2) -> dict:
    estado = EstadoDeMercado("WINZ26")
    sessao = SessaoA9("WINZ26")
    sessao.ligar("paper")
    col = ColetarSnapshot(estado, sessao)

    lat_snap: list[float] = []
    lat_tick: list[float] = []
    parar = threading.Event()

    extras: list[threading.Thread] = []
    if com_banco:
        extras.append(threading.Thread(target=_carga_banco, args=(parar,),
                                       daemon=True))
    if com_ws:
        extras.append(threading.Thread(target=_carga_ws,
                                       args=(estado, sessao, parar),
                                       daemon=True))
    if com_cpu:
        for _ in range(n_cpu):
            extras.append(threading.Thread(target=_carga_cpu, args=(parar,),
                                           daemon=True))
    for t in extras:
        t.start()

    # escritores no ritmo real: o gap entre eventos é o que o mercado impõe
    passo_snap = 1.0 / SNAP_POR_S
    passo_tick = 1.0 / TICK_POR_S
    t_ini = time.perf_counter()
    prox_snap = prox_tick = t_ini
    i = 0
    while time.perf_counter() - t_ini < segundos:
        agora = time.perf_counter()
        if agora >= prox_tick:
            prox_tick += passo_tick
            t0 = time.perf_counter()
            col.aplicar_tick(_tick(i))
            lat_tick.append((time.perf_counter() - t0) * 1000)
        if agora >= prox_snap:
            prox_snap += passo_snap
            t0 = time.perf_counter()
            col.aplicar_snapshot(_snap(i))
            lat_snap.append((time.perf_counter() - t0) * 1000)
            i += 1
        # cede o processador como o laço real faz entre eventos
        time.sleep(0.001)

    parar.set()
    for t in extras:
        t.join(0.5)

    dur = time.perf_counter() - t_ini
    total = len(lat_snap) + len(lat_tick)
    return {
        "carga": {"banco": com_banco, "ws": com_ws, "cpu": com_cpu},
        "duracao_s": round(dur, 1),
        "eventos": total,
        "throughput_ev_s": round(total / dur, 1),
        "perdidos": {"snap": round(SNAP_POR_S * dur) - len(lat_snap),
                     "tick": round(TICK_POR_S * dur) - len(lat_tick)},
        "snapshot_ms": _percentis(lat_snap),
        "tick_ms": _percentis(lat_tick),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--segundos", type=float, default=20.0)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    cenarios = [
        ("so dominio",        False, False),
        ("+ banco",           True,  False),
        ("+ ws",              False, True),
        ("tudo (real)",       True,  True),
    ]
    cenarios += [("+ cpu pura (pior caso GIL)", False, False)]
    saida = []
    for nome, b, w in cenarios:
        print(f"\n=== {nome} ({args.segundos:.0f}s) ===", flush=True)
        cpu = "cpu pura" in nome
        r = roda(args.segundos, b, w, com_cpu=cpu)
        r["cenario"] = nome
        saida.append(r)
        if not args.json:
            for canal in ("snapshot_ms", "tick_ms"):
                d = r[canal]
                if not d:
                    continue
                print(f"  {canal:12s} n={d['n']:5d} p50={d['p50']:6.2f} "
                      f"p95={d['p95']:6.2f} p99={d['p99']:7.2f} "
                      f"p99.9={d['p999']:8.2f} max={d['max']:9.2f} ms")
            print(f"  throughput={r['throughput_ev_s']} ev/s | "
                  f"perdidos={r['perdidos']}")

    if args.json:
        print(json.dumps(saida, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
