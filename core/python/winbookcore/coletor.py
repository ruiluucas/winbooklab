"""Coletor: MT5 --RPyC--> memoria propria.

O estado em memoria e a fonte de verdade durante a sessao. Nada aqui consulta
banco. O que sai daqui:
    - `Ladder` (dict {(lado, preco): volume}) trocado atomicamente;
    - `deque` de mids (janela curta + dia) para a estrategia;
    - `deque` de ticks para agressao e para o arquivo;
    - agregado por segundo para o gravador.

DESENHO DE THREADS
    RPyC classico serializa request/response por conexao: um `market_book_get`
    de 6-48 ms bloqueia a conexao inteira. Por isso duas conexoes e duas
    threads (como o v5), e o resultado vai para a estrategia por uma `deque`
    com lock curto. As threads NAO sao daemon: `parar()` sinaliza o Event,
    faz `join` com prazo e o processo termina limpo — PID 1 num container
    ignorando SIGTERM vira `docker stop` esperando 10 s para matar na marra.

POLITICA DE FALHA
    - 3 leituras falhas seguidas => reconecta com backoff;
    - ao reconectar, o estado do delta e ZERADO (comparar preco antes/depois da
      queda gera delta falso, foi bug medido no v5);
    - reconexao esgotada => `ErroPonte` sobe e o supervisor decide (o main
      reinicia o coletor inteiro, nao a metade).
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from .mt5_cliente import ClienteMT5, ErroPonte, LADO_ASK, LADO_BID

log = logging.getLogger("core.coletor")

BRT = timezone(timedelta(hours=-3))
INTERVALO_MS = 100          # alvo de polling (~10 snap/s)
FALHAS_PARA_RECONECTAR = 3
JAN_TICK = 20_000           # ticks em memoria para agressao/arquivo


class Snapshot:
    """Um book lido. Imutavel o suficiente: quem le nao mexe."""

    __slots__ = ("ts", "t_recv_ns", "bid", "ask", "mid", "ladder", "spread")

    def __init__(self, ts, t_recv_ns, bid, ask, ladder):
        self.ts = ts
        self.t_recv_ns = t_recv_ns
        self.bid = bid
        self.ask = ask
        self.mid = (bid + ask) / 2.0
        self.ladder = ladder
        self.spread = ask - bid


class Tick:
    __slots__ = ("ts", "sym", "time_msc", "bid", "ask", "last", "volume",
                 "lado", "t_recv_ns")

    def __init__(self, ts, sym, time_msc, bid, ask, last, volume, lado, t_recv_ns):
        self.ts = ts
        self.sym = sym
        self.time_msc = time_msc
        self.bid = bid
        self.ask = ask
        self.last = last
        self.volume = volume
        self.lado = lado
        self.t_recv_ns = t_recv_ns


def lado_inferido(t):
    """+1 compra, -1 venda, 0 indefinido — regra do v5 (nao ha flag do servidor).

    `copy_ticks_from` devolve 0 em qualquer janela nesse servidor, entao a
    agressao so pode ser inferida comparando `last` com bid/ask.
    """
    if t.last >= t.ask:
        return 1
    if t.last <= t.bid:
        return -1
    return 0


class Estado:
    """Memoria compartilhada entre as threads do coletor e o loop da estrategia.

    Lock unico e curto: as escritas sao troca de referencia (ladder, snapshot)
    e `append` de deque; as leituras copiam o minimo necessario. Nunca segura
    lock durante I/O.
    """

    def __init__(self, simbolo, janela_dia=200_000):
        self.simbolo = simbolo
        self.lock = threading.Lock()
        self.ladder = {}                       # {(lado, preco): volume}
        self.snapshot = None                   # ultimo Snapshot
        self.mids = deque(maxlen=6_000)        # janela curta (zonas)
        self.mids_dia = deque(maxlen=janela_dia)
        self.ticks = deque(maxlen=JAN_TICK)
        self.agregado = {}                     # ts_seg -> {...} (gravador)
        self.n_snap = 0
        self.n_tick = 0
        self.n_reconexao = 0
        self.latencias_ms = deque(maxlen=500)
        self.inicio = time.time()
        self.ultimo_book_ts = 0.0
        self.ultimo_tick_ts = 0.0
        self.erros = deque(maxlen=50)

    # ------------------------------------------------------------- escrita
    def aplica_snapshot(self, snap):
        with self.lock:
            self.ladder = {(l, p): v for l, p, v in snap.ladder}
            self.snapshot = snap
            self.mids.append(snap.mid)
            self.mids_dia.append(snap.mid)
            self.n_snap += 1
            self.ultimo_book_ts = snap.ts
            seg = int(snap.ts.timestamp())
            a = self.agregado.setdefault(seg, {
                "ts": seg, "bid": snap.bid, "ask": snap.ask, "mid": snap.mid,
                "nivel_bid": 0.0, "nivel_ask": 0.0, "vol_bid": 0, "vol_ask": 0,
                "n_snap": 0})
            a["n_snap"] += 1
            # medias do segundo: nivel = preco medio, vol = volume total do lado
            vb = va = 0
            pb = pa = 0
            for l, p, v in snap.ladder:
                if l == LADO_BID:
                    vb += v
                    pb += p * v
                else:
                    va += v
                    pa += p * v
            a["vol_bid"], a["vol_ask"] = vb, va
            a["nivel_bid"] = (pb / vb) if vb else 0.0
            a["nivel_ask"] = (pa / va) if va else 0.0

    def aplica_tick(self, tk):
        with self.lock:
            self.ticks.append(tk)
            self.n_tick += 1
            self.ultimo_tick_ts = tk.ts
            seg = int(tk.ts.timestamp())
            a = self.agregado.setdefault(seg, {
                "ts": seg, "bid": tk.bid, "ask": tk.ask, "mid": (tk.bid + tk.ask) / 2,
                "nivel_bid": 0.0, "nivel_ask": 0.0, "vol_bid": 0, "vol_ask": 0,
                "n_snap": 0})
            if tk.lado > 0:
                a["vol_bid"] += int(tk.volume)
            elif tk.lado < 0:
                a["vol_ask"] += int(tk.volume)

    def poda_agregado(self, antes_de):
        """Descarta segundos ja gravados. Sem isso o dict cresce o dia todo."""
        with self.lock:
            for k in [k for k in self.agregado if k < antes_de]:
                del self.agregado[k]

    # ------------------------------------------------------------- leitura
    def retrato(self):
        """Copia consistente para a estrategia/WS. Custo O(len(mids copiados)).

        `mids_dia` NAO e copiado aqui: a estrategia e o mesmo processo e le a
        deque sob lock curto via `mids_dia_lista()` quando precisa do zigzag.
        """
        with self.lock:
            return {
                "snapshot": self.snapshot,
                "mids": list(self.mids),
                "ticks": list(self.ticks),
                "n_snap": self.n_snap,
                "n_tick": self.n_tick,
                "n_reconexao": self.n_reconexao,
            }

    def mids_dia_lista(self):
        with self.lock:
            return list(self.mids_dia)

    def stats(self):
        with self.lock:
            lat = sorted(self.latencias_ms)
            return {
                "n_snap": self.n_snap,
                "n_tick": self.n_tick,
                "n_reconexao": self.n_reconexao,
                "lat_med": round(lat[len(lat) // 2], 1) if lat else None,
                "lat_p95": round(lat[int(len(lat) * 0.95)], 1) if lat else None,
                "uptime": round(time.time() - self.inicio, 1),
            }


class _Leitor(threading.Thread):
    """Base das duas threads de leitura. Para por Event, nao por daemon."""

    def __init__(self, nome, estado: Estado, cliente: ClienteMT5, parar: threading.Event):
        super().__init__(name=nome, daemon=False)
        self.estado = estado
        self.cliente = cliente
        self.parar_ev = parar
        self.falhas = 0

    def _reconectar(self):
        self.estado.n_reconexao += 1
        log.warning("[%s] %d falhas seguidas, reconectando", self.name, self.falhas)
        if not self.cliente.reconectar(parar=self.parar_ev):
            raise ErroPonte(f"{self.name}: reconexao esgotada")
        self.falhas = 0


class ThreadBook(_Leitor):
    def run(self):
        while not self.parar_ev.is_set():
            t0 = time.time_ns()
            try:
                r = self.cliente.book()
                t1 = time.time_ns()
                if r is None:
                    # book vazio logo apos market_book_add e normal: nao e falha
                    self.parar_ev.wait(INTERVALO_MS / 1000)
                    continue
                bid, ask, ladder = r
                self.falhas = 0
                self.estado.latencias_ms.append((t1 - t0) / 1e6)
                self.estado.aplica_snapshot(
                    Snapshot(datetime.now(BRT), t1, bid, ask, ladder))
            except ErroPonte as e:
                self.falhas += 1
                self.estado.erros.append(f"book: {str(e)[:120]}")
                log.warning("[book] %s (falha %d)", str(e)[:90], self.falhas)
                if self.falhas >= FALHAS_PARA_RECONECTAR:
                    if not self._sobrevive_a_reconexao():
                        return
                self.parar_ev.wait(0.5)
                continue
            except Exception as e:  # noqa: BLE001
                self.estado.erros.append(f"book inesperado: {str(e)[:120]}")
                log.exception("[book] erro inesperado")
                self.parar_ev.wait(1.0)
                continue
            resto = INTERVALO_MS / 1000 - (time.time_ns() - t0) / 1e9
            if resto > 0:
                self.parar_ev.wait(resto)

    def _sobrevive_a_reconexao(self):
        try:
            self._reconectar()
            return True
        except ErroPonte as e:
            self.estado.erros.append(str(e)[:200])
            log.error("[book] %s", e)
            self.parar_ev.set()  # derruba o coletor inteiro de forma coordenada
            return False


class ThreadTick(_Leitor):
    def run(self):
        ant = None
        while not self.parar_ev.is_set():
            t0 = time.time_ns()
            try:
                t = self.cliente.tick()
                t1 = time.time_ns()
                self.falhas = 0
                if t is None:
                    self.parar_ev.wait(0.05)
                    continue
                if t.time_msc == ant:
                    self.parar_ev.wait(0.02)
                    continue
                ant = t.time_msc
                self.estado.aplica_tick(Tick(
                    datetime.now(BRT), self.estado.simbolo, int(t.time_msc),
                    float(t.bid), float(t.ask), float(t.last), float(t.volume_real),
                    lado_inferido(t), t1))
            except ErroPonte as e:
                self.falhas += 1
                self.estado.erros.append(f"tick: {str(e)[:120]}")
                log.warning("[tick] %s (falha %d)", str(e)[:90], self.falhas)
                if self.falhas >= FALHAS_PARA_RECONECTAR:
                    try:
                        self._reconectar()
                        ant = None
                    except ErroPonte as e2:
                        self.estado.erros.append(str(e2)[:200])
                        log.error("[tick] %s", e2)
                        self.parar_ev.set()
                        return
                self.parar_ev.wait(0.5)
                continue
            except Exception:  # noqa: BLE001
                log.exception("[tick] erro inesperado")
                self.parar_ev.wait(1.0)
                continue
            resto = 0.05 - (time.time_ns() - t0) / 1e9
            if resto > 0:
                self.parar_ev.wait(resto)


class Coletor:
    """Dono do estado e das duas threads. `iniciar()`/`parar()` sao idempotentes."""

    def __init__(self, simbolo, host=None, port=None):
        self.simbolo = simbolo
        self.host, self.port = host, port
        self.estado = Estado(simbolo)
        self.parar_ev = threading.Event()
        self.cli_book: ClienteMT5
        self.cli_tick: ClienteMT5
        self._threads: list[threading.Thread] = []
        self.erro: str | None = None

    def prepara(self):
        """Conexoes + market_book_add. Levanta ErroPonte se a ponte nao responde."""
        self.cli_book = ClienteMT5(self.host, self.port, self.simbolo,
                                   com_book=True, tentativas_conexao=0)
        self.cli_book.conectar()
        # market_book_get devolve 0 logo depois do add
        time.sleep(1.0)
        self.cli_tick = ClienteMT5(self.host, self.port, self.simbolo,
                                   com_book=False, tentativas_conexao=0)
        self.cli_tick.conectar()
        return self

    def aquece_do_banco(self, mids):
        """Historico do dia para o zigzag (SELECT unico no start, fora do loop)."""
        if not mids:
            return 0
        with self.estado.lock:
            self.estado.mids_dia.extend(mids[-200_000:])
            self.estado.mids.extend(mids[-6_000:])
        log.info("aquecido com %d mids do dia", len(mids))
        return len(mids)

    def iniciar(self):
        if self._threads:
            return self
        self.parar_ev.clear()
        self._threads = [ThreadBook("book", self.estado, self.cli_book, self.parar_ev),
                         ThreadTick("tick", self.estado, self.cli_tick, self.parar_ev)]
        for t in self._threads:
            t.start()
        log.info("coletor ativo: %s @ %s:%s", self.simbolo, self.host, self.port)
        return self

    def saudavel(self):
        """Book frescou nos ultimos 5 s? Usado pelo supervisor do main."""
        return (time.time() - self.estado.ultimo_book_ts) < 5.0

    def parar(self, prazo=5.0):
        self.parar_ev.set()
        for t in self._threads:
            t.join(timeout=prazo)
            if t.is_alive():
                log.error("thread %s nao terminou em %.1fs", t.name, prazo)
        self._threads = []
        for cli in (self.cli_book, self.cli_tick):
            if cli is not None:
                cli.fechar()
        log.info("coletor parado: %s", self.estado.stats())
