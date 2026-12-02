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


def _plano(obj):
    """Serializa para STRING JSON antes de atravessar o RPyC.

    POR QUE (01/12/2026)
        Sem isto, um `dict` devolvido por `exposed_initialize` chega ao cliente
        como `netref` (`<netref class 'rpyc.core.netref.builtins.dict'>`), e
        cada `.get()` vira chamada remota que o servidor RECUSA
        (`AttributeError: cannot access 'get'`) — porque a ponte é restrita de
        propósito. O erro aparece no traceback do Wine e engana quem depura
        olhando o lado Linux.

        JSON atravessa como texto, desserializa localmente, e não reabre nada:
        continua sem `eval`, sem `execute`, sem pickle do cliente.
    """
    import json  # noqa: PLC0415

    return json.dumps(obj, default=str)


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

    # --------------------------------------------------------- ciclo de vida --
    # Os quatro abaixo fecham a lista que o `mt5_cliente.py` chama. Sem eles o
    # core só funcionava contra `SlaveService`, que paga `execute`/`eval`
    # remotos (RCE) em troca de acesso irrestrito ao módulo.

    def exposed_initialize(self) -> dict:
        """`mt5.initialize()` → {ok, erro}. Nunca levanta: erro é dado.

        IDEMPOTENTE DE PROPÓSITO (01/12/2026)
            O cliente chama isto no `conectar()`. `mt5.initialize()` de novo
            numa sessão viva RESETA as assinaturas: o `market_book_add` feito
            antes vira inócuo e `market_book_get` passa a devolver [] para
            sempre — sem erro nenhum. Era o que acontecia a cada reconexão do
            coletor (a cada ~30 s, porque ele reassina).

            O servidor já inicializa no boot (ver `main`). Aqui só se verifica
            se há terminal; não se reabre sessão.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            info = mt5.terminal_info()
        except Exception as e:  # noqa: BLE001 — DLL ausente, Wine sem X, etc.
            return _plano({"ok": False, "erro": f"terminal_info levantou: {e}"})
        if info is None:
            # Sem sessão: aí sim precisa abrir.
            try:
                ok = bool(mt5.initialize())
            except Exception as e:  # noqa: BLE001
                return _plano({"ok": False, "erro": f"initialize levantou: {e}"})
            try:
                codigo, msg = mt5.last_error()
            except Exception:  # noqa: BLE001
                codigo, msg = 0, ""
            return _plano({"ok": ok, "erro_codigo": int(codigo or 0),
                           "erro_msg": msg or ""})
        try:
            codigo, msg = mt5.last_error()
        except Exception:  # noqa: BLE001
            codigo, msg = 0, ""
        return _plano({"ok": True, "erro_codigo": int(codigo or 0),
                       "erro_msg": msg or "", "reusada": True})

    def exposed_last_error(self) -> tuple:
        """`(codigo, mensagem)` da última falha do MT5."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            codigo, msg = mt5.last_error()
            return _plano([int(codigo or 0), msg or ""])
        except Exception as e:  # noqa: BLE001
            return _plano([-1, f"last_error falhou: {e}"])

    def exposed_shutdown(self) -> bool:
        """`mt5.shutdown()`. Fecha a sessão do MT5 DENTRO do Wine.

        Chamado no `parar()` do coletor. Devolve False se já estava fechado,
        que é estado normal em reassinatura — não é erro.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            return bool(mt5.shutdown())
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------- símbolo --

    def exposed_symbol_select(self, symbol: str, ativa: bool = True) -> bool:
        """Põe/tira o símbolo do Market Watch. Sem isto `symbol_info_tick`
        devolve None para sempre — defeito observado em 25/11/2026, quando o
        MT5 reiniciou com o Market Watch vazio."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            return bool(mt5.symbol_select(symbol, bool(ativa)))
        except Exception:  # noqa: BLE001
            return False

    def exposed_market_book_add(self, symbol: str) -> bool:
        """Assina o livro L2. Sem assinatura o `market_book_get` devolve None."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            return bool(mt5.market_book_add(symbol))
        except Exception:  # noqa: BLE001
            return False

    # --------------------------------------------------------------- ordem ---

    def exposed_order_send(self, request: dict) -> dict:
        """`mt5.order_send(request)` → dict com o retcode e o que deu.

        O request atravessa como dict puro (não `MqlTradeRequest`), então o
        cliente monta os campos aqui. `retcode == 10009` (DONE) é a única
        resposta que significa ordem executada; o resto é recusa e o texto
        importa para o log de auditoria.

        SEGURANÇA: este método NÃO valida autorização — quem autoriza é o
        domínio (`dois_cadeados`). Ele é o braço, não o cérebro; e é por isso
        que a exposição aqui é aceitável onde `execute` não era.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            r = mt5.order_send(request)
        except Exception as e:  # noqa: BLE001
            return _plano({"retcode": -1,
                           "comment": f"order_send levantou: {e}"})
        if r is None:
            codigo, msg = mt5.last_error()
            return _plano({"retcode": int(codigo or -1),
                           "comment": f"None: {msg}"})
        return _plano({"retcode": int(getattr(r, "retcode", -1)),
                       "deal": int(getattr(r, "deal", 0) or 0),
                       "order": int(getattr(r, "order", 0) or 0),
                       "volume": float(getattr(r, "volume", 0.0) or 0.0),
                       "price": float(getattr(r, "price", 0.0) or 0.0),
                       "comment": str(getattr(r, "comment", "") or "")})

    def exposed_positions_get(self, symbol: str | None = None):
        """Posições ABERTAS na corretora, como dicts planos.

        POR QUE ISTO EXISTE (02/12/2026 — reconciliação real)
            `order_send` devolve `retcode`; mas quando a conexão cai DEPOIS de
            o servidor aceitar a ordem, o cliente recebe exceção e não tem como
            saber se a ordem entrou. Sem consulta posterior, a única saída
            segura era presumir o pior dos dois mundos — e presumir "não
            executou" quando a corretora executou deixa posição fantasma.

            Com `positions_get` o cliente pergunta em vez de adivinhar.

        `symbol` None lista todas; com símbolo, filtra. Devolve lista (vazia
        quando não há posição — que é diferente de erro, e o cliente precisa
        distinguir os dois).
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            if symbol:
                pos = mt5.positions_get(symbol=symbol)
            else:
                pos = mt5.positions_get()
        except Exception as e:  # noqa: BLE001
            return _plano({"erro": f"positions_get levantou: {e}"})
        if pos is None:
            codigo, msg = mt5.last_error()
            return _plano({"erro": f"{codigo}: {msg}"})
        return _plano([{
            "ticket": int(getattr(p, "ticket", 0) or 0),
            "symbol": str(getattr(p, "symbol", "") or ""),
            "type": int(getattr(p, "type", -1)),
            "volume": float(getattr(p, "volume", 0.0) or 0.0),
            "price_open": float(getattr(p, "price_open", 0.0) or 0.0),
            "price_current": float(getattr(p, "price_current", 0.0) or 0.0),
            "sl": float(getattr(p, "sl", 0.0) or 0.0),
            "tp": float(getattr(p, "tp", 0.0) or 0.0),
            "profit": float(getattr(p, "profit", 0.0) or 0.0),
            "time": int(getattr(p, "time", 0) or 0),
            "magic": int(getattr(p, "magic", 0) or 0),
            "comment": str(getattr(p, "comment", "") or ""),
        } for p in pos])

    def exposed_history_deals_get(self, de_epoch_s: int, ate_epoch_s: int,
                                  symbol: str | None = None):
        """Negócios FECHADOS no intervalo, como dicts planos.

        Complementa `positions_get`: posição que fechou entre o envio e a
        consulta não aparece mais como aberta, e só o histórico a encontra.

        `de_epoch_s`/`ate_epoch_s` em SEGUNDOS epoch (o MT5 quer datetime, e
        a conversão acontece aqui para o cliente não precisar de timezone).
        """
        import datetime as dt

        import MetaTrader5 as mt5  # noqa: PLC0415

        depois = dt.datetime.fromtimestamp(int(de_epoch_s))
        antes = dt.datetime.fromtimestamp(int(ate_epoch_s))
        try:
            if symbol:
                ds = mt5.history_deals_get(depois, antes, group=f"*{symbol}*")
            else:
                ds = mt5.history_deals_get(depois, antes)
        except Exception as e:  # noqa: BLE001
            return _plano({"erro": f"history_deals_get levantou: {e}"})
        if ds is None:
            codigo, msg = mt5.last_error()
            return _plano({"erro": f"{codigo}: {msg}"})
        return _plano([{
            "ticket": int(getattr(d, "ticket", 0) or 0),
            "order": int(getattr(d, "order", 0) or 0),
            "position_id": int(getattr(d, "position_id", 0) or 0),
            "symbol": str(getattr(d, "symbol", "") or ""),
            "type": int(getattr(d, "type", -1)),
            "entry": int(getattr(d, "entry", -1)),
            "volume": float(getattr(d, "volume", 0.0) or 0.0),
            "price": float(getattr(d, "price", 0.0) or 0.0),
            "profit": float(getattr(d, "profit", 0.0) or 0.0),
            "time": int(getattr(d, "time", 0) or 0),
            "magic": int(getattr(d, "magic", 0) or 0),
            "comment": str(getattr(d, "comment", "") or ""),
        } for d in ds])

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
        # JSON, nao lista crua: lista devolvida pelo RPyC chega como
        # `netref.builtins.list` — tipo REMOTO, nao lista local. Iterar por
        # item vira round-trip e o custo volta a ser o de antes, que e
        # exatamente o que esta ponte existe para matar.
        # MEDIDO 01/12/2026: 200 ticks voltavam como `<netref ... list>` e o
        # coletor ficava com n_tick=0.
        return _plano(_converte_ticks(ticks))

    def exposed_market_book_get(self, symbol: str):
        """Livro L2: lista de (tipo, preco, volume). tipo 1=ASK, 2=BID.

        BUG QUE ISSO CORRIGE (01/12/2026)
            O código fazia `x["type"]`, `x["price"]`, `x["volume"]` — sintaxe
            de dict. Mas `market_book_get` devolve uma TUPLA de objetos
            `BookInfo` (namedtuple), não de dicts. O `TypeError` caía no
            `except (ValueError, KeyError, TypeError)` e devolvia `[]`:
            o book ficava vazio para sempre, SEM erro no log e com
            `market_book_add` respondendo True.

            Foi o que fez o core relatar "ponta sem dado: book e tick parados"
            com o MT5 servindo 10 níveis normalmente. O `except` largo
            transformou um bug de tipo em "não há dado", que é a pior forma
            de falhar: silenciosa e plausível.

            Agora aceita `BookInfo` (atributo) e dict (compatibilidade com
            ponte de teste), e NÃO engole erro de forma que vire vazio.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        livro = mt5.market_book_get(symbol)
        if livro is None:
            return _plano([])
        saida = []
        for x in livro:
            if isinstance(x, dict):
                tipo, preco, vol = x["type"], x["price"], x["volume"]
            else:
                # BookInfo (namedtuple) do MT5.
                tipo, preco, vol = x.type, x.price, x.volume
            saida.append((int(tipo), float(preco), float(vol)))
        return _plano(saida)

    def exposed_symbol_info_tick(self, symbol: str) -> dict | None:
        """Último tick conhecido, como dict simples (ou None)."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        t = mt5.symbol_info_tick(symbol)
        if t is None:
            return None
        return _plano({
            "time": int(t.time), "bid": float(t.bid), "ask": float(t.ask),
            "last": float(t.last), "volume": float(t.volume),
            "time_msc": int(t.time_msc), "flags": int(t.flags),
            "volume_real": float(getattr(t, "volume_real", 0.0) or 0.0)})

    def exposed_terminal_info(self) -> dict | None:
        """Estado do terminal (None = MT5 fechado/não logado)."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        info = mt5.terminal_info()
        if info is None:
            return None
        return _plano({"connected": bool(info.connected), "path": info.path,
                       "company": info.company, "build": int(info.build or 0)})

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
    # UM `initialize()` NO PROCESSO PRINCIPAL, antes de qualquer thread.
    #
    #   O `MetaTrader5` do Windows mantém a sessão em estado de MÓDULO. Quando
    #   cada `exposed_*` faz `import MetaTrader5` dentro de uma thread do
    #   ThreadedServer, a primeira importação pode acontecer já numa thread
    #   e a sessão que ela abre não é a mesma que atende `market_book_get`:
    #   MEDIDO 01/12/2026 — `market_book_add` retornava True, `book_get`
    #   devolvia [] para sempre, enquanto o MESMO python.exe rodando o mesmo
    #   código fora do RPyC devolvia 10 níveis no primeiro poll.
    #
    #   Inicializar aqui garante que a sessão nasce no thread principal e os
    #   handlers só a REUSAM. `exposed_initialize` continua existindo (o
    #   cliente chama no `conectar()`), mas agora é idempotente barato.
    try:
        import MetaTrader5 as _mt5_boot  # noqa: PLC0415

        ok_boot = bool(_mt5_boot.initialize())
        print(f">>> MetaTrader5.initialize() no boot: {ok_boot} "
              f"{_mt5_boot.last_error()}", flush=True)
    except Exception as _e:  # noqa: BLE001 — sem MT5 o servidor ainda sobe
        print(f">>> MetaTrader5 indisponivel no boot: {_e}", flush=True)

    server = ThreadedServer(
        MT5Service,
        hostname=args.host,
        port=args.port,
        # `allow_exposed_attrs`: o cliente pode tocar APENAS nomes `exposed_*`.
        #   Sem isto, devolver um DICT já quebra: o RPyC tenta `d.get(...)` no
        #   cliente e `_check_attr` recusa (`cannot access 'get'`), porque a
        #   config padrão só libera `exposed_*` se `allow_exposed_attrs` está
        #   ligado. O comentário anterior ("devolvem só tipos primitivos, então
        #   não precisa") estava errado — exposed_initialize devolve dict.
        #
        # O QUE CONTINUA FECHADO (era o ponto de `allow_public_attrs False`):
        #   atributo PÚBLICO não-exposto continua negado, então `__class__`,
        #   `__reduce__` e `_simbolo` seguem inalcançáveis — que é o vetor de
        #   escape que importa. `allow_pickle` fica False: pickle arbitrário do
        #   cliente é execução no `__reduce__`.
        protocol_config={
            "allow_exposed_attrs": True,
            "allow_public_attrs": False,
            "allow_pickle": False,
        },
    )
    try:
        server.start()
    except KeyboardInterrupt:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
