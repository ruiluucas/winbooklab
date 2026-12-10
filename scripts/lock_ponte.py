from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core", "python"))

from winbookcore import mt5_unico            # noqa: E402

def terminais_abertos() -> list[int]:
    return mt5_unico.terminais_abertos()

def poda_duplicados(dry: bool = False) -> int:
    with mt5_unico.regiao_exclusiva():
        return len(mt5_unico.poda(dry=dry))

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Compat. Use `python -m winbookcore.mt5_unico`.")
    ap.add_argument("--poda", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("resto", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    if args.poda:
        return 0 if poda_duplicados(dry=args.dry) >= 0 else 1
    if not args.resto:
        print("uso: lock_ponte.py --poda [--dry] | <comando...>", file=sys.stderr)
        return 2
    comando = list(args.resto)
    if comando[0] == "--":
        comando = comando[1:]
    import subprocess
    with mt5_unico.regiao_exclusiva():
        mt5_unico.poda()
        return subprocess.call(comando)

if __name__ == "__main__":
    raise SystemExit(main())
