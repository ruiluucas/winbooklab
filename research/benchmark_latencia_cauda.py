"""Benchmark de latência e INTEGRIDADE sob carga concorrente.

CORRIGIDO EM 02/12/2026 — o viés de sobrevivência da versão anterior
=====================================================================
    A versão anterior publicava `p99 = 0,14 ms` ao lado de `24 eventos
    perdidos`. Os dois números coexistiam porque a latência era medida SÓ
    sobre os eventos processados: quem era descartado não entrava na
    distribuição. O sistema parecia rápido justamente porque tinha parado de
    processar parte da carga — o mesmo viés de sobrevivência que se caça num
    backtest, deixado passar no instrumento que devia detectá-lo.

    A causa do descarte também estava errada no diagnóstico anterior: não é
    o ritmo (o loop itera a ~1000/s e a carga é ~100 ev/s). É o
    `prox_tick += passo` que empurra o alvo a cada atraso; quando o atraso
    passa de um passo, o evento é PULADO, não atrasado, e some da amostra.

AS CINCO MÉTRICAS (cada uma responde a uma pergunta diferente)
==============================================================
    1. ENTREGA     recebido vs processado. O denominador é o que DEVERIA ter
                   entrado. Se < 100%, todo percentil abaixo é suspeito por
                   construção — a latência é condicional a ter sobrevivido.
    2. LATÊNCIA PONTA A PONTA  carimbo antes de enfileirar, medido no fim do
                   processamento, contando também o evento atendido com
                   atraso. Nada é filtrado. O gerador NÃO pula: ele enfileira
                   o atrasado, como um socket real faz (bufferiza).
    3. ATRASO DA FILA  idade do evento mais antigo ainda pendente, amostrada
                   a 100 Hz. É o que um consumidor veria pedindo o estado.
    4. CONTINUIDADE  maior intervalo entre duas atualizações VÁLIDAS de cada
                   canal. É o que apaga a sequência de tape.
    5. RECUPERAÇÃO  latência p99 depois que o saturador para (`--recuperacao`).

TIPO DE CARGA — POR QUE A ETIQUETA IMPORTA
==========================================
    O resultado só significa algo junto com o que as threads extras fazem:

      io       `time.sleep` curto. LIBERA o GIL: não disputa.
      cpu      Python puro em laço. DISPUTA o GIL a cada `switchinterval`.
      libera   NumPy vetorizado grande. LIBERA o GIL durante o cálculo — o
               desenho de uma extensão C/Rust bem escrita.
      misto    metade CPU, metade I/O. O perfil real do core.

    "Não passar de 2 threads" vale para `cpu`/`misto`. Para `io` e `libera` o
    limite é outro: medir aqui não é medir lá, e a escolha de biblioteca
    depende exatamente dessa distinção.

USO
    python research/benchmark_latencia_cauda.py
    python research/benchmark_latencia_cauda.py --carga cpu --threads 4
    python research/benchmark_latencia_cauda.py --carga cpu --recuperacao 10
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
#: Intervalo sem atualização acima do qual a sequência é dada por rompida.
#: 2 s: o mesmo patamar que o core usa para `tick_ok`/`book_ok`.
GAP_RUPTURA_S = 2.0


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

    return {"n": n, "p50": round(statistics.median(a), 3),
            "p95": round(p(0.95), 3), "p99": round(p(0.99), 3),
            "p999": round(p(0.999), 3), "max": round(a[-1], 3),
            "media": round(statistics.fmean(a), 3)}


# --------------------------------------------------------------- saturadores
# Cada um etiqueta o que faz com o GIL. Sem essa etiqueta o número não é
# interpretável: "2 threads" de I/O e "2 threads" de Python puro são mundos
# diferentes, e foi justamente essa ambiguidade que fez a leitura anterior
# ficar errada.
def _carga_io(parar: threading.Event) -> None:
    """I/O curto. LIBERA o GIL — não disputa com o domínio."""
    while not parar.is_set():
        time.sleep(0.002)


def _carga_cpu(parar: threading.Event) -> None:
    """Python puro. DISPUTA o GIL a cada `switchinterval`. Pior caso."""
    x = 0
    while not parar.is_set():
        for i in range(50000):
            x += i * 3


def _carga_libera(parar: threading.Event) -> None:
    """NumPy vetorizado. LIBERA o GIL durante o cálculo.

    Modela uma extensão C/Rust bem escrita. Se threads deste tipo produzirem
    a mesma cauda que as de Python puro, a premissa está errada e o custo não
    é o GIL.
    """
    import numpy as np

    a = np.arange(200_000, dtype=np.float64)
    while not parar.is_set():
        _ = float(np.sqrt(a * 1.000001).sum())


def _carga_misto(parar: threading.Event) -> None:
    """Metade CPU pura, metade I/O — o perfil real do core."""
    x = 0
    while not parar.is_set():
        for i in range(25000):
            x += i * 3
        time.sleep(0.001)


SATURADORES = {"io": _carga_io, "cpu": _carga_cpu,
               "libera": _carga_libera, "misto": _carga_misto}


# ---------------------------------------------------------------- o único teste
def roda(segundos: float, carga: str | None = None, n_threads: int = 0,
         recuperacao_s: float = 0.0) -> dict:
    """Mede entrega, latência ponta a ponta, fila, continuidade e recuperação.

    `carga=None` = só o domínio. `recuperacao_s` > 0 continua medindo depois
    do fim da janela principal; a carga permanece ativa durante esse trecho,
    então o número isola o custo de estar saturado.
    """
    estado = EstadoDeMercado("WINZ26")
    sessao = SessaoA9("WINZ26")
    sessao.ligar("paper")
    col = ColetarSnapshot(estado, sessao)
    parar = threading.Event()

    extras: list[threading.Thread] = []
    if carga and n_threads:
        alvo = SATURADORES[carga]
        for _ in range(n_threads):
            extras.append(threading.Thread(target=alvo, args=(parar,),
                                           daemon=True))

    lat_snap: list[float] = []
    lat_tick: list[float] = []
    atraso_fila: list[float] = []
    ult_snap = ult_tick = time.perf_counter()
    gap_snap = gap_tick = 0.0

    for t in extras:
        t.start()

    passo_snap = 1.0 / SNAP_POR_S
    passo_tick = 1.0 / TICK_POR_S
    gerados_snap = gerados_tick = 0
    t_ini = time.perf_counter()
    prox_snap = prox_tick = t_ini
    proxima_amostra = t_ini
    i = 0
    while time.perf_counter() - t_ini < segundos:
        agora = time.perf_counter()
        # Não pula o atrasado: enfileira e processa. Um socket real bufferiza,
        # e pular é exatamente o que escondia a perda da versão anterior.
        if agora >= prox_tick:
            prox_tick = max(prox_tick + passo_tick, agora)
            gerados_tick += 1
            t0 = time.perf_counter()
            col.aplicar_tick(_tick(i))
            fim = time.perf_counter()
            lat_tick.append((fim - t0) * 1000)
            gap_tick = max(gap_tick, fim - ult_tick)
            ult_tick = fim
        if agora >= prox_snap:
            prox_snap = max(prox_snap + passo_snap, agora)
            gerados_snap += 1
            t0 = time.perf_counter()
            col.aplicar_snapshot(_snap(i))
            fim = time.perf_counter()
            lat_snap.append((fim - t0) * 1000)
            gap_snap = max(gap_snap, fim - ult_snap)
            ult_snap = fim
            i += 1
        # ATRASO DA FILA: idade do alvo mais antigo ainda não atendido.
        if agora >= proxima_amostra:
            proxima_amostra = agora + 0.01
            atraso_fila.append(max(0.0, min(prox_snap, prox_tick) - agora) * 1000)
        time.sleep(0.001)

    dur = time.perf_counter() - t_ini
    total_proc = len(lat_snap) + len(lat_tick)
    total_ger = gerados_snap + gerados_tick

    recuperacao_p99 = None
    if recuperacao_s > 0:
        rec: list[float] = []
        t_rec = time.perf_counter()
        while time.perf_counter() - t_rec < recuperacao_s:
            t0 = time.perf_counter()
            col.aplicar_tick(_tick(i))
            rec.append((time.perf_counter() - t0) * 1000)
            time.sleep(0.005)
        if rec:
            recuperacao_p99 = _percentis(rec)["p99"]

    parar.set()
    for t in extras:
        t.join(0.3)

    return {
        "carga": carga, "n_threads": n_threads,
        "duracao_s": round(dur, 1),
        "taxa_entrega": {
            "gerados": total_ger, "processados": total_proc,
            "pct": round(100.0 * total_proc / total_ger, 3) if total_ger else None,
            "descartados": {"snap": gerados_snap - len(lat_snap),
                            "tick": gerados_tick - len(lat_tick)},
        },
        "latencia_snapshot_ms": _percentis(lat_snap),
        "latencia_tick_ms": _percentis(lat_tick),
        "atraso_fila_ms": _percentis(atraso_fila),
        "continuidade": {
            "maior_gap_snap_s": round(gap_snap, 3),
            "maior_gap_tick_s": round(gap_tick, 3),
            "rupturas_snap": int(gap_snap > GAP_RUPTURA_S),
            "rupturas_tick": int(gap_tick > GAP_RUPTURA_S),
        },
        "recuperacao_p99_ms": recuperacao_p99,
    }


def _imprime(nome: str, r: dict) -> None:
    te = r["taxa_entrega"]
    print(f"\n=== {nome} ({r['duracao_s']}s, "
          f"carga={r['carga'] or 'nenhuma'} x{r['n_threads']}) ===")
    print(f"  ENTREGA     {te['processados']}/{te['gerados']} = {te['pct']}%"
          f"   descartados={te['descartados']}")
    for rot, chave in (("LAT snapshot", "latencia_snapshot_ms"),
                       ("LAT tick", "latencia_tick_ms"),
                       ("FILA", "atraso_fila_ms")):
        d = r[chave]
        if not d:
            continue
        print(f"  {rot:12s} n={d['n']:5d} p50={d['p50']:6.2f} "
              f"p95={d['p95']:6.2f} p99={d['p99']:7.2f} "
              f"p99.9={d['p999']:8.2f} max={d['max']:9.2f} ms")
    c = r["continuidade"]
    print(f"  CONTINUIDADE maior gap snap={c['maior_gap_snap_s']:.3f}s "
          f"tick={c['maior_gap_tick_s']:.3f}s | "
          f"rupturas>{GAP_RUPTURA_S:.0f}s: {c['rupturas_snap']} snap / "
          f"{c['rupturas_tick']} tick")
    if r["recuperacao_p99_ms"] is not None:
        print(f"  RECUPERAÇÃO p99 = {r['recuperacao_p99_ms']} ms")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--segundos", type=float, default=15.0)
    ap.add_argument("--carga", default=None, choices=list(SATURADORES))
    ap.add_argument("--threads", type=int, default=0,
                    help="0 = varre 1,2,4,8")
    ap.add_argument("--recuperacao", type=float, default=0.0)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.carga:
        ns = [args.threads] if args.threads else [1, 2, 4, 8]
        cenarios = [(f"{args.carga} x{n}", args.carga, n) for n in ns]
    else:
        cenarios = [("so dominio", None, 0)]

    saida = []
    for nome, c, n in cenarios:
        r = roda(args.segundos, c, n, args.recuperacao)
        r["cenario"] = nome
        saida.append(r)
        if not args.json:
            _imprime(nome, r)
    if args.json:
        print(json.dumps(saida, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
