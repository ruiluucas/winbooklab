from __future__ import annotations

import argparse
import datetime
import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402

CACHE = os.path.join(RAIZ, "research", "cache")

DIAS_PADRAO = ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26",
               "2026-12-08", "2026-12-09"]

ABRE, FECHA = datetime.time(9, 0), datetime.time(18, 25)

def _chave(dia: str) -> str:
    return dia.replace("-", "")

def caminho_ticks(dia: str) -> str:
    return os.path.join(CACHE, f"ticks_{_chave(dia)}.parquet")

def caminho_book(dia: str) -> str:
    return os.path.join(CACHE, f"book_{_chave(dia)}.parquet")

def _normaliza_ns(df: pd.DataFrame, col: str) -> pd.DataFrame:
    s = pd.to_datetime(df[col], utc=True)
    df[col] = s.astype("datetime64[ns, UTC]")
    return df

def _filtra_pregao(df: pd.DataFrame, col: str = "ts") -> pd.DataFrame:
    t = df[col].dt.tz_convert("America/Sao_Paulo").dt.time
    m = (t >= ABRE) & (t <= FECHA)
    return df[m].reset_index(drop=True)

def grava_dia(cur, dia: str) -> dict:
    os.makedirs(CACHE, exist_ok=True)
    print(f"  {dia}: lendo banco…", flush=True)
    ticks = M.carrega_ticks(cur, dia)
    book = M.carrega_book(cur, dia)
    n_t, n_b = len(ticks), len(book)

    ticks = _normaliza_ns(ticks, "ts")
    ticks = ticks[(ticks["last"] > 0) & (ticks["volume"] > 0)]
    ticks = _filtra_pregao(ticks)
    ticks.to_parquet(caminho_ticks(dia), index=False, compression="zstd")

    book = _normaliza_ns(book, "ts")
    book = _filtra_pregao(book)
    book.to_parquet(caminho_book(dia), index=False, compression="zstd")

    res = {
        "dia": dia,
        "ticks_banco": n_t, "ticks_cache": len(ticks),
        "book_banco": n_b, "book_cache": len(book),
        "kb_ticks": os.path.getsize(caminho_ticks(dia)) // 1024,
        "kb_book": os.path.getsize(caminho_book(dia)) // 1024,
    }
    print(f"    ticks {len(ticks):>7,} ({res['kb_ticks']:>6,} KB) | "
          f"book {len(book):>8,} ({res['kb_book']:>7,} KB) | "
          f"tick descartado {n_t - len(ticks):,}", flush=True)
    return res

def carrega_dia(dia: str):
    for p in (caminho_ticks(dia), caminho_book(dia)):
        if not os.path.exists(p):
            raise FileNotFoundError(
                f"cache ausente: {p}\n"
                f"rode: python research/cache_parquet.py --dias {dia}")
    ticks = pd.read_parquet(caminho_ticks(dia))
    book = pd.read_parquet(caminho_book(dia))
    return ticks, book

def principal() -> int:
    ap = argparse.ArgumentParser(description="Cache parquet dos pregões.")
    ap.add_argument("--dias", nargs="*", default=None,
                    help="YYYY-MM-DD; default = os 6 auditados")
    ap.add_argument("--forcar", action="store_true",
                    help="regera mesmo se o parquet já existe")
    a = ap.parse_args()

    dias = a.dias or DIAS_PADRAO
    cur = M.conecta().cursor()
    res = []
    for d in dias:
        if not a.forcar and os.path.exists(caminho_ticks(d)) and \
                os.path.exists(caminho_book(d)):
            print(f"  {d}: já em cache (use --forcar)")
            continue
        try:
            res.append(grava_dia(cur, d))
        except Exception as e:  # noqa: BLE001
            print(f"  {d}: FALHOU — {type(e).__name__}: {e}")

    print()
    print("=" * 78)
    print(f"{'dia':12s} {'ticks':>9s} {'book':>10s} {'MB ticks':>9s} {'MB book':>9s}")
    print("-" * 78)
    for r in res:
        print(f"{r['dia']:12s} {r['ticks_cache']:>9,} {r['book_cache']:>10,} "
              f"{r['kb_ticks'] / 1024:>9.1f} {r['kb_book'] / 1024:>9.1f}")
    if res:
        tot = sum(r["kb_ticks"] + r["kb_book"] for r in res) / 1024
        print("-" * 78)
        print(f"{'TOTAL':12s} {'':>9s} {'':>10s} {'':>9s} {tot:>8.1f} MB")
    return 0

if __name__ == "__main__":
    raise SystemExit(principal())
