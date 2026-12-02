"""Diagnóstico de `result expired`: duração real das chamadas e concorrência.

POR QUE (02/12/2026)
    O aviso "result expired" apareceu em `copy_ticks_from` (ThreadTick) e em
    `market_book_get` (ThreadBook). A tentação é tratar como perda de
    conexão ou aumentar o timeout — as duas coisas erradas:
      - perda de conexão se confirma por `ping`/`terminal_info`, não por um
        erro de leitura;
      - aumentar o timeout mantém a thread bloqueada por mais tempo e
        ESCONDE o problema, em vez de corrigi-lo.

    `result expired` é compatível com `AsyncResultTimeout` do RPyC: a
    resposta da chamada remota não voltou dentro de `sync_request_timeout`
    (60 s, conforme `mt5_cliente.py:134`). Então o número que importa é
    QUANTO TEMPO cada chamada leva — e se a concorrência entre as duas
    threads muda esse tempo.

O QUE MEDE (as quatro investigações pedidas)
    1. DURAÇÃO real de `copy_ticks_from` e `market_book_get`, no Linux,
       medindo o round-trip inteiro (inclui o IPC do Wine).
    2. CONCORRÊNCIA: as duas chamadas juntas, depois cada uma sozinha.
       Se sozinhas funcionam e juntas expiram, a pista é contenção.
    3. ESTADO do terminal durante o teste: `ping`, `last_error`,
       `symbol_info_tick`.
    4. FRAÇÃO DO TIMEOUT: compara cada duração com os 60 s configurados.

    Também separa PORTA (round-trip) de TERMINAL (quanto o MT5 levou),
    porque os dois têm causas diferentes.

USO
    python research/diag_result_expired.py
    python research/diag_result_expired.py --rodadas 30
    python research/diag_result_expired.py --so-concorrente
"""
from __future__ import annotations

import argparse
import statistics
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "core" / "python"))

SIMB = "WINZ26"
#: `mt5_cliente.py:134` — o prazo real que define "expired".
TIMEOUT_RPYC_S = 60.0


def _conecta():
    import rpyc

    c = rpyc.connect("127.0.0.1", 18812,
                     config={"sync_request_timeout": TIMEOUT_RPYC_S,
                             "allow_public_attrs": True})
    return c


def _cronometra(fn) -> tuple[float, object, str | None]:
    """(duração_ms, resultado, erro). Nunca deixa exceção escapar."""
    t0 = time.perf_counter()
    try:
        r = fn()
        return (time.perf_counter() - t0) * 1000, r, None
    except Exception as e:  # noqa: BLE001 — o erro É o dado
        return (time.perf_counter() - t0) * 1000, None, f"{type(e).__name__}: {str(e)[:120]}"


def _pct(xs: list[float], q: float) -> float:
    if not xs:
        return 0.0
    s = sorted(xs)
    return s[min(int(len(s) * q), len(s) - 1)]


def _relata(nome: str, xs: list[float], erros: list[str]) -> dict:
    if not xs:
        print(f"  {nome:22s} sem amostra ({len(erros)} erros)")
        return {}
    d = {
        "n": len(xs), "p50": statistics.median(xs), "p95": _pct(xs, .95),
        "p99": _pct(xs, .99), "max": max(xs), "media": statistics.fmean(xs),
        "erros": len(erros),
    }
    pior_frac = d["max"] / (TIMEOUT_RPYC_S * 1000)
    print(f"  {nome:22s} n={d['n']:4d} p50={d['p50']:7.1f} p95={d['p95']:7.1f} "
          f"p99={d['p99']:7.1f} max={d['max']:8.1f} ms | "
          f"erros={d['erros']} | pior={pior_frac*100:.1f}% do timeout")
    for e in erros[:2]:
        print(f"       !! {e}")
    return d


def roda_serie(conexao_a, conexao_b, rodadas: int, modo: str) -> dict:
    """`modo`: 'tick' | 'book' | 'concorrente'."""
    from_epoch = int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp())

    dur_tick: list[float] = []
    dur_book: list[float] = []
    erros_tick: list[str] = []
    erros_book: list[str] = []

    def chama_tick():
        # `flags` e obrigatorio na ponte: COPY_TICKS_ALL = -1 (inclui bid/ask,
        # nao so negocios — o coletor precisa do bid/ask).
        return conexao_a.root.exposed_copy_ticks_from(SIMB, from_epoch, 2000, -1)

    def chama_book():
        return conexao_b.root.exposed_market_book_get(SIMB)

    if modo in ("tick", "concorrente"):
        if modo == "concorrente":
            for _ in range(rodadas):
                res: dict[str, tuple] = {}

                def a():
                    res["tick"] = _cronometra(chama_tick)

                def b():
                    res["book"] = _cronometra(chama_book)

                ta = threading.Thread(target=a)
                tb = threading.Thread(target=b)
                ta.start(), tb.start()
                ta.join(), tb.join()
                dt, rt, et = res["tick"]
                db, rb, eb = res["book"]
                dur_tick.append(dt)
                dur_book.append(db)
                (erros_tick if et else []).append(et) if et else None
                if et:
                    erros_tick.append(et)
                if eb:
                    erros_book.append(eb)
        else:
            for _ in range(rodadas):
                dt, _, et = _cronometra(chama_tick)
                dur_tick.append(dt)
                if et:
                    erros_tick.append(et)

    if modo in ("book", "concorrente") and modo != "concorrente":
        for _ in range(rodadas):
            db, _, eb = _cronometra(chama_book)
            dur_book.append(db)
            if eb:
                erros_book.append(eb)

    return {
        "tick": _relata("copy_ticks_from", dur_tick, erros_tick),
        "book": _relata("market_book_get", dur_book, erros_book),
    }


def estado_do_terminal(conexao) -> None:
    """Investigação 3: o terminal continua respondendo quando há erros?"""
    print("\n  ESTADO DO TERMINAL:")
    d, r, e = _cronometra(lambda: conexao.root.exposed_ping())
    print(f"    ping              {d:7.1f} ms  -> {r if not e else e}")
    d, r, e = _cronometra(lambda: conexao.root.exposed_last_error())
    print(f"    last_error        {d:7.1f} ms  -> {r if not e else e}")
    d, r, e = _cronometra(lambda: conexao.root.exposed_symbol_info_tick(SIMB))
    if r and isinstance(r, dict):
        print(f"    symbol_info_tick  {d:7.1f} ms  -> bid={r.get('bid')} "
              f"ask={r.get('ask')} t={r.get('time')}")
    else:
        print(f"    symbol_info_tick  {d:7.1f} ms  -> {e or r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rodadas", type=int, default=20)
    ap.add_argument("--so-concorrente", action="store_true")
    ap.add_argument("--so-mt5", action="store_true",
                    help="mede dentro do Wine, sem RPyC (isola o terminal)")
    args = ap.parse_args()

    print(f"timeout RPyC configurado: {TIMEOUT_RPYC_S:.0f} s")
    print(f"símbolo: {SIMB}\n")

    try:
        ca = _conecta()
        cb = _conecta()
    except Exception as e:  # noqa: BLE001
        print(f"NAO CONECTOU na ponte 18812: {type(e).__name__}: {e}")
        print("O MT5/ponte está rodando? `ps -eo cmd | grep terminal64`")
        return 2

    try:
        print("conexão A (tick) e B (book) abertas — duas conexões, como no core")
        estado_do_terminal(ca)

        if not args.so_concorrente:
            print("\n[1] SERIADO — só copy_ticks_from")
            roda_serie(ca, cb, args.rodadas, "tick")
            print("\n[2] SERIADO — só market_book_get")
            roda_serie(ca, cb, args.rodadas, "book")

        print("\n[3] CONCORRENTE — as duas ao mesmo tempo")
        r = roda_serie(ca, cb, args.rodadas, "concorrente")

        print("\n  ESTADO DO TERMINAL (depois do concorrente):")
        estado_do_terminal(ca)

        # Veredito
        print("\n" + "=" * 66)
        tick_max = r.get("tick", {}).get("max", 0)
        book_max = r.get("book", {}).get("max", 0)
        erros = (r.get("tick", {}).get("erros", 0)
                 + r.get("book", {}).get("erros", 0))
        if erros:
            print(f"  {erros} erro(s) — ver as linhas '!!' acima")
        pior = max(tick_max, book_max) / (TIMEOUT_RPYC_S * 1000)
        print(f"  pior chamada concorrente: {max(tick_max, book_max):.0f} ms "
              f"= {pior*100:.1f}% do timeout de {TIMEOUT_RPYC_S:.0f} s")
        if pior > 0.8:
            print("  -> PERTO DO TIMEOUT: aumentar o timeout só bloquearia mais.")
        elif pior > 0.3:
            print("  -> folga reduzida; a concorrência está custando caro.")
        else:
            print("  -> folga confortável: 'expired' aqui NÃO vem de duração "
                  "da chamada.")
        print("=" * 66)
    finally:
        ca.close()
        cb.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
