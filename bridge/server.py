#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
import threading

try:
    import patch_wine_mt5  # noqa: F401  — side effect: hook de IAT da IPC
    _PATCH_IPC = True
except ImportError:  # pragma: no cover — só em Linux/teste
    _PATCH_IPC = False

_OFFSET_MT5: list = [None, 0, 0]

_CONTADOR_CONEX = [0, 0]
_CONEXOES_ABERTAS: dict = {}
_INICIO_CONEX: dict = {}

def _AGORA() -> float:
    import time  # noqa: PLC0415
    return time.time()

def _socket_de(conn):
    for caminho in (("_channel", "stream", "sock"),
                    ("_channel", "stream", "socket"),
                    ("_channel", "sock")):
        obj = conn
        try:
            for attr in caminho:
                obj = getattr(obj, attr)
        except AttributeError:
            continue
        if obj is not None:
            return obj
    return None

def _fd_de(sock) -> int | None:
    if sock is None or not hasattr(sock, "fileno"):
        return None
    try:
        fd = int(sock.fileno())
    except (OSError, ValueError):
        return None
    return fd if fd >= 0 else None

def _recv_q_de(sock) -> int:
    import array  # noqa: PLC0415
    import socket as _socket  # noqa: PLC0415
    import struct  # noqa: PLC0415

    if sock is None or not hasattr(sock, "fileno"):
        return 0
    try:
        fd = sock.fileno()
        if fd < 0:
            return 0
        buf = array.array("i", [0])
        _socket.ioctl(sock, 0x541B, buf)
        return int(buf[0])
    except (OSError, ValueError, AttributeError):
        return 0

try:
    import rpyc
    from rpyc.utils.server import ThreadedServer
except ImportError:  # pragma: no cover
    sys.exit("ERRO: rpyc nao instalado. Rode dentro de um venv com rpyc>=6.")

def _plano(obj):
    import json  # noqa: PLC0415

    return json.dumps(obj, default=str)

TETO_ESPERA_S = 5.0

TETO_TRABALHO_S = 40.0

PRECLUSAO_S = 1.0

_GATE_MUTEX = threading.Lock()
_GATE_COND = threading.Condition(_GATE_MUTEX)
_GATE_EM_USO = False
_GATE_TRABALHOS: collections.deque = __import__("collections").deque()
_GATE_CURTAS_EM_ESPERA = 0
_GATE_DONO: dict = {}
_GATE_ATIVO: list = [False]
_GATE_ESPERAS = [0, 0]
_GATE_POSSE_INI: dict = {}
_GATE_PRECLUSO: dict = {}

def _obter_gate(teto: float, nome: str, trabalho: bool = False) -> bool:
    import time as _t  # noqa: PLC0415

    global _GATE_CURTAS_EM_ESPERA

    eu = threading.get_ident()
    if eu in _GATE_DONO:
        _GATE_DONO[eu] += 1
        return True

    limite = max(0.0, float(teto))
    with _GATE_MUTEX:
        if not _GATE_EM_USO and not (trabalho and _GATE_CURTAS_EM_ESPERA):
            _concede(eu, _t)
            return True

        if trabalho and _GATE_DONO:
            dono = next(iter(_GATE_DONO))
            posse = _t.perf_counter() - _GATE_POSSE_INI.get(dono, _t.perf_counter())
            if posse > PRECLUSAO_S:
                _GATE_PRECLUSO[dono] = _t.perf_counter()
                _GATE_ESPERAS[1] += 1
                print(f">>> MT5 ocupado: {nome} precluido (dono ha {posse:.1f}s)",
                      flush=True)
                return False

        tag = object()
        if trabalho:
            _GATE_TRABALHOS.append(tag)
        else:
            _GATE_CURTAS_EM_ESPERA += 1
        prazo = _t.perf_counter() + limite
        concedido = False
        try:
            while True:
                restante = prazo - _t.perf_counter()
                if restante <= 0:
                    break
                if not _GATE_EM_USO:
                    if trabalho:
                        if not _GATE_CURTAS_EM_ESPERA and _GATE_TRABALHOS \
                                and _GATE_TRABALHOS[0] is tag:
                            _concede(eu, _t)
                            concedido = True
                            return True
                    else:
                        _concede(eu, _t)
                        concedido = True
                        return True
                _GATE_COND.wait(min(restante, 0.05))
        finally:
            if trabalho:
                try:
                    _GATE_TRABALHOS.remove(tag)
                except ValueError:
                    pass
            else:
                _GATE_CURTAS_EM_ESPERA = max(0, _GATE_CURTAS_EM_ESPERA - 1)
            if not concedido:
                _GATE_ESPERAS[1] += 1
                print(f">>> MT5 ocupado: {nome} desistiu em {limite:.1f}s",
                      flush=True)
            _GATE_COND.notify_all()
    return False

def _concede(eu: int, _t) -> None:
    global _GATE_EM_USO
    _GATE_EM_USO = True
    _GATE_DONO[eu] = 1
    _GATE_POSSE_INI[eu] = _t.perf_counter()
    _GATE_PRECLUSO.pop(eu, None)
    _GATE_ESPERAS[0] += 1

def _soltar_gate() -> None:
    eu = threading.get_ident()
    with _GATE_MUTEX:
        n = _GATE_DONO.get(eu)
        if not n:
            return
        if n > 1:
            _GATE_DONO[eu] = n - 1
            return
        del _GATE_DONO[eu]
        _GATE_POSSE_INI.pop(eu, None)
        _GATE_PRECLUSO.pop(eu, None)
        global _GATE_EM_USO
        _GATE_EM_USO = False
        _GATE_COND.notify_all()

def _ocupado(nome: str, teto: float | None = None) -> str:
    if teto is None:
        teto = TETO_ESPERA_S
    return _plano({"erro": f"MT5 ocupado: {nome} não pegou o lock em "
                           f"{teto:.1f}s",
                   "servidor_ocupado": True})

def _gated(teto_ou_nome):

    def _decora(fn):
        import functools  # noqa: PLC0415

        trabalho = "TRABALHO" in teto_ou_nome

        @functools.wraps(fn)
        def _envolve(self, *args, **kwargs):
            if not _GATE_ATIVO[0]:
                return fn(self, *args, **kwargs)
            teto = float(globals()[teto_ou_nome])
            if not _obter_gate(teto, fn.__name__, trabalho=trabalho):
                return _ocupado(fn.__name__, teto)
            try:
                return fn(self, *args, **kwargs)
            finally:
                _soltar_gate()

        return _envolve

    return _decora

class MT5Service(rpyc.Service):

    def on_connect(self, conn):
        self._registra_conexao(conn)
        print(f">>> cliente conectado: {conn}", flush=True)

    def on_disconnect(self, conn):
        self._esquece_conexao(conn)
        print(f">>> cliente saiu: {conn}", flush=True)

    def exposed_stats_conexoes(self) -> dict:
        abertas = list(_CONEXOES_ABERTAS.values())
        vivas = []
        for fd, sock in list(_CONEXOES_ABERTAS.items()):
            if _fd_de(sock) is None:
                _CONEXOES_ABERTAS.pop(fd, None)
                _INICIO_CONEX.pop(fd, None)
                continue
            vivas.append(sock)
        abertas = vivas
        return _plano({
            "aceitas": _CONTADOR_CONEX[0],
            "encerradas": _CONTADOR_CONEX[1],
            "abertas": len(abertas),
            "recv_q": sum(_recv_q_de(s) for s in abertas),
            "idades_s": sorted(int(_AGORA() - t) for t in _INICIO_CONEX.values()),
        })

    def exposed_ping(self) -> str:
        return "pong"

    def _registra_conexao(self, conn) -> None:
        socket_ = _socket_de(conn)
        _CONTADOR_CONEX[0] += 1
        fd = _fd_de(socket_)
        if fd is None:
            return
        _CONEXOES_ABERTAS[fd] = socket_
        _INICIO_CONEX[fd] = _AGORA()

    def _esquece_conexao(self, conn) -> None:
        socket_ = _socket_de(conn)
        _CONTADOR_CONEX[1] += 1
        fd = _fd_de(socket_)
        if fd is None:
            return
        _CONEXOES_ABERTAS.pop(fd, None)
        _INICIO_CONEX.pop(fd, None)

    @_gated("TETO_ESPERA_S")
    def exposed_initialize(self) -> dict:
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            info = mt5.terminal_info()
        except Exception as e:  # noqa: BLE001 — DLL ausente, Wine sem X, etc.
            return _plano({"ok": False, "erro": f"terminal_info levantou: {e}"})
        if info is None:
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

    @_gated("TETO_ESPERA_S")
    def exposed_last_error(self) -> tuple:
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            codigo, msg = mt5.last_error()
            return _plano([int(codigo or 0), msg or ""])
        except Exception as e:  # noqa: BLE001
            return _plano([-1, f"last_error falhou: {e}"])

    @_gated("TETO_ESPERA_S")
    def exposed_shutdown(self) -> bool:
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            return bool(mt5.shutdown())
        except Exception:  # noqa: BLE001
            return False

    @_gated("TETO_ESPERA_S")
    def exposed_symbol_select(self, symbol: str, ativa: bool = True) -> bool:
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            return bool(mt5.symbol_select(symbol, bool(ativa)))
        except Exception:  # noqa: BLE001
            return False

    @_gated("TETO_ESPERA_S")
    def exposed_market_book_add(self, symbol: str) -> bool:
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            return bool(mt5.market_book_add(symbol))
        except Exception:  # noqa: BLE001
            return False

    @_gated("TETO_TRABALHO_S")
    def exposed_order_send(self, request: dict) -> dict:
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

    @_gated("TETO_ESPERA_S")
    def exposed_positions_get(self, symbol: str | None = None):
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

    @_gated("TETO_TRABALHO_S")
    def exposed_history_deals_get(self, de_epoch_s: int, ate_epoch_s: int,
                                  symbol: str | None = None):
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

    @_gated("TETO_ESPERA_S")
    def exposed_copy_ticks_from(self, symbol: str, from_epoch_s: int,
                                count: int, flags: int):
        import MetaTrader5 as mt5  # noqa: PLC0415 — so existe dentro do Wine

        ticks = mt5.copy_ticks_from(symbol, int(from_epoch_s), int(count),
                                    int(flags))
        return _plano(_converte_ticks(ticks))

    @_gated("TETO_TRABALHO_S")
    def exposed_copy_ticks_range(self, symbol: str, de_epoch_s: int,
                                 ate_epoch_s: int, flags: int,
                                 permitir_ao_vivo: bool = False):
        import socket  # noqa: PLC0415

        if not permitir_ao_vivo:
            import os  # noqa: PLC0415
            porta = int(os.environ.get("WBL_PORTA_CORE", "8765"))
            ativo = False
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.settimeout(0.5)
                ativo = s.connect_ex(("127.0.0.1", porta)) == 0
            except OSError:
                ativo = False
            finally:
                s.close()
            if ativo:
                return _plano({"erro": "captura ao vivo: copy_ticks_range "
                                      "trava a ponte e custa dado. Rode fora "
                                      "do pregao ou passe permitir_ao_vivo=1."})

        import MetaTrader5 as mt5  # noqa: PLC0415 — so existe dentro do Wine

        ticks = mt5.copy_ticks_range(symbol, int(de_epoch_s),
                                     int(ate_epoch_s), int(flags))
        return _plano(_converte_ticks(ticks))

    @_gated("TETO_TRABALHO_S")
    def exposed_copy_rates_range(self, symbol: str, timeframe: int,
                                 de_epoch_s: int, ate_epoch_s: int):
        import MetaTrader5 as mt5  # noqa: PLC0415 — so existe dentro do Wine

        rates = mt5.copy_rates_range(symbol, int(timeframe),
                                     int(de_epoch_s), int(ate_epoch_s))
        if rates is None:
            return _plano([])
        tem_real = False
        dtype = getattr(rates, "dtype", None)
        if dtype is not None and getattr(dtype, "names", None):
            tem_real = "real_volume" in dtype.names
        return _plano([{
            "time": int(r["time"]),
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
            "tick_volume": int(r["tick_volume"]),
            "real_volume": int(r["real_volume"]) if tem_real else 0,
            "spread": int(r["spread"]),
        } for r in rates])

    @_gated("TETO_ESPERA_S")
    def exposed_symbol_info(self, symbol: str) -> str | None:
        import MetaTrader5 as mt5  # noqa: PLC0415

        si = mt5.symbol_info(symbol)
        if si is None:
            return None
        return _plano({
            "name": str(si.name),
            "description": str(getattr(si, "description", "") or ""),
            "path": str(getattr(si, "path", "") or ""),
            "digits": int(si.digits),
            "point": float(si.point),
            "spread": int(si.spread),
            "trade_tick_size": float(getattr(si, "trade_tick_size", 0.0) or 0.0),
            "trade_tick_value": float(getattr(si, "trade_tick_value", 0.0) or 0.0),
            "volume_min": float(getattr(si, "volume_min", 0.0) or 0.0),
            "trade_contract_size": float(getattr(si, "trade_contract_size", 0.0) or 0.0),
            "session_deals": int(getattr(si, "session_deals", 0) or 0),
            "session_buy_orders": int(getattr(si, "session_buy_orders", 0) or 0),
            "session_sell_orders": int(getattr(si, "session_sell_orders", 0) or 0),
            "session_open": float(getattr(si, "session_open", 0.0) or 0.0),
            "session_close": float(getattr(si, "session_close", 0.0) or 0.0),
            "session_price_settlement": float(
                getattr(si, "session_price_settlement", 0.0) or 0.0),
            "session_price_limit_min": float(
                getattr(si, "session_price_limit_min", 0.0) or 0.0),
            "session_price_limit_max": float(
                getattr(si, "session_price_limit_max", 0.0) or 0.0),
            "session_volume": float(getattr(si, "session_volume", 0.0) or 0.0),
            "expiration_time": int(getattr(si, "expiration_time", 0) or 0),
        })

    @_gated("TETO_ESPERA_S")
    def exposed_market_book_get(self, symbol: str):
        import MetaTrader5 as mt5  # noqa: PLC0415

        livro = mt5.market_book_get(symbol)
        if livro is None:
            return _plano([])
        saida = []
        for x in livro:
            if isinstance(x, dict):
                tipo, preco, vol = x["type"], x["price"], x["volume"]
            else:
                tipo, preco, vol = x.type, x.price, x.volume
            saida.append((int(tipo), float(preco), float(vol)))
        return _plano(saida)

    @_gated("TETO_ESPERA_S")
    def exposed_symbol_info_tick(self, symbol: str) -> dict | None:
        import MetaTrader5 as mt5  # noqa: PLC0415

        t = mt5.symbol_info_tick(symbol)
        if t is None:
            return None
        return _plano({
            "time": int(t.time), "bid": float(t.bid), "ask": float(t.ask),
            "last": float(t.last), "volume": float(t.volume),
            "time_msc": int(t.time_msc), "flags": int(t.flags),
            "volume_real": float(getattr(t, "volume_real", 0.0) or 0.0)})

    @_gated("TETO_ESPERA_S")
    def exposed_terminal_info(self) -> dict | None:
        import MetaTrader5 as mt5  # noqa: PLC0415

        info = mt5.terminal_info()
        if info is None:
            return None
        return _plano({"connected": bool(info.connected), "path": info.path,
                       "company": info.company, "build": int(info.build or 0)})

    @_gated("TETO_ESPERA_S")
    def exposed_agora_servidor(self, symbol: str | None = None) -> int:
        import time  # noqa: PLC0415

        agora = int(time.time())

        if not symbol:
            return agora

        import MetaTrader5 as mt5  # noqa: PLC0415

        t = mt5.symbol_info_tick(symbol)
        tick_ts = int(getattr(t, "time", 0) or 0) if t is not None else 0

        cache = _OFFSET_MT5[0]
        ultimo_tick = _OFFSET_MT5[1]

        if tick_ts and tick_ts != ultimo_tick:
            cache = tick_ts - agora
            _OFFSET_MT5[0] = cache
            _OFFSET_MT5[1] = tick_ts
            _OFFSET_MT5[2] = agora

        if cache is None:
            return agora
        return agora + cache

    def exposed_offset_mt5(self) -> int | None:
        return _OFFSET_MT5[0]

COPY_TICKS_ALL = -1
COPY_TICKS_INFO = 1
COPY_TICKS_TRADE = 2

_CAMPOS_TICK = ("time", "bid", "ask", "last", "volume", "time_msc",
                "flags", "volume_real")

def _converte_ticks(ticks) -> list:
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
            continue
    return saida

try:
    from rpyc.core.protocol import Connection as _Conn, Connection
    from rpyc.lib import Timeout as _Timeout
except ImportError:  # pragma: no cover
    Connection = None
else:
    class _ConnectionComDreno(Connection):

        def serve(self, timeout=1, wait_for_lock=True, waiting=lambda: True):
            timeout = _Timeout(timeout)
            if self._bind_threads:
                return self._serve_bound(timeout, wait_for_lock)
            with self._recv_event:
                if not self._recvlock.acquire(False):
                    if wait_for_lock:
                        if not waiting():
                            return False
                        return self._recv_event.wait(timeout.timeleft())
                    return False
            if not waiting():
                self._recvlock.release()
                with self._recv_event:
                    self._recv_event.notify_all()
                return False
            try:
                data = None
                data = self._channel.poll(timeout) and self._channel.recv()
            except Exception as exc:
                self._recvlock.release()
                if isinstance(exc, EOFError):
                    self.close()
                raise
            else:
                if data:
                    self._dispatch(data)
                    if getattr(self, "_servidor_ocupado", False):
                        self._servidor_ocupado = False
                        raise EOFError()
                    return True
            return False

def main() -> int:
    ap = argparse.ArgumentParser(description="Ponte RPyC MT5 (roda no Wine).")
    ap.add_argument("-p", "--port", type=int, default=18812, help="porta TCP (default 18812)")
    ap.add_argument("--host", default="localhost", help="interface de bind (default localhost)")
    args = ap.parse_args()

    print(f">>> mt5server escutando em {args.host}:{args.port}", flush=True)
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
        protocol_config={
            "allow_exposed_attrs": True,
            "allow_public_attrs": False,
            "allow_pickle": False,
        },
    )
    global _Conn
    _Conn = _ConnectionComDreno
    _GATE_ATIVO[0] = True
    print(f">>> serializacao explicita do MT5: ON "
          f"(espera={TETO_ESPERA_S:.0f}s, trabalho={TETO_TRABALHO_S:.0f}s)",
          flush=True)
    try:
        server.start()
    except KeyboardInterrupt:
        server.close()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
