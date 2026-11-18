"""Mede o custo REAL de MotorA9.passo() no regime de producao.

Duas descobertas desta auditoria que o docstring do proprio motor subestima:

  1. `_recalcula()` chama `zonas_de(list(self.mids))` a cada passo. `zonas_de`
     faz `arredonda_tick()` (com math.floor) em TODOS os mids da janela curta:
     com JAN_MEMORIA=6000 sao 6000 chamadas Python por passo.
  2. `zigzag(mids_dia)` cresce linear no dia (O(n) por passo).

main.py chama `passo()` a cada PASSO_S=0.1 s (10 Hz).

Uso:
    /home/rui/Projetos/quant-lab/.venv/bin/python scripts/auditoria/bench_passo.py
"""
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(AQUI, "..", "..", "core", "python")))

from winbookcore import estrategia as est  # noqa: E402


def serie(n):
    """Serie com pernadas de ~200 pts (importa so o custo, nao o valor)."""
    mids, p = [], 172_000.0
    for i in range(n):
        p += 5.0 if (i // 40) % 2 == 0 else -5.0
        mids.append(p)
    return mids


def mede(n, n_rep=3):
    mids = serie(n)
    motor = est.MotorA9(modo="paper")
    motor.mids.extend(mids[-est.JAN_MEMORIA:])   # janela curta CHEIA = pior caso
    motor.mids_dia.extend(mids)
    motor.ultimo_mid = mids[-1]
    motor.ativo = True
    t0 = time.perf_counter()
    for _ in range(n_rep):
        motor.passo()
    return (time.perf_counter() - t0) / n_rep * 1000, len(motor.pernadas)


def so_zigzag(n, n_rep=3):
    mids = serie(n)
    t0 = time.perf_counter()
    for _ in range(n_rep):
        est.zigzag(mids, est.FILTRO_ZIG)
    return (time.perf_counter() - t0) / n_rep * 1000


def so_zonas(n_rep=3):
    mids = serie(est.JAN_MEMORIA)
    t0 = time.perf_counter()
    for _ in range(n_rep):
        est.zonas_de(mids)
    return (time.perf_counter() - t0) / n_rep * 1000


if __name__ == "__main__":
    print(f"JAN_MEMORIA={est.JAN_MEMORIA}  PASSO_S do main.py = 0.1 (10 Hz)\n")
    print(f"{'snaps_dia':>10s} {'passo ms':>9s} {'% ciclo':>8s} | {'zigzag ms':>10s}")
    for n in (6_000, 20_000, 40_000, 60_000, 83_000, 120_000):
        ms, pern = mede(n)
        print(f"{n:10d} {ms:9.1f} {ms / 100:7.0f}% | {so_zigzag(n):10.1f}")

    z = so_zonas()
    print(f"\nzonas_de sozinho ({est.JAN_MEMORIA} mids): {z:.1f} ms "
          f"-> {z / 100:.0f}% do ciclo de 100 ms")
