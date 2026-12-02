"""Quanto o MT5 leva DENTRO do Wine, e o que ele diz sobre isso.

POR QUE (02/12/2026)
    Medido pelo RPyC, `copy_ticks_from` levava ~185 ms e devolvia ZERO ticks,
    enquanto `ping` (0,4 ms) e `market_book_get` (0,7 ms) estavam saudáveis.
    Isso localiza a lentidão DENTRO do MT5 — mas não diz o que ele está
    fazendo nesse tempo nem por que devolve vazio.

    Este script roda no Python do Wine (winpy), sem RPyC no meio, e mede:
      - o custo puro de `copy_ticks_from` em várias janelas/counts
      - `last_error()` imediatamente depois (o MT5 registra o motivo)
      - se o símbolo está visível/selecionado (Market Watch aberto)
      - o que `copy_ticks_range` faz, como caminho alternativo

    Sem RPyC o número é o do terminal. Se aqui der 0,4 ms e pelo RPyC der
    185 ms, o custo é da ponte — e a investigação muda de lado.

COMO RODA
    ~/.local/share/mt5/winpy/python.exe research/diag_mt5_interno.py
    (precisa do WINEPREFIX correto; use scripts/winbooklab.sh como referência)
"""
from __future__ import annotations

import time

SIMB = "WINZ26"


def _cronometra(fn, n=5):
    """(median_ms, ultimo_resultado, ultimo_erro)."""
    tempos = []
    ultimo = None
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            ultimo = fn()
            erro = None
        except Exception as e:  # noqa: BLE001
            ultimo = None
            erro = f"{type(e).__name__}: {e}"
        tempos.append((time.perf_counter() - t0) * 1000)
    tempos.sort()
    return tempos[len(tempos) // 2], ultimo, erro


def main() -> int:
    import MetaTrader5 as mt5

    # INICIALIZA. Sem `initialize()`, TODA chamada devolve -10004
    # ("No IPC connection") em 0,0 ms — e a leitura ingenua disso seria
    # "ninguem esta com o terminal". O terminal ESTA aberto: o que falta e a
    # conexao IPC deste processo com ele.
    #   Reutiliza o prefixo do Wine e a pasta /portable do terminal; se o
    #   terminal ja estiver rodando, `initialize` se ANEXA a ele.
    import sys

    caminho_terminal = getattr(sys, "argv", [None])
    ok = mt5.initialize() if len(caminho_terminal) < 2 else mt5.initialize(
        caminho_terminal[1])
    print(f"initialize() -> {ok} | last_error={mt5.last_error()}")
    if not ok:
        print("  NAO inicializou: sem IPC nao ha o que medir.")
        return 3

    print("\n=== TERMINAL ===")
    ti = mt5.terminal_info()
    if ti is None:
        print(f"  terminal_info() = None | last_error = {mt5.last_error()}")
    else:
        print(f"  path={getattr(ti, 'path', '?')}")
        print(f"  build={getattr(ti, 'build', '?')} | connected={getattr(ti, 'connected', '?')} "
              f"| community={getattr(ti, 'community_account', '?')}")

    print("\n=== SIMBOLO ===")
    si = mt5.symbol_info(SIMB)
    if si is None:
        print(f"  symbol_info({SIMB}) = None | last_error = {mt5.last_error()}")
        print("  -> simbolo NAO tem Market Watch; copy_ticks_from devolve vazio")
    else:
        print(f"  visible={si.visible} | select={si.select} | spread={si.spread}")
    tick = mt5.symbol_info_tick(SIMB)
    print(f"  symbol_info_tick: {tick}")

    print("\n=== CUSTO PURO: copy_ticks_from (por count) ===")
    agora = int(time.time())
    print(f"{'count':>8} {'mediana':>10} {'tipo':>12} {'n':>6} last_error")
    for count in (100, 1000, 10000, 100000):
        ms, r, e = _cronometra(
            lambda c=count: mt5.copy_ticks_from(SIMB, agora - 3600, c,
                                                mt5.COPY_TICKS_ALL))
        le = mt5.last_error()
        if e:
            print(f"{count:>8} {ms:>9.1f}ms {e[:30]:>12} {'-':>6} {le}")
            continue
        n = 0 if r is None else len(r)
        tipo = type(r).__name__
        print(f"{count:>8} {ms:>9.1f}ms {tipo:>12} {n:>6} {le}")

    print("\n=== copy_ticks_range (caminho alternativo) ===")
    import datetime as dt

    de = dt.datetime.now() - dt.timedelta(minutes=10)
    ate = dt.datetime.now()
    ms, r, e = _cronometra(
        lambda: mt5.copy_ticks_range(SIMB, de, ate, mt5.COPY_TICKS_ALL))
    n = 0 if r is None else len(r)
    print(f"  10 min atras, ALL: {ms:.1f} ms | n={n} | "
          f"{e or mt5.last_error()}")

    print("\n=== book (comparacao) ===")
    ms, r, e = _cronometra(lambda: mt5.market_book_get(SIMB))
    n = 0 if r is None else len(r)
    print(f"  market_book_get: {ms:.1f} ms | n={n} | {e or mt5.last_error()}")

    print("\n=== ping do proprio MT5 ===")
    ms, r, e = _cronometra(lambda: mt5.symbol_info_tick(SIMB))
    print(f"  symbol_info_tick: {ms:.2f} ms | {e or mt5.last_error()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
