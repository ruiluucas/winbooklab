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
Um `rpyc.Service` RESTRITO: so os metodos `exposed_*` declarados em
`MT5Service`, mais nada. Antes era `SlaveService`, que expoe
`execute`/`eval`/`getattr` remotos — RCE por design para quem alcanca a
porta, com o MT5 logado. Ver o docstring da classe.

`allow_public_attrs` e `allow_pickle` = False: sozinhos, os dois reabrem o
escape mesmo com `Service` restrito (`__class__`, `__reduce__`).
Nada de logica de negocio aqui — so a ligacao com o terminal MT5.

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


class MT5Service(rpyc.Service):
    """Serviço RPyC RESTRITO — só os métodos abaixo, mais nada.

    POR QUE NÃO `SlaveService` (mudança de 23/11/2026)
        `SlaveService` expõe `execute`, `eval` e `getattr` remotos: quem
        alcança a porta roda CÓDIGO PYTHON ARBITRÁRIO dentro do Wine, com o
        MT5 logado. Não era problema enquanto a porta ficava em 127.0.0.1, mas
        era RCE por design esperando um bind errado.

        Aqui cada operação é declarada. Não há como chamar nada que não esteja
        nesta lista, mesmo com acesso à porta.

        BÔNUS DE DESEMPENHO: com métodos explícitos o `copy_ticks_from` já
        devolve tuplas prontas numa chamada só, em vez de o cliente iterar o
        ndarray campo a campo (8 round-trips por tick, medido ~11 s por 500).
    """

    def on_connect(self, conn):
        print(f">>> cliente conectado: {conn}", flush=True)

    def on_disconnect(self, conn):
        print(f">>> cliente saiu: {conn}", flush=True)

    def exposed_ping(self) -> str:
        return "pong"

    def exposed_copy_ticks_from(self, symbol: str, from_epoch_s: int,
                                count: int, flags: int):
        """Negócios a partir de `from_epoch_s`, JA convertidos para tuplas.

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

    def exposed_market_book_get(self, symbol: str):
        """Livro L2: lista de (tipo, preco, volume). tipo 1=ASK, 2=BID."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        livro = mt5.market_book_get(symbol)
        if livro is None:
            return []
        try:
            return [(int(x["type"]), float(x["price"]), float(x["volume"]))
                    for x in livro]
        except (ValueError, KeyError, TypeError):
            return []

    def exposed_symbol_info_tick(self, symbol: str) -> dict | None:
        """Último tick conhecido, como dict simples (ou None)."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        t = mt5.symbol_info_tick(symbol)
        if t is None:
            return None
        return {"time": int(t.time), "bid": float(t.bid), "ask": float(t.ask),
                "last": float(t.last), "volume": float(t.volume),
                "time_msc": int(t.time_msc), "flags": int(t.flags),
                "volume_real": float(getattr(t, "volume_real", 0.0) or 0.0)}

    def exposed_terminal_info(self) -> dict | None:
        """Estado do terminal (None = MT5 fechado/não logado)."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        info = mt5.terminal_info()
        if info is None:
            return None
        return {"connected": bool(info.connected), "path": info.path,
                "company": info.company, "build": int(info.build or 0)}

    def exposed_agora_servidor(self) -> int:
        """Segundo epoch NO RELÓGIO DO SERVIDOR (o único que o MT5 aceita).

        O cliente usa para converter `time.time()` local em hora do servidor
        sem precisar de um tick.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415
        import time

        try:
            symbol = self._simbolo
        except AttributeError:
            symbol = None
        if symbol:
            t = mt5.symbol_info_tick(symbol)
            if t is not None and t.time:
                return int(t.time)
        return int(time.time())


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
        # SEM `allow_public_attrs` nem `allow_pickle`.
        # O primeiro deixa o cliente acessar QUALQUER atributo do serviço
        # (inclusive `_simbolo`, `__class__`, módulos) — é o vetor clássico de
        # escape do RPyC mesmo com `Service` restrito. O segundo deixa o
        # cliente mandar pickle arbitrário, que executa no `__reduce__`.
        # Os métodos abaixo devolvem só tipos primitivos, então não precisa.
        protocol_config={"allow_public_attrs": False, "allow_pickle": False},
    )
    try:
        server.start()
    except KeyboardInterrupt:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
