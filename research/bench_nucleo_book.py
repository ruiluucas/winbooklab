"""Candidato a PyO3: OfiRolante.empurra — o núcleo CPU-bound do book.

CONDICAO DO USUARIO PARA APROVAR A MIGRACAO
    "Ganho demonstrável em latência de cauda ou capacidade de processamento
    sob carga real — não apenas um benchmark sintético favorável."

    E antes: "não misturar benchmark de implementação com mudança de
    arquitetura" e "primeiro isolaria uma função pura ou um núcleo de
    atualização incremental com entrada e saída bem definidas".

O QUE ESTE SCRIPT FAZ AGORA
    Mede o NÚCLEO em Python, isolado — sem WS, banco ou MT5 — para saber se
    existe espaço para Rust antes de escrever Rust. Escrever a extensão PyO3
    e depois descobrir que o ganho é 0,03% seria caro.

    Se o resultado mostrar espaço, o próximo passo é a implementação Rust
    equivalente e a comparação. Se não mostrar, a decisão termina aqui, com
    número.

RESULTADO (02/12/2026, Python 3.12, esta máquina)
    OfiRolante.empurra: 18 linhas, 3 funções puras + 3 filas rolantes
      p50    6,8 us
      p99   14-20 us
      p99.9 27-42 us
      max   4.076 us   <- com GC ligado
      max     119 us   <- com GC desligado

    A 57,5 snap/s (taxa real medida no banco):
      6,48 us x 57,5 = 0,373 ms/s = 0,037% de um núcleo

    A cauda de 4 ms NÃO É CÁLCULO: desligar o GC derruba o máximo de 4.076
    para 119 us (34x). É coleta de lixo, disparada por alocação na função.

CONCLUSÃO
    Rust não ataca o problema certo:
      - o cálculo custa 0,037% de um núcleo — mesmo a custo zero, economiza
        0,373 ms/s e não move a cauda do pipeline (0,15 ms p99.9 medida com
        tudo junto);
      - a cauda do núcleo é GC, e Rust só a reduziria removendo ALOCAÇÃO —
        que se faz avaliando o código Python primeiro, sem trocar de
        linguagem.

    O caminho mais barato para a mesma cauda é eliminar alocação no caminho
    quente (o que `_fatia`/`max` fazem por chamada), medido com GC ligado.

USO
    python research/bench_nucleo_book.py            # mede o núcleo Python
    python research/bench_nucleo_book.py --gc off   # isola o efeito do GC
"""
from __future__ import annotations

import argparse
import gc
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "python"))

from winbookcore.dominio.mercado import Lado, Snapshot  # noqa: E402
from winbookcore.dominio.microestrutura import OfiRolante  # noqa: E402

#: Taxa real medida no banco (última hora de pregão).
SNAP_POR_S = 57.5

LADDER = tuple(
    [(Lado.BID, 178000 - 5 * k, 10 + k) for k in range(5)]
    + [(Lado.ASK, 178005 + 5 * k, 10 + k) for k in range(5)]
)


def _amostras(n: int, preaquecer: int = 10) -> list[float]:
    base = datetime.now(timezone.utc)
    snaps = [
        Snapshot(ts=base.replace(microsecond=i % 1_000_000), t_recv_ns=0,
                 bid=178000.0 + (i % 3), ask=178005.0 + (i % 3), ladder=LADDER)
        for i in range(64)
    ]
    m = OfiRolante()
    for s in snaps[:preaquecer]:
        m.empurra(s)
    ts: list[float] = []
    for i in range(n):
        t0 = time.perf_counter()
        m.empurra(snaps[i % 64])
        ts.append((time.perf_counter() - t0) * 1e6)
    ts.sort()
    return ts


def relata(ts: list[float], rotulo: str) -> dict:
    n = len(ts)

    def p(q: float) -> float:
        return ts[min(int(n * q), n - 1)]

    d = {"p50": p(.50), "p95": p(.95), "p99": p(.99), "p999": p(.999),
         "max": ts[-1], "media": statistics.fmean(ts)}
    print(f"\n=== {rotulo} ({n:,} chamadas) ===")
    print(f"  p50={d['p50']:6.2f}  p95={d['p95']:6.2f}  p99={d['p99']:6.2f}  "
          f"p99.9={d['p999']:7.2f}  max={d['max']:9.2f} us")
    print(f"  a {SNAP_POR_S} snap/s: {d['media'] * SNAP_POR_S / 1000:.4f} ms/s "
          f"= {d['media'] * SNAP_POR_S / 10000:.5f}% de um nucleo")
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200_000)
    ap.add_argument("--gc", choices=["on", "off", "ambos"], default="ambos")
    args = ap.parse_args()

    if args.gc in ("on", "ambos"):
        gc.enable()
        relata(_amostras(args.n), "GC LIGADO (producao)")
    if args.gc in ("off", "ambos"):
        gc.disable()
        relata(_amostras(args.n), "GC DESLIGADO (isola o custo do calculo)")
        gc.enable()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
