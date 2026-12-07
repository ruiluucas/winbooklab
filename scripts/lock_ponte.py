"""Drenagem de `scripts/lock_ponte.py` -> `winbookcore.mt5_unico` (07/12/2026).

ESTE ARQUIVO FOI REESCRITO: a lógica mudou de casa.

POR QUE (revisão do dia, 07/12/2026)
    A versão criada às pressas hoje tinha quatro defeitos medidos:

    (a) `poda_duplicados` mantinha `pids[0]` — "o mais antigo". Errado em
        três frentes: (i) o mais antigo pode ser justamente o que perdeu a
        sessão (autenticação abortada, sem `--portable`); (ii) ordem de
        `os.listdir("/proc")` NÃO é ordem de início, então `pids[0]` podia
        ser qualquer um; (iii) nenhum registro de quem o app estava
        esperando — matar o que o app acabou de lançar faz o `abrir_mt5`
        esperar 90 s por um terminal que ele mesmo matou.
        Agora: `mt5_unico.escolher_oficial` — registro -> sessão válida ->
        ordem de início.

    (b) `argparse.REMAINDER` consome o resto DOS ARGUMENTOS, inclusive
        opções: `lock_ponte.py ./start.sh --poda` põe `--poda` DENTRO de
        `comando`. O caso do dia (`--poda` sem comando) funcionava por
        sorte: `store_true` vem antes do REMAINDER. Mas `--dry` depois do
        comando sumia no argv do filho. Extra: aceitar um comando sem o `--`
        de separação a partir daqui é erro, não atalho.

    (c) `flock` cobria SÓ `start_server.sh`. `start.sh` chama
        `abrir_mt5 subir` e o app (`stack.js`) chama tanto `start_server.sh`
        próprio quanto `abrir_mt5 subir` — nenhum dos dois passava por este
        lock. O 8x de hoje eram 8 caminhos sem lock entre si.
        Agora há UM lock em `mt5_unico.regiao_exclusiva`, usado por todos.

    A ponta `main()` abaixo continua aceitando o mesmo formato por segurança
    do que já aponta para cá, mas não implementa nada de próprio.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core", "python"))

from winbookcore import mt5_unico            # noqa: E402


def terminais_abertos() -> list[int]:
    """Compat: um PID por núcleo wine (ver `mt5_unico.terminais`)."""
    return mt5_unico.terminais_abertos()


def poda_duplicados(dry: bool = False) -> int:
    """Compat: mantém o OFICIAL e mata o resto. Devolve quantos morreram."""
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
