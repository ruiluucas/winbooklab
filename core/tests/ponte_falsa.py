from __future__ import annotations

import math
import os
import threading
import time
from collections import namedtuple

import rpyc
from rpyc.utils.server import ThreadedServer

LADO_ASK = 1
LADO_BID = 2

TICK_FLAG_LAST = 8
TICK_FLAG_BUY = 32
TICK_FLAG_SELL = 64

BookInfo = namedtuple("BookInfo", "type price volume name")
Tick = namedtuple("Tick", "time bid ask last volume time_msc flags volume_real")

class Mt5Falso:

    def __init__(self, simbolo="WINZ26", preco=172_000.0, passo=5.0, seed=1,
                 flag=None):
        self.simbolo = simbolo
        self.preco = preco
        self.passo = passo
        self.recusando = False
        self._rng = _Rng(seed)
        self._book_add = False
        self._t0 = time.time()
        self._tick_ant = 0
        self.initialize_chamadas = 0
        self._flag = flag

    def _flag_ativa(self) -> bool:
        if not self._flag:
            return False
        try:
            with open(self._flag, "rb"):
                return True
        except OSError:
            return False

    def initialize(self, *a, **k):
        self.initialize_chamadas += 1
        if self._flag_ativa():
            return False
        return not self.recusando

    def last_error(self):
        if self.recusando or self._flag_ativa():
            return (-10000, "initialize recusado (ponte de teste)")
        return (0, "ok")

    def symbol_select(self, s, enable=True):
        return s == self.simbolo

    def market_book_add(self, s):
        self._book_add = True
        return True

    def market_book_release(self, s):
        self._book_add = False
        return True

    def _anda(self):
        self.preco += self._rng.escolhe()
        self.preco = max(160_000.0, min(185_000.0, self.preco))
        return self.preco

    def market_book_get(self, s):
        if not self._book_add:
            return None
        m = int(self._anda())
        niveis = []
        for i in range(5, 0, -1):
            niveis.append(BookInfo(LADO_BID, float(m - i * 5), float(50 + i * 7), ""))
        for i in range(5, 0, -1):
            niveis.append(BookInfo(LADO_ASK, float(m + i * 5), float(40 + i * 3), ""))
        return niveis

    def symbol_info_tick(self, s):
        m = self._anda()
        self._tick_ant = int(time.time() * 1000)
        bid = m - 2.5
        ask = m + 2.5
        r = self._rng.inteiro(3)
        last = ask if r == 0 else (bid if r == 1 else m)
        flags = TICK_FLAG_BUY if r == 0 else (TICK_FLAG_SELL if r == 1
                                              else TICK_FLAG_LAST)
        return Tick(0, bid, ask, last, 1.0, self._tick_ant, flags,
                    float(self._rng.inteiro(20) + 1))

    def copy_ticks_from(self, symbol, from_epoch_s, count, flags):
        if str(flags) == "2" and not self._book_add:
            pass
        self._n_chamadas_ticks = getattr(self, "_n_chamadas_ticks", 0) + 1
        m = self._anda()
        bid, ask = m - 2.5, m + 2.5
        base_ms = int(time.time() * 1000)
        self._ms_cursor = max(getattr(self, "_ms_cursor", 0), base_ms)

        linhas = []
        quantos = 32 if self._n_chamadas_ticks % 5 == 0 else 1
        for i in range(quantos):
            self._ms_cursor += (0 if quantos > 1 else 50)
            msc = self._ms_cursor
            r = self._rng.inteiro(3)
            last = ask if r == 0 else (bid if r == 1 else m)
            fl = (TICK_FLAG_BUY if r == 0
                  else TICK_FLAG_SELL if r == 1 else TICK_FLAG_LAST)
            linhas.append((int(msc // 1000), float(bid), float(ask),
                           float(last), 1.0, int(msc), int(fl),
                           float(self._rng.inteiro(20) + 1)))
        return linhas[:int(count)]

    def copy_ticks_range(self, de_epoch_s, ate_epoch_s, flags=2):
        return []

    def order_send(self, req):
        return {"retcode": 10009, "order": 1, "request": req}

    def version(self):
        return (5000, 600000, "falsa")

class _Rng:
    def __init__(self, seed):
        self.s = seed or 1

    def inteiro(self, n):
        self.s = (self.s * 1103515245 + 12345) % (2 ** 31)
        return self.s % max(1, n)

    def escolhe(self):
        return self.inteiro(5) - 2

class _Servico(rpyc.utils.classic.SlaveService):

    def __init__(self, modulo):
        super().__init__()
        self._modulo = modulo

    def on_connect(self, conn):
        import sys
        sys.modules["MetaTrader5"] = self._modulo
        conn._config["sync_request_timeout"] = 60

    def on_disconnect(self, conn):
        pass

    def exposed_agora_servidor(self, simbolo: str = "") -> int:
        import time as _t
        return int(_t.time())

class PonteFalsa:

    def __init__(self, porta=18813, atraso_s=0.0, flag=None, **kw):
        self.porta = porta
        self.flag = flag
        self.atraso_s = atraso_s
        self.mt5 = Mt5Falso(flag=flag, **kw)
        self._servidor = None
        self._thread = None

    def iniciar(self):
        if self.atraso_s:
            time.sleep(self.atraso_s)
        servico = _Servico(self.mt5)
        self._servidor = ThreadedServer(servico, port=self.porta,
                                        protocol_config={"allow_all_attrs": True,
                                                         "allow_public_attrs": True,
                                                         "allow_pickle": True})
        self._thread = threading.Thread(target=self._servidor.start,
                                        name="ponte-falsa", daemon=True)
        self._thread.start()
        _espera_porta(self.porta, 5.0)
        return self

    def parar(self):
        if self._servidor is not None:
            self._servidor.close()
            self._servidor = None
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

def _espera_porta(porta, prazo):
    import socket
    fim = time.time() + prazo
    while time.time() < fim:
        try:
            with socket.create_connection(("127.0.0.1", porta), 0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"porta {porta} nao abriu em {prazo}s")
