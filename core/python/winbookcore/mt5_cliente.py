"""Cliente da ponte MT5 — uma fonte so, dois transportes.

POR QUE NAO `mt5linux.MetaTrader5` NO CAMINHO PADRAO
    A classe `mt5linux.MetaTrader5(host=, port=)` NAO e um cliente RPyC: o
    `__init__` instancia um `ContainerManager`, que procura um container
    publicando aquela porta e, se nao achar, **baixa a imagem lprett/mt5linux e
    cria um container novo** (medido em 18/11/2026: 66 s e um `docker pull` de
    ~4 GB, criando `mt5linux-18813` e tomando a 8080 do firecrawl). Num compose
    onde o MT5 ja e servico (`mt5:8001`), isso e pior que inutil: inventa um
    segundo terminal com `initialize() -> False` e sem conta logada.
    A API do modulo remoto e a MESMA do MetaTrader5 original, entao o transporte
    correto aqui e `rpyc.classic` direto — que e exatamente o que o coletor v5
    usava em producao contra a ponte.

    `MT5_CLIENT=mt5linux` fica disponivel para quem quiser o wrapper, mas nao e
    o padrao e nao e o que o container usa.

O que este modulo garante:
  - leitura de book com a semantica do v5: lado 2 = bid, lado 1 = ask, e o
    PIOR preco vem primeiro (bid = max do lado 2, ask = min do lado 1);
  - reconexao com backoff exponencial e `vivo()` por chamada real;
  - `order_send` so existe se MT5_ALLOW_TRADING=1, e mesmo assim o chamador
    precisa estar em modo real confirmado. Ordem nao e efeito colateral de
    configuracao.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

log = logging.getLogger("core.mt5")

LADO_BID = 2
LADO_ASK = 1

# Flags do MT5 para `copy_ticks_from` (mesmos valores de `bridge/server.py`).
COPY_TICKS_ALL = -1
COPY_TICKS_INFO = 1
COPY_TICKS_TRADE = 2

DEFAULT_HOST = "mt5"
DEFAULT_PORT = 8001


def _cfg() -> tuple[str, int]:
    return (os.getenv("MT5_HOST", DEFAULT_HOST),
            int(os.getenv("MT5_PORT", DEFAULT_PORT)))


class ErroPonte(RuntimeError):
    """Falha de transporte ou de IPC. Quem chama deve reconectar."""


class ClienteMT5:
    """Conexao RPyC com a ponte, com reconexao.

    NAO e thread-safe de proposito: o coletor usa uma instancia por thread
    (book e tick), como o v5 fazia. RPyC classico serializa request/response
    por conexao; compartilhar entre threads transforma o polling de 100 ms em
    fila.
    """

    def __init__(self, host=None, port=None, simbolo=None,
                 com_book=False, timeout=60, tentativas_conexao=0):
        h, p = _cfg()
        self.host = host or h
        self.port = port or p
        self.simbolo = simbolo
        self.com_book = com_book
        self.timeout = timeout
        self.tentativas_conexao = tentativas_conexao
        self._conn = None
        self._mt5 = None
        self._lock = threading.Lock()
        self.ultimo_erro = None
        # RTT da última chamada a `copy_ticks_from` — mede a PONTE sozinha,
        # sem o custo de desempacotar a lista no cliente.
        self.ultimo_rtt_ns = 0

    # ------------------------------------------------------------- conexao
    @property
    def conectado(self) -> bool:
        return self._conn is not None and self._mt5 is not None

    def conectar(self):
        """Abre a conexao, inicializa o MT5 e seleciona o simbolo.

        `initialize()` e obrigatorio: contra um servidor RPyC generico ele pode
        devolver False mesmo com o terminal vivo (foi o caso do mt5linux
        recem-criado). Aqui o False e erro — dado sem terminal e dado falso.
        """
        self._fecha_quieto()
        modo = os.getenv("MT5_CLIENT", "rpyc").strip().lower()
        if modo == "mt5linux":
            return self._conectar_mt5linux()
        return self._conectar_rpyc()

    def _conectar_rpyc(self):
        import rpyc

        try:
            conn = rpyc.classic.connect(self.host, self.port)
            conn._config["sync_request_timeout"] = self.timeout
            mt5 = conn.modules["MetaTrader5"]
            if not mt5.initialize():
                raise ErroPonte(
                    f"initialize() falhou: {mt5.last_error()} "
                    f"(host={self.host} port={self.port})")
            if self.simbolo:
                mt5.symbol_select(self.simbolo, True)
                if self.com_book:
                    mt5.market_book_add(self.simbolo)
        except ErroPonte:
            raise
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"conexao {self.host}:{self.port}: {e}") from e

        self._conn, self._mt5 = conn, mt5
        self.ultimo_erro = None
        log.info("ponte ok %s:%s simbolo=%s book=%s",
                 self.host, self.port, self.simbolo, self.com_book)
        return self

    def _conectar_mt5linux(self):
        from mt5linux import MetaTrader5

        try:
            mt5 = MetaTrader5(host=self.host, port=self.port, timeout=self.timeout)
            if not mt5.initialize():
                raise ErroPonte("initialize() falhou via mt5linux")
            if self.simbolo:
                mt5.symbol_select(self.simbolo, True)
                if self.com_book:
                    mt5.market_book_add(self.simbolo)
        except ErroPonte:
            raise
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"mt5linux {self.host}:{self.port}: {e}") from e
        self._mt5 = mt5
        self._conn = getattr(mt5, "container", None)
        log.warning("usando mt5linux (gerencia container); padrao e rpyc")
        return self

    def _fecha_quieto(self):
        for attr in ("_conn", "_mt5"):
            obj = getattr(self, attr, None)
            if obj is None:
                continue
            try:
                close = getattr(obj, "close", None)
                if callable(close):
                    close()
            except Exception:  # noqa: BLE001
                pass
        self._conn = self._mt5 = None

    def fechar(self):
        with self._lock:
            self._fecha_quieto()

    # ------------------------------------------------------ reconexao/backoff
    def reconectar(self, parar: threading.Event | None = None,
                   base=0.5, teto=15.0, tentativas=None):
        """Backoff exponencial. Devolve True quando reconectou.

        O v5 morria mudo quando a ponte caia: o `except` dormia 0.5 s e nada
        reconectava. Aqui a falha e explicita e o backoff e limitado, entao o
        processo continua tentando sem inundar o log.
        """
        limite = tentativas if tentativas is not None else self.tentativas_conexao
        espera = base
        i = 0
        while True:
            if parar is not None and parar.is_set():
                return False
            i += 1
            try:
                self.conectar()
                if i > 1:
                    log.info("reconectado na tentativa %d", i)
                return True
            except ErroPonte as e:
                self.ultimo_erro = str(e)
                log.warning("reconexao %d falhou: %s", i, str(e)[:120])
                if limite and i >= limite:
                    return False
            if parar is not None:
                if parar.wait(espera):
                    return False
            else:
                time.sleep(espera)
            espera = min(espera * 2, teto)

    # -------------------------------------------------------------- leituras
    def _chama(self, nome, *args):
        if self._mt5 is None:
            raise ErroPonte("sem conexao")
        try:
            return getattr(self._mt5, nome)(*args)
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"{nome}: {e}") from e

    def vivo(self) -> bool:
        """Chamada REAL — `isAlive` de socket mente quando o IPC morreu."""
        try:
            if self.com_book and self.simbolo:
                r = self._chama("market_book_get", self.simbolo)
            else:
                r = self._chama("symbol_info_tick", self.simbolo)
            return r is not None
        except ErroPonte:
            return False

    def tick(self):
        return self._chama("symbol_info_tick", self.simbolo)

    def copy_ticks_from(self, from_epoch_s: int, count: int = 2000,
                        flags: int = COPY_TICKS_TRADE) -> list:
        """Negócios a partir de `from_epoch_s`, medindo o RTT da chamada.

        Devolve lista de tuplas `(time, bid, ask, last, volume, time_msc,
        flags, volume_real)`.

        DUAS PONTES, UM CONTRATO (23/11/2026)
            Ponte NOVA: expõe `exposed_copy_ticks_from`, que já converte o
            ndarray dentro do Wine (evita milhares de round-trips).

            Ponte ANTIGA (binário `mt5server.exe` desatualizado): só tem o
            módulo `MetaTrader5` remoto. Aí o ndarray vem cru e é convertido
            AQUI. Custa N round-trips, mas funciona — e sem isso o coletor
            levantava `ValueError: truth value of an array is ambiguous` e a
            thread do tick morria em loop.

        `list(r or ())` estava errado para ndarray: o `or` testa o valor
        booleano da array, que é ambíguo com mais de um elemento.
        """
        t0 = time.perf_counter_ns()
        try:
            try:
                r = self._chama("copy_ticks_from", self.simbolo,
                                int(from_epoch_s), int(count), int(flags))
                return list(r or ())
            except Exception:  # noqa: BLE001 — ponte antiga não tem o método
                self._ultimo_rtt_ns = time.perf_counter_ns() - t0
                return self._copy_ticks_legado(from_epoch_s, count, flags)
        finally:
            self.ultimo_rtt_ns = time.perf_counter_ns() - t0

    def _copy_ticks_legado(self, from_epoch_s: int, count: int,
                           flags: int) -> list:
        """Converte o ndarray do MT5 remoto campo a campo.

        Ordem canônica (a mesma de `bridge/_converte_ticks`):
            (time, bid, ask, last, volume, time_msc, flags, volume_real)

        Uma chamada por campo e por tick. É o preço de rodar com a ponte
        antiga; a nova faz isso dentro do Wine em uma serialização só.
        """
        if self._mt5 is None:
            raise ErroPonte("sem conexao")
        try:
            arr = self._mt5.copy_ticks_from(self.simbolo, int(from_epoch_s),
                                            int(count), int(flags))
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"copy_ticks_from: {e}") from e
        # ndarray: testar `is None` e `len`, NUNCA `if arr`.
        if arr is None:
            return []
        try:
            n = len(arr)
        except TypeError:
            return []
        if n == 0:
            return []
        saida = []
        for t in arr:
            try:
                saida.append((
                    int(t["time"]), float(t["bid"]), float(t["ask"]),
                    float(t["last"]), float(t["volume"]), int(t["time_msc"]),
                    int(t["flags"]), float(t["volume_real"]),
                ))
            except (ValueError, KeyError, TypeError):
                continue
        return saida

    def book_bruto(self):
        return self._chama("market_book_get", self.simbolo)

    def book(self):
        """Book normalizado: (bid, ask, ladder).

        Devolve os 10 niveis como [(lado, preco_int, volume_int)] com bid
        primeiro (melhor para o pior) e depois ask (melhor para o pior). Um
        book sem os dois lados e None: mid sem bid E ask nao existe — e o
        estrategia.js exigia os dois antes de aceitar um snapshot.
        """
        b = self.book_bruto()
        if not b:
            return None
        bids = []
        asks = []
        for x in b:
            tipo = int(x.type)
            preco = int(round(x.price))
            vol = int(x.volume)
            if tipo == LADO_BID:
                bids.append((LADO_BID, preco, vol))
            elif tipo == LADO_ASK:
                asks.append((LADO_ASK, preco, vol))
        if not bids or not asks:
            return None
        bids.sort(key=lambda t: -t[1])   # bid: maior primeiro (melhor)
        asks.sort(key=lambda t: t[1])    # ask: menor primeiro (melhor)
        melhor_bid = bids[0][1]
        melhor_ask = asks[0][1]
        # book cruzado e dado invalido; mid negativo nao pode entrar em zona
        if melhor_bid >= melhor_ask:
            return None
        return melhor_bid, melhor_ask, bids + asks

    def ordem_habilitada(self) -> bool:
        return os.getenv("MT5_ALLOW_TRADING", "0") == "1"

    def envia_ordem(self, etapa, direcao, volume, preco, simbolo=None, magic=None):
        """TRADE_ACTION_DEAL. Recusa se MT5_ALLOW_TRADING != 1.

        O modo real confirmado pelo operador liga a INTENCAO; esta variavel
        liga a CAPACIDADE. Duas travas porque uma ordem enviada nao volta.
        """
        if not self.ordem_habilitada():
            raise ErroPonte("MT5_ALLOW_TRADING != 1: envio de ordem bloqueado")
        sym = simbolo or self.simbolo
        tipo = 0 if direcao > 0 else 1  # ORDER_TYPE_BUY / ORDER_TYPE_SELL
        req = {
            "action": 1,               # TRADE_ACTION_DEAL
            "symbol": sym,
            "volume": float(volume),
            "type": tipo,
            "price": float(preco),
            "deviation": 20,
            "magic": int(magic or 20261118),
            "comment": f"a9-{etapa}",
            "type_time": 0,            # ORDER_TIME_GTC
            "type_filling": 2,         # ORDER_FILLING_IOC
        }
        r = self._chama("order_send", req)
        log.info("ordem %s retcode=%s", etapa, getattr(r, "retcode", r))
        return r
