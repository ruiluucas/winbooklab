from __future__ import annotations

import logging
import os

TIMEOUT_HANDSHAKE_S = 5

_BOOT_RAPIDO = frozenset({"initialize", "symbol_select", "market_book_add"})
import threading
import time

import rpyc
from typing import Any

log = logging.getLogger("core.mt5")

LADO_BID = 2
LADO_ASK = 1

COPY_TICKS_ALL = -1
COPY_TICKS_INFO = 1
COPY_TICKS_TRADE = 2

DEFAULT_HOST = "mt5"
DEFAULT_PORT = 8001

def _cfg() -> tuple[str, int]:
    return (os.getenv("MT5_HOST", DEFAULT_HOST),
            int(os.getenv("MT5_PORT", DEFAULT_PORT)))

class ErroPonte(RuntimeError):
    pass

class _TickDict(dict):

    def __getattr__(self, nome):
        try:
            return self[nome]
        except KeyError as e:
            raise AttributeError(nome) from e

class ClienteMT5:

    def __init__(self, host=None, port=None, simbolo=None,
                 com_book=False, timeout=20, tentativas_conexao=0):
        h, p = _cfg()
        self.host = host or h
        self.port = port or p
        self.simbolo = simbolo
        self.com_book = com_book
        self.timeout = timeout
        self.tentativas_conexao = tentativas_conexao
        self._conn = None
        self._mt5 = None
        self._conv_fn = None
        self._sock = None
        self._stream = None
        self._lock = threading.Lock()
        self.ultimo_erro = None
        self.ultimo_rtt_ns = 0

    @property
    def conectado(self) -> bool:
        return self._conn is not None and self._mt5 is not None

    def conectar(self):
        self._fecha_quieto()
        modo = os.getenv("MT5_CLIENT", "rpyc").strip().lower()
        if modo == "mt5linux":
            return self._conectar_mt5linux()
        return self._conectar_rpyc()

    def _conectar_rpyc(self):
        import socket

        import rpyc
        from rpyc.core.stream import SocketStream
        from rpyc.utils.factory import connect_stream

        stream = None
        try:
            sock = socket.create_connection(
                (self.host, self.port), timeout=5)
            stream = SocketStream(sock)
            self._sock = sock
            self._stream = stream
            conn = connect_stream(
                stream,
                config={
                    "sync_request_timeout": TIMEOUT_HANDSHAKE_S,
                    "allow_exposed_attrs": True,
                    "allow_public_attrs": True,
                    "allow_safe_attrs": True,
                })
            self._restrita = getattr(conn.root, "exposed_ping", None) is not None
            if self._restrita:
                mt5 = conn.root
                self._conn, self._mt5 = conn, mt5
                r = self._chama("initialize")
                if not r.get("ok"):
                    raise ErroPonte(
                        f"initialize() falhou: {r.get('erro_codigo')} "
                        f"{r.get('erro_msg')} (host={self.host} port={self.port})")
                if self.simbolo:
                    self._chama("symbol_select", self.simbolo, True)
                    if self.com_book:
                        self._chama("market_book_add", self.simbolo)
            else:
                conn.close()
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
            self._fecha_quieto()
            raise
        except Exception as e:  # noqa: BLE001
            self._fecha_quieto()
            raise ErroPonte(f"conexao {self.host}:{self.port}: {e}") from e

        try:
            sock.settimeout(self.timeout)
            conn._config["sync_request_timeout"] = self.timeout
        except Exception:  # noqa: BLE001 — socket já pode estar fechado
            pass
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
        mt5 = getattr(self, "_mt5", None)
        if mt5 is not None:
            try:
                mt5.shutdown()
            except Exception:  # noqa: BLE001 — ponte morta: nada a encerrar
                pass

        conn = getattr(self, "_conn", None)
        if conn is not None:
            try:
                fn = getattr(conn, "close", None)
                if callable(fn):
                    fn()
            except Exception:  # noqa: BLE001
                pass

        # O socket CRU é a garantia: se conn.close() falhar (ou se a conexão
        # nunca chegou a ser atribuída a self._conn), o fd vaza e a ponte
        # acumula conexões zumbis que seguram o market_book_add. Medido:
        # 16 abertas, 0 encerradas, e o book cai depois do 2º cliente.
        sock = getattr(self, "_sock", None)
        if sock is not None:
            try:
                sock.close()
            except Exception:  # noqa: BLE001
                pass

        # O rpyc guarda o stream separado do socket. Se connect_stream
        # estourou antes de devolver `conn`, o stream segue dono do fd.
        stream = getattr(self, "_stream", None)
        if stream is not None:
            try:
                stream.close()
            except Exception:  # noqa: BLE001
                pass

        self._conn = None
        self._mt5 = None
        self._conv_fn = None
        self._sock = None
        self._stream = None

    def fechar(self):
        with self._lock:
            self._fecha_quieto()

    def reconectar(self, parar: threading.Event | None = None,
                   base=0.5, teto=15.0, tentativas=None):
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

    def _chama(self, nome, *args):
        if self._mt5 is None:
            raise ErroPonte("sem conexao")
        alvo = self._exposto(nome) or getattr(self._mt5, nome, None)
        if alvo is None:
            raise ErroPonte(f"{nome}: nem exposto nem no modulo remoto")
        try:
            if nome in _BOOT_RAPIDO and self.timeout > TIMEOUT_HANDSHAKE_S:
                try:
                    self._conn._config["sync_request_timeout"] = (
                        TIMEOUT_HANDSHAKE_S)
                except (AttributeError, TypeError, KeyError):
                    pass
            r = alvo(*args)
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"{nome}: {e}") from e
        return self._desembrulha(r)

    @staticmethod
    def _desembrulha(r):
        if isinstance(r, str):
            import json

            try:
                return json.loads(r)
            except (ValueError, TypeError):
                return r
        return r

    def _exposto(self, nome):
        if self._conn is None:
            return None
        alvo = getattr(self._conn.root, f"exposed_{nome}", None)
        if alvo is None:
            alvo = getattr(self._conn.root, nome, None)
        return alvo

    def vivo(self) -> bool:
        try:
            if self.com_book and self.simbolo:
                r = self._chama("market_book_get", self.simbolo)
            else:
                r = self._chama("symbol_info_tick", self.simbolo)
            return r is not None
        except ErroPonte:
            return False

    def agora_servidor(self) -> int:
        return self._chama("agora_servidor", self.simbolo)

    def posicoes(self, symbol: str | None = None):
        return self._chama("positions_get", symbol or self.simbolo)

    def negocios(self, de_epoch_s: int, ate_epoch_s: int,
                 symbol: str | None = None):
        return self._chama("history_deals_get", int(de_epoch_s),
                           int(ate_epoch_s), symbol or self.simbolo)

    def tick(self):
        r = self._chama("symbol_info_tick", self.simbolo)
        if r is None:
            try:
                self._chama("symbol_select", self.simbolo, True)
                r = self._chama("symbol_info_tick", self.simbolo)
            except ErroPonte:
                raise
        return _TickDict(r) if isinstance(r, dict) else r

    def copy_ticks_from(self, from_epoch_s: int, count: int = 2000,
                        flags: int = COPY_TICKS_TRADE,
                        timeout: float | None = None) -> list:
        t0 = time.perf_counter_ns()
        try:
            return self._copy_ticks_duas_pontes(from_epoch_s, count, flags,
                                                timeout=timeout)
        finally:
            self.ultimo_rtt_ns = time.perf_counter_ns() - t0

    JANELA_RANGE_S = 15

    PEDACOS_RANGE_MAX = 30

    TICKS_RANGE_MAX = 10_000

    def copy_ticks_range(self, de_epoch_s: int, ate_epoch_s: int,
                         flags: int = COPY_TICKS_TRADE,
                         timeout: float | None = None) -> list:
        if self._conn is None:
            return []
        exposto = getattr(self._conn.root, "exposed_copy_ticks_range", None)
        if exposto is None:
            return []
        de = int(de_epoch_s)
        ate = int(ate_epoch_s)
        t0 = time.perf_counter_ns()
        saida: list = []
        try:
            for _ in range(self.PEDACOS_RANGE_MAX):
                if de >= ate:
                    break
                fim = min(de + self.JANELA_RANGE_S, ate)
                bruto = exposto(self.simbolo, de, fim, int(flags), True)
                linhas = self._desembrulha(bruto) or []
                if isinstance(linhas, dict):
                    motivo = str(linhas.get("erro") or linhas)[:160]
                    raise ErroPonte(f"MT5 ocupado: {motivo}")
                if not linhas:
                    de = fim
                    continue
                linhas = sorted(linhas, key=lambda x: int(x[5]))
                saida.extend(linhas)
                de = max(de + 1, int(linhas[-1][5]) // 1000 + 1)
        finally:
            self.ultimo_rtt_ns = time.perf_counter_ns() - t0
        return saida

    def _copy_ticks_duas_pontes(self, from_epoch_s: int, count: int,  # noqa: PLR0912
                                flags: int, timeout: float | None = None) -> list:
        if self._mt5 is None:
            raise ErroPonte("sem conexao")
        fn = self._conversor_remoto()
        if fn is not None:
            try:
                if timeout is not None:
                    async_r = rpyc.async_(fn)(
                        self.simbolo, int(from_epoch_s), int(count),
                        int(flags))
                    async_r.set_expiry(timeout)
                    try:
                        async_r.wait()
                    except Exception as exc:
                        raise TimeoutError(
                            f"chamada sem resposta em {timeout:.0f}s") from exc
                    if async_r.expired:
                        raise TimeoutError(
                            f"chamada sem resposta em {timeout:.0f}s")
                    r = async_r.value
                else:
                    r = fn(self.simbolo, int(from_epoch_s), int(count),
                           int(flags))
            except TimeoutError:
                raise
            except Exception as e:  # noqa: BLE001
                raise ErroPonte(f"copy_ticks_from no Wine: {e}") from e
            return self._desembrulha(r) or []
        try:
            arr = self._mt5.copy_ticks_from(self.simbolo, int(from_epoch_s),
                                            int(count), int(flags))
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"copy_ticks_from: {e}") from e
        if arr is None:
            return []
        saida = []
        for t in arr:
            try:
                if isinstance(t, dict):
                    saida.append((int(t["time"]), float(t["bid"]), float(t["ask"]),
                                  float(t["last"]), float(t["volume"]),
                                  int(t["time_msc"]), int(t["flags"]),
                                  float(t["volume_real"])))
                elif isinstance(t, (tuple, list)):
                    saida.append(t)
                else:
                    saida.append((int(t["time"]), float(t["bid"]), float(t["ask"]),
                                  float(t["last"]), float(t["volume"]),
                                  int(t["time_msc"]), int(t["flags"]),
                                  float(t["volume_real"])))
            except (ValueError, KeyError, TypeError, IndexError):
                continue
        return saida

    _CONV_FONTE = (
        "def _wbl_ticks(symbol, desde, count, flags):\n"
        "    import MetaTrader5 as mt5\n"
        "    ticks = mt5.copy_ticks_from(symbol, int(desde), int(count), int(flags))\n"
        "    if ticks is None:\n"
        "        return []\n"
        "    out = []\n"
        "    for t in ticks:\n"
        "        try:\n"
        "            out.append((int(t['time']), float(t['bid']), float(t['ask']),\n"
        "                        float(t['last']), float(t['volume']),\n"
        "                        int(t['time_msc']), int(t['flags']),\n"
        "                        float(t['volume_real'])))\n"
        "        except TypeError:\n"
        "            out.append(t)   # ja veio em tupla (ponte de teste)\n"
        "    return out\n"
    )

    def _conversor_remoto(self):
        if getattr(self, "_conv_fn", None) is not None:
            return self._conv_fn
        if self._conn is None:
            return None
        if getattr(self, "_restrita", False):
            exposto = getattr(self._conn.root, "exposed_copy_ticks_from", None)
            if exposto is not None:
                self._conv_fn = exposto
                return exposto
        if not hasattr(self._conn, "execute") or not hasattr(self._conn, "namespace"):
            return None
        try:
            self._conn.execute(self._CONV_FONTE)
            fn = self._conn.namespace["_wbl_ticks"]
        except Exception:  # noqa: BLE001
            return None
        self._conv_fn = fn
        return fn

    def book_bruto(self):
        if self._mt5 is None:
            raise ErroPonte("sem conexao")
        exposto = getattr(self._mt5, "market_book_get", None)
        try:
            if exposto is not None:
                return self._desembrulha(exposto(self.simbolo))
        except Exception:  # noqa: BLE001 — exposto existe mas falhou: cai no bruto
            pass
        try:
            return self._mt5.market_book_get(self.simbolo)
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"market_book_get: {e}") from e

    def book(self):
        b = self.book_bruto()
        if not b:
            return None
        bids = []
        asks = []
        for x in b:
            if isinstance(x, (tuple, list)) and len(x) >= 3:
                tipo, preco, vol = int(x[0]), int(round(x[1])), int(x[2])
            else:
                tipo = int(x.type)
                preco = int(round(x.price))
                vol = int(x.volume)
            if tipo == LADO_BID:
                bids.append((LADO_BID, preco, vol))
            elif tipo == LADO_ASK:
                asks.append((LADO_ASK, preco, vol))
        if not bids or not asks:
            return None
        bids.sort(key=lambda t: -t[1])
        asks.sort(key=lambda t: t[1])
        melhor_bid = bids[0][1]
        melhor_ask = asks[0][1]
        if melhor_bid >= melhor_ask:
            return None
        return melhor_bid, melhor_ask, bids + asks

    def ordem_habilitada(self) -> bool:
        return os.getenv("MT5_ALLOW_TRADING", "0") == "1"

    def envia_ordem(self, etapa, direcao, volume, preco, simbolo=None,
                    magic=None, ident=None):
        if not self.ordem_habilitada():
            raise ErroPonte("MT5_ALLOW_TRADING != 1: envio de ordem bloqueado")
        sym = simbolo or self.simbolo
        tipo = 0 if direcao > 0 else 1
        req = {
            "action": 1,
            "symbol": sym,
            "volume": float(volume),
            "type": tipo,
            "price": float(preco),
            "deviation": 20,
            "magic": int(magic or 20261118),
            "comment": (str(ident)[:31] if ident else f"a9-{etapa}"),
            "type_time": 0,
            "type_filling": 2,
        }
        r = self._chama("order_send", req)
        if isinstance(r, dict):
            log.info("ordem %s retcode=%s", etapa, r.get("retcode"))
        else:
            log.info("ordem %s retcode=%s", etapa, getattr(r, "retcode", r))
        return r

    def envia_ordem_crua(self, request: dict):
        if not self.ordem_habilitada():
            raise ErroPonte("MT5_ALLOW_TRADING != 1: envio de ordem bloqueado")
        r = self._chama("order_send", request)
        if isinstance(r, dict):
            log.info("ordem crua retcode=%s (position=%s)",
                     r.get("retcode"), request.get("position"))
        else:
            log.info("ordem crua retcode=%s (position=%s)",
                     getattr(r, "retcode", r), request.get("position"))
        return r
