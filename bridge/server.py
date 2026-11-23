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

    def exposed_copy_ticks_from(self, symbol: str, from_epoch_s: int,
                                count: int, flags: int):
        """Negocios a partir de `from_epoch_s`, JA convertidos para tuplas.

        `from_epoch_s` em SEGUNDOS epoch (o MT5 quer segundos aqui, nao ms).
        `flags`: COPY_TICKS_TRADE (2) so negocios, ALL (-1) inclui bid/ask.

        Devolve lista de (time, bid, ask, last, volume, time_msc, flags,
        volume_real). Ver `_converte_ticks` para o porque de nao devolver o
        ndarray do numpy.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415 — so existe dentro do Wine

        ticks = mt5.copy_ticks_from(symbol, int(from_epoch_s), int(count),
                                    int(flags))
        return _converte_ticks(ticks)


# Constantes do MT5 para `copy_ticks_from`. Redefinidas aqui porque o servico
# roda DENTRO do Wine e nao deve importar MetaTrader5 so para isto.
COPY_TICKS_ALL = -1
COPY_TICKS_INFO = 1
COPY_TICKS_TRADE = 2

#: Colunas devolvidas, na ordem em que a tupla sai. Sao as que o coletor usa.
_CAMPOS_TICK = ("time", "bid", "ask", "last", "volume", "time_msc",
                "flags", "volume_real")


def _converte_ticks(ticks) -> list:
    """numpy.ndarray estruturado -> lista de tuplas Python puras.

    POR QUE ISTO EXISTE (invariante de performance RPyC)
        `mt5.copy_ticks_from` devolve um `numpy.ndarray` DENTRO do Wine. Se o
        array atravessasse o RPyC, CADA acesso a `t['last']` no lado Linux
        seria uma chamada de rede — iterar 2000 trades custaria 2000×8
        round-trips (~16 mil idas e voltas) em vez de uma.

        Convertendo AQUI, dentro da ponte, o array nunca cruza a rede: o
        cliente recebe uma lista de tuplas prontas. Custo: uma serializacao
        de ~2000 tuplas, que o pickle faz de uma vez.

    Devolve [] quando nao ha tick (MT5 devolve None ou array vazio).
    """
    # `if ticks:` estoura com ndarray ("truth value of an array is ambiguous").
    # É preciso testar `is None` PRIMEIRO e usar `len()`, nunca o `if` direto.
    if ticks is None:
        return []
    try:
        n = len(ticks)
    except TypeError:
        return []
    if n == 0:
        return []
    saida = []
    for t in ticks:
        try:
            saida.append((
                int(t["time"]),
                float(t["bid"]),
                float(t["ask"]),
                float(t["last"]),
                float(t["volume"]),
                int(t["time_msc"]),
                int(t["flags"]),
                float(t["volume_real"]),
            ))
        except (ValueError, KeyError, TypeError):
            # Tick malformado não pode derrubar o lote: um registro perdido é
            # melhor que 2000 perdidos.
            continue
    return saida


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
