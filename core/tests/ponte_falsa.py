"""Ponte MT5 falsa, servida por RPyC, para rodar o core sem o MT5 aberto.

POR QUE ISTO EXISTE
    O core fala com o MT5 por `rpyc.classic`: ele acessa `conn.modules["MetaTrader5"]`.
    Um servidor RPyC que exponha um modulo com a MESMA API (initialize,
    symbol_select, market_book_add, market_book_get, symbol_info_tick) exercita
    o caminho de codigo real do coletor — serializacao RPyC, socket, as duas
    threads, o Estado, a estrategia e o WebSocket. O que NAO e testado e o MT5
    em si (isso so a ponte real prova).

    E o que permite rodar este repositorio em CI sem Windows, Wine nem MT5.

Uso (pelo teste de integracao):
    servidor = PonteFalsa(porta=18813).iniciar()
    ... ClienteMT5("127.0.0.1", 18813) ...
    servidor.parar()
"""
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

# Flags do MT5 (mesmos valores de `dominio/lado.py` e `bridge/server.py`).
TICK_FLAG_LAST = 8
TICK_FLAG_BUY = 32
TICK_FLAG_SELL = 64

BookInfo = namedtuple("BookInfo", "type price volume name")
Tick = namedtuple("Tick", "time bid ask last volume time_msc flags volume_real")


class Mt5Falso:
    """API minima do MetaTrader5, com preco que anda (random walk limitado).

    `recusando=True` faz `initialize()` devolver False, como o terminal real
    antes de logar: o `ClienteMT5` levanta `ErroPonte` e o `Coletor.prepara`
    nunca abre. É o estado "só a ponta foi desligada / MT5 ainda subindo", que
    o teste do botão precisa poder produzir — com a ponte sempre respondendo,
    qualquer código passaria.
    """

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
        # `initialize` é chamado pelo processo REMOTO (o core): o recusa não
        # pode vir de atributo local deste processo. Por isso o estado mora num
        # arquivo (existe = recusa) que os DOIS processos enxergam.
        self._flag = flag

    def _flag_ativa(self) -> bool:
        """O arquivo-flag existe? (existe = `initialize` recusa)

        Lido por `open`, não por `os.path.exists`: o processo do core passou
        ~40 s fazendo stat num diretório e pode ficar com a entrada em cache
        (O_DIRECTORY negativa). O open revalida o diretório e vê o arquivo que
        o processo de teste acabou de apagar.
        """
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
        # bid: PIOR preco primeiro (descendente); ask: PIOR primeiro (ascendente).
        # Essa e a ordem crua que o coletor v5 documentou — o ClienteMT5 ordena.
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
        # um a cada 3 ticks e agressivo
        r = self._rng.inteiro(3)
        last = ask if r == 0 else (bid if r == 1 else m)
        flags = TICK_FLAG_BUY if r == 0 else (TICK_FLAG_SELL if r == 1
                                              else TICK_FLAG_LAST)
        return Tick(0, bid, ask, last, 1.0, self._tick_ant, flags,
                    float(self._rng.inteiro(20) + 1))

    def copy_ticks_from(self, symbol, from_epoch_s, count, flags):
        """Janela de negócios desde `from_epoch_s` — imita o MT5 de verdade.

        MEIA-NOITE QUANDO PEDEM DESDE 0
            O MT5 real devolve, no máximo, o histórico que tem. Aqui `count`
            limita e a janela é de 1 s sintético: cada chamada gera negócios
            novos com `time_msc` crescente, para exercitar o cursor.

        RAJADA NO MESMO MS — 32, NÃO 3 (corrigido 07/12/2026)
            Antes: 3 negócios no mesmo `time_msc` a cada 5 chamadas, isto é,
            UM ms empatado a cada ~100 ms de fita. O `MARGEM_FECHAMENTO_MS`
            (120 ms) do cursor classifica empatados dentro da janela como
            negócio NOVO — o dublê nunca exercitava a fronteira e, com o
            mesmo ms em dois polls seguidos, `novos()` podia descartar o lote
            INTEIRO e a thread ficava girando para sempre (`n_tick` 0 em
            `test_coletor_pollea_a_cerca_de_100ms`, medido).

            32 cabem no teto de `COUNT_TICKS` (600): o dublê não inflava o
            lote a ponto de acionar a pagina e devolver o MESMO lote
            saturado em todos os polls.
        """
        if str(flags) == "2" and not self._book_add:
            # COPY_TICKS_TRADE funciona sem market_book_add; o MT5 também.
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
        """Intervalo fechado — o caminho da RECUPERAÇÃO (07/12/2026).

        Devolve vazio: este dublê gera fita no PRESENTE e não guarda
        histórico. Teste que precisa de histórico usa `FonteQueCai`
        (`test_coletor_recupera_buraco.py`). Um `[]` aqui é o caso honesto
        de "a ponte não tem aquele trecho": quem chama declara a lacuna.
        """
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
        return self.inteiro(5) - 2      # -2..+2 passos de 5 pts


class _Servico(rpyc.utils.classic.SlaveService):
    """SlaveService: o que `rpyc.classic.connect` espera do lado servidor.

    Fornece `getmodule`, `eval`, `execute` — exatamente o que o `mt5server.exe`
    real expoe e o que `conn.modules['MetaTrader5']` usa. O servico apenas
    instala o modulo falso em `sys.modules` ANTES de o cliente perguntar.
    """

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
        """Relógio UTC do servidor, como `bridge/server.py` expõe.

        Recebe `simbolo` porque `ClienteMT5._chama("agora_servidor",
        self.simbolo)` passa o símbolo em TODA chamada — uniformidade do
        adaptador. O parâmetro é ignorado aqui: o relógio do servidor não
        depende do símbolo.

        POR QUE ESTE MÉTODO FALTAVA (07/12/2026)
            Sem ele, `c.agora_servidor()` levantava `ErroPonte("sem conexao")`
            e o coletor caía no relógio local. E `n_tick` ficava 0 no teste
            de pipeline, que parecia defeito do coletor — era a ponte falsa
            incompleta. Um fake que não imita a interface inteira testa a si
            mesmo, não o sistema.
        """
        import time as _t
        return int(_t.time())


class PonteFalsa:
    """Sobe um RPyC ThreadedServer cujo `modules['MetaTrader5']` e `Mt5Falso`."""

    def __init__(self, porta=18813, atraso_s=0.0, flag=None, **kw):
        self.porta = porta
        # Caminho do arquivo-flag repassado ao módulo falso. Precisa ser
        # parâmetro: `os.getenv` aqui leria o ambiente do PROCESSO DE TESTE,
        # não o do core — o core não fala com a ponte por variável de ambiente.
        self.flag = flag
        # `atraso_s`: a porta só começa a escutar depois disso. É o que o
        # terminal real faz ao subir (Wine + login); sem essa janela, um teste
        # que precisa ver o core "tentando de novo" veria tudo instantâneo.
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
