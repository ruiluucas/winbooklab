"""Serviço RPyC: superfície exposta ao `core`.

Regra de ouro: **toda** chamada que toca a API do MetaTrader5 passa por
`@serializado`, porque duas threads na DLL do MT5 travam o terminal. A
exceção é `agora_servidor`, que faz uma chamada curta sob o mesmo gate mas
com tolerância a falha.

Cada método devolve JSON em string. O `core` faz `json.loads` na ponta —
devolver objeto Python faria o pickle transportar tipos do numpy e mudaria
o contrato silenciosamente.
"""
from __future__ import annotations

import datetime as dt

import rpyc

from . import conversao as conv
from .conexoes import RegistroConexoes
from .erros import plano
from .gate import serializado

_CORES = {}


class OffsetTerminal:
    """Deslocamento entre o relógio local e o do servidor MT5.

    Calculado a partir do tick mais recente e memorizado: chamar
    `symbol_info_tick` em todo pedido de hora custaria uma ida ao MT5 por vez.
    """

    def __init__(self) -> None:
        self._cache: int | None = None
        self._ultimo_tick = 0
        self._calculado_em = 0.0

    def atualizar(self, tick_ts: int, agora: int) -> None:
        if tick_ts and tick_ts != self._ultimo_tick:
            self._cache = tick_ts - agora
            self._ultimo_tick = tick_ts
            self._calculado_em = agora

    @property
    def valor(self) -> int | None:
        return self._cache


class MT5Service(rpyc.Service):
    offset = OffsetTerminal()
    conexoes = RegistroConexoes()

    def on_connect(self, conn):
        self.conexoes.registrar(conn)
        print(f">>> cliente conectado: {conn}", flush=True)

    def on_disconnect(self, conn):
        self.conexoes.esquecer(conn)
        print(f">>> cliente saiu: {conn}", flush=True)

    # ---------------------------------------------------------- introspecção

    def exposed_stats_conexoes(self) -> str:
        return plano(self.conexoes.resumo())

    def exposed_ping(self) -> str:
        return "pong"

    def exposed_offset_mt5(self) -> int | None:
        return self.offset.valor

    # ---------------------------------------------------------- ciclo de vida

    @serializado()
    def exposed_initialize(self) -> str:
        try:
            import MetaTrader5 as mt5
        except ImportError as e:
            return plano({"ok": False, "erro": f"MetaTrader5 indisponivel: {e}"})

        try:
            info = mt5.terminal_info()
        except Exception as e:
            return plano({"ok": False, "erro": f"terminal_info levantou: {e}"})

        if info is None:
            try:
                ok = bool(mt5.initialize())
            except Exception as e:
                return plano({"ok": False, "erro": f"initialize levantou: {e}"})
            codigo, msg = self._ultimo_erro(mt5)
            return plano({"ok": ok, "erro_codigo": codigo, "erro_msg": msg})

        codigo, msg = self._ultimo_erro(mt5)
        return plano({"ok": True, "erro_codigo": codigo, "erro_msg": msg,
                      "reusada": True})

    @serializado()
    def exposed_last_error(self) -> str:
        import MetaTrader5 as mt5

        try:
            codigo, msg = mt5.last_error()
        except Exception as e:
            return plano([-1, f"last_error falhou: {e}"])
        return plano([int(codigo or 0), msg or ""])

    @serializado()
    def exposed_shutdown(self) -> bool:
        import MetaTrader5 as mt5

        try:
            return bool(mt5.shutdown())
        except Exception:
            return False

    # ---------------------------------------------------------- símbolo / book

    @serializado()
    def exposed_symbol_select(self, symbol: str, ativa: bool = True) -> bool:
        import MetaTrader5 as mt5

        try:
            return bool(mt5.symbol_select(symbol, bool(ativa)))
        except Exception:
            return False

    @serializado()
    def exposed_market_book_add(self, symbol: str) -> bool:
        import MetaTrader5 as mt5

        try:
            return bool(mt5.market_book_add(symbol))
        except Exception:
            return False

    @serializado()
    def exposed_market_book_get(self, symbol: str) -> str:
        import MetaTrader5 as mt5

        return conv.livro(mt5.market_book_get(symbol))

    @serializado()
    def exposed_symbol_info(self, symbol: str) -> str | None:
        import MetaTrader5 as mt5

        return conv.simbolo(mt5.symbol_info(symbol))

    @serializado()
    def exposed_symbol_info_tick(self, symbol: str) -> str | None:
        import MetaTrader5 as mt5

        return conv.tick(mt5.symbol_info_tick(symbol))

    @serializado()
    def exposed_terminal_info(self) -> str | None:
        import MetaTrader5 as mt5

        info = mt5.terminal_info()
        if info is None:
            return None
        return plano({"connected": bool(info.connected), "path": info.path,
                      "company": info.company, "build": int(info.build or 0)})

    # ---------------------------------------------------------- ordens

    @serializado("teto_trabalho_s")
    def exposed_order_send(self, request: dict) -> str:
        import MetaTrader5 as mt5

        try:
            r = mt5.order_send(request)
        except Exception as e:
            return plano({"retcode": -1, "comment": f"order_send levantou: {e}"})
        return conv.ordem(r, self._ultimo_erro(mt5) if r is None else None)

    @serializado()
    def exposed_positions_get(self, symbol: str | None = None) -> str:
        import MetaTrader5 as mt5

        try:
            pos = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
        except Exception as e:
            return plano({"erro": f"positions_get levantou: {e}"})
        return conv.posicoes(pos, self._ultimo_erro(mt5) if pos is None else None)

    @serializado("teto_trabalho_s")
    def exposed_history_deals_get(self, de_epoch_s: int, ate_epoch_s: int,
                                  symbol: str | None = None) -> str:
        import MetaTrader5 as mt5

        depois = dt.datetime.fromtimestamp(int(de_epoch_s))
        antes = dt.datetime.fromtimestamp(int(ate_epoch_s))
        try:
            if symbol:
                ds = mt5.history_deals_get(depois, antes, group=f"*{symbol}*")
            else:
                ds = mt5.history_deals_get(depois, antes)
        except Exception as e:
            return plano({"erro": f"history_deals_get levantou: {e}"})
        return conv.deals(ds, self._ultimo_erro(mt5) if ds is None else None)

    # ---------------------------------------------------------- histórico

    @serializado()
    def exposed_copy_ticks_from(self, symbol: str, from_epoch_s: int,
                                count: int, flags: int) -> str:
        import MetaTrader5 as mt5

        return conv.ticks(mt5.copy_ticks_from(symbol, int(from_epoch_s),
                                              int(count), int(flags)))

    @serializado("teto_trabalho_s")
    def exposed_copy_ticks_range(self, symbol: str, de_epoch_s: int,
                                 ate_epoch_s: int, flags: int,
                                 permitir_ao_vivo: bool = False) -> str:
        if not permitir_ao_vivo and self._core_ao_vivo():
            return plano({
                "erro": "captura ao vivo: copy_ticks_range trava a ponte e "
                        "custa dado. Rode fora do pregao ou passe "
                        "permitir_ao_vivo=1.",
            })

        import MetaTrader5 as mt5

        return conv.ticks(mt5.copy_ticks_range(symbol, int(de_epoch_s),
                                               int(ate_epoch_s), int(flags)))

    @serializado("teto_trabalho_s")
    def exposed_copy_rates_range(self, symbol: str, timeframe: int,
                                 de_epoch_s: int, ate_epoch_s: int) -> str:
        import MetaTrader5 as mt5

        return conv.rates(mt5.copy_rates_range(symbol, int(timeframe),
                                               int(de_epoch_s), int(ate_epoch_s)))

    # ---------------------------------------------------------- relógio

    @serializado()
    def exposed_agora_servidor(self, symbol: str | None = None) -> int:
        """Hora do servidor MT5 (epoch s), corrigida pelo offset observado."""
        import time

        agora = int(time.time())
        if not symbol:
            return agora

        import MetaTrader5 as mt5

        t = mt5.symbol_info_tick(symbol)
        tick_ts = int(getattr(t, "time", 0) or 0) if t is not None else 0
        self.offset.atualizar(tick_ts, agora)

        if self.offset.valor is None:
            return agora
        return agora + self.offset.valor

    # ---------------------------------------------------------- internos

    @staticmethod
    def _ultimo_erro(mt5) -> tuple[int, str]:
        try:
            codigo, msg = mt5.last_error()
        except Exception:
            return 0, ""
        return int(codigo or 0), msg or ""

    @staticmethod
    def _core_ao_vivo() -> bool:
        """O core está servindo agora? Se sim, não puxar histórico ao vivo."""
        import os
        import socket

        porta = int(os.environ.get("WBL_PORTA_CORE", "8765"))
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.settimeout(0.5)
            return s.connect_ex(("127.0.0.1", porta)) == 0
        except OSError:
            return False
        finally:
            s.close()
