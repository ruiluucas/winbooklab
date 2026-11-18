#!/usr/bin/env python3
"""server.py — servidor RPyC da ponte MT5 (roda DENTRO do Wine/Proton).

Este arquivo e o equivalente em fonte do `mt5server.exe` (PyInstaller). Rodar
este `.py` com o Python nativo do Wine nao e confiavel: o Python do Wine raramente
esta instalado. Na pratica o binario lançado pela ponte e o `mt5server.exe`
(que e este mesmo servico empacotado), invocado assim:

    wine mt5server.exe -p 18812

Por que RPyC e nao um protocolo proprio
---------------------------------------
RPyC serializa qualquer objeto Python com pickle e executa codigo remoto
(`conn.eval`, `conn.execute`). Nao existe cliente RPyC em Rust/Go e reimplementar
o protocolo seria inviavel. Por isso a ponte E um processo Python dentro do Wine.

O que este servico expoe
------------------------
Um `SlaveService` (o same do `rpyc_classic --mode threaded`): o cliente faz
`conn.execute("import MetaTrader5 as mt5")` e a partir dai chama a API no lado
remoto. Nada de logica de negocio aqui — so a ligacao com o terminal MT5.

Pegadinha do pickling (POR QUE `_plain`)
----------------------------------------
As funcoes `mt5.terminal_info()`, `account_info()`, `symbol_info()` devolvem
namedtuples definidas no binario PyInstaller (classe `TerminalInfo` em
`builtins`). Ao atravessar o RPyC, o `obtain()`/pickle tenta resolver a classe
no cliente Linux e explode com:

    Can't pickle <class 'TerminalInfo'>: attribute lookup TerminalInfo on
    builtins failed

Solucao: o cliente usa `_plain()` (no lado REMOTO) ou serializa com
`json.dumps(..., default=str)` ANTES de atravessar. O health usa a segunda
forma (ver health.sh / python/healthcheck.py).

Uso
---
    python3 server.py [-p PORTA]     # equivalencia funcional ao mt5server.exe

Normalmente NAO chamado a mao: use `./start.sh`.
"""
from __future__ import annotations

import argparse
import sys

try:
    import rpyc
    from rpyc.utils.server import ThreadedServer
except ImportError:  # pragma: no cover
    sys.exit("ERRO: rpyc nao instalado. Rode dentro de um venv com rpyc>=6.")


class MT5Service(rpyc.SlaveService):
    """Servico RPyC exposto a ponte. SlaveService = exec/getattr remotos."""


def main() -> int:
    ap = argparse.ArgumentParser(description="Ponte RPyC MT5 (roda no Wine).")
    ap.add_argument("-p", "--port", type=int, default=18812, help="porta TCP (default 18812)")
    ap.add_argument("--host", default="localhost", help="interface de bind (default localhost)")
    args = ap.parse_args()

    print(f">>> mt5server escutando em {args.host}:{args.port}", flush=True)
    server = ThreadedServer(
        MT5Service,
        hostname=args.host,
        port=args.port,
        protocol_config={"allow_public_attrs": True, "allow_pickle": True},
    )
    try:
        server.start()
    except KeyboardInterrupt:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
