from __future__ import annotations

import threading
import time
from collections import deque
from datetime import date

from ..dominio.lado import LADO_ASK, LADO_BID, lado_inferido
from ..dominio.mercado import AgregadoSegundo, Snapshot, Tick
from ..dominio.parametros import JANELA_AGRESSAO, JAN_MEMORIA
from .sessao import SessaoA9

TICKS_MAX_PADRAO = 20_000

VOL_SEGUNDOS = 300

FILA_SNAP_MAX = 600

LIMITE_S = 5.0

class EstadoDeMercado:

    def __init__(self, simbolo: str, janela_dia: int = 200_000):
        self.simbolo = simbolo
        self.lock = threading.RLock()
        self.snapshot: Snapshot | None = None
        self.cobertura = None
        self.janela_cobertura_s = 3600
        self.mids: deque[float] = deque(maxlen=JAN_MEMORIA)
        self.ticks: deque[Tick] = deque(maxlen=TICKS_MAX_PADRAO)
        self.agregado: dict[int, AgregadoSegundo] = {}
        self.vol_por_segundo: dict[int, list[float]] = {}
        self.n_snap = 0
        self.n_tick = 0
        self.n_reconexao = 0
        self.latencias_ms: deque[float] = deque(maxlen=500)
        self.erros: list[str] = []
        self.ultimo_tick_ts = 0.0
        self.n_leilao = 0
        self.ultimo_leilao_ts = 0.0
        self.data_pregao_atual: date | None = None
        self.fechamento_d_anterior: float | None = None
        self.degradados: list[dict] = []
        self.janela_dia = janela_dia
        self.inicio = time.time()
        from ..dominio.rastreador import RastreadorMicroestrutura
        self.micro = RastreadorMicroestrutura()
        from ..dominio.ifr import AgregadorIFR
        self.ifr = AgregadorIFR()

    def vira_o_dia(self, data_evento: date) -> bool:
        with self.lock:
            if self.data_pregao_atual is None:
                self.data_pregao_atual = data_evento
                return False
            if data_evento == self.data_pregao_atual:
                return False
            if self.mids:
                self.fechamento_d_anterior = self.mids[-1]
            self.mids.clear()
            self.ticks.clear()
            self.agregado.clear()
            self.data_pregao_atual = data_evento
            self.micro.zera_dia()
            self.ifr.zera()
            return True

    def registra_degradado(self, qual: str) -> None:
        with self.lock:
            agora = time.time()
            if (self.degradados
                    and self.degradados[-1]["qual"] == qual
                    and agora - self.degradados[-1]["fim"] < 60):
                self.degradados[-1]["fim"] = agora
                self.degradados[-1]["n"] += 1
                return
            self.degradados.append({"qual": qual, "inicio": agora,
                                    "fim": agora, "n": 1})

    @property
    def ultimo_book_ts(self) -> float:
        snap = self.snapshot
        return snap.ts.timestamp() if snap is not None else 0.0

    def stats(self) -> dict:
        with self.lock:
            lat = sorted(self.latencias_ms)
            agora = time.time()
            idade_tick = (round(agora - self.ultimo_tick_ts, 1)
                          if self.ultimo_tick_ts else None)
            ult_book = self.ultimo_book_ts or 0.0
            idade_book = round(agora - ult_book, 1) if ult_book else None
            return {
                "n_snap": self.n_snap,
                "n_tick": self.n_tick,
                "n_reconexao": self.n_reconexao,
                "lat_med": round(lat[len(lat) // 2], 1) if lat else None,
                "lat_p95": round(lat[int(len(lat) * 0.95)], 1) if lat else None,
                "uptime": round(agora - self.inicio, 1),
                "tick_ok": idade_tick is not None and idade_tick < LIMITE_S,
                "book_ok": idade_book is not None and idade_book < LIMITE_S,
                "idade_tick_s": idade_tick,
                "idade_book_s": idade_book,
                "erros": list(self.erros[-5:]),
            }

class ColetarSnapshot:

    def __init__(self, estado: EstadoDeMercado, sessao: SessaoA9,
                 max_ticks: int = 20_000):
        self.estado = estado
        self.sessao = sessao
        if getattr(sessao, "ifr", None) is None:
            sessao.ifr = estado.ifr
        self._fila_snap: deque = deque(maxlen=FILA_SNAP_MAX)
        self.max_ticks = max_ticks

    def _vira_se_preciso(self, ts) -> bool:
        data_ev = ts.date() if hasattr(ts, "date") else ts
        if not self.estado.vira_o_dia(data_ev):
            return False
        self.sessao.zera_dia()
        return True

    def aplicar_snapshot(self, snap: Snapshot) -> bool:
        em_leilao = not snap.valido
        self._vira_se_preciso(snap.ts)
        with self.estado.lock:
            self.estado.snapshot = snap
            self._fila_snap.append(snap)
            if len(self._fila_snap) > FILA_SNAP_MAX:
                self._fila_snap.popleft()
            self.estado.n_snap += 1
            if em_leilao:
                self.estado.n_leilao += 1
                self.estado.ultimo_leilao_ts = snap.ts.timestamp()
            else:
                self.estado.mids.append(snap.mid)
                self.estado.agregado[int(snap.ts.timestamp())] = _agrega_snapshot(
                    self.estado.agregado.get(int(snap.ts.timestamp())), snap)
            self.estado.micro.empurra_snapshot(snap)
        if em_leilao:
            return False
        self.sessao.empurra_snapshot(snap, snap.ts.timestamp())
        return True

    def aplicar_tick(self, tick: Tick) -> None:
        self._vira_se_preciso(tick.ts)
        with self.estado.lock:
            self.estado.ticks.append(tick)
            self.estado.n_tick += 1
            self.estado.ultimo_tick_ts = tick.ts.timestamp()
            seg = int(tick.ts.timestamp())
            self.estado.agregado[seg] = _agrega_tick(
                self.estado.agregado.get(seg), tick)
            self._soma_vol_segundo(seg, tick.lado, tick.volume)
            self.estado.micro.empurra_tick(tick)
            self.estado.ifr.empurra(tick.ts.timestamp(), tick.last,
                                    tick.volume)
        self.sessao.empurra_tick(tick.ts.timestamp(), tick.lado, tick.volume)

    def _soma_vol_segundo(self, seg: int, lado: int, volume: float) -> None:
        if not lado:
            return
        balde = self.estado.vol_por_segundo.get(seg)
        if balde is None:
            balde = [0.0, 0.0]
            self.estado.vol_por_segundo[seg] = balde
            if len(self.estado.vol_por_segundo) > VOL_SEGUNDOS * 2:
                corte = seg - VOL_SEGUNDOS
                for k in [k for k in self.estado.vol_por_segundo if k < corte]:
                    del self.estado.vol_por_segundo[k]
        if lado > 0:
            balde[0] += float(volume or 0.0)
        else:
            balde[1] += float(volume or 0.0)

    def vol_agressivo_recente(self, agora: float | None = None) -> list[tuple[int, float, float]]:
        t = agora if agora is not None else (
            self.estado.snapshot.ts.timestamp() if self.estado.snapshot else 0.0)
        if not t:
            return []
        corte = int(t) - VOL_SEGUNDOS
        with self.estado.lock:
            itens = [(s, v[0], v[1]) for s, v in self.estado.vol_por_segundo.items()
                     if s >= corte]
        return sorted(itens)

    def repoe_agressao(self) -> None:
        agora = self.estado.snapshot.ts.timestamp() if self.estado.snapshot else 0.0
        if not agora:
            return
        corte = agora - JANELA_AGRESSAO
        limite_msc = int(corte * 1000) - 1
        recentes = []
        with self.estado.lock:
            for t in reversed(self.estado.ticks):
                if t.time_msc < limite_msc:
                    break
                ts = t.ts.timestamp()
                if ts >= corte and t.lado:
                    recentes.append((ts, t.lado, t.volume))
        recentes.reverse()
        self.sessao.repoe_agressao(recentes)

    def retrato(self) -> dict:
        with self.estado.lock:
            return {
                "snapshot": self.estado.snapshot,
                "ladder": tuple(self.estado.snapshot.por_lado()) if self.estado.snapshot else (),
                "ticks": list(self.estado.ticks),
                "n_snap": self.estado.n_snap,
                "n_tick": self.estado.n_tick,
                "n_reconexao": self.estado.n_reconexao,
            }

    def saudavel(self, limite_s: float = 5.0) -> bool:
        import time
        return (time.time() - self.estado.ultimo_book_ts) < limite_s

    def drenar_snapshots(self) -> list[Snapshot]:
        with self.estado.lock:
            pendentes = list(self._fila_snap)
            self._fila_snap.clear()
        return pendentes

    def drenar_agregados(self, antes_de_seg: int) -> list[AgregadoSegundo]:
        with self.estado.lock:
            prontos = [a for s, a in self.estado.agregado.items() if s < antes_de_seg]
            for a in prontos:
                self.estado.agregado.pop(a.ts, None)
        return prontos

def _agrega_snapshot(atual: AgregadoSegundo | None, snap: Snapshot) -> AgregadoSegundo:
    base = atual or AgregadoSegundo(ts=int(snap.ts.timestamp()), bid=snap.bid,
                                    ask=snap.ask, mid=snap.mid)
    vb = va = 0
    pb = pa = 0.0
    for lado, preco, vol in snap.por_lado():
        if lado == LADO_BID:
            vb += vol
            pb += preco * vol
        else:
            va += vol
            pa += preco * vol
    return AgregadoSegundo(
        ts=base.ts, bid=snap.bid, ask=snap.ask, mid=snap.mid,
        nivel_bid=(pb / vb) if vb else 0.0,
        nivel_ask=(pa / va) if va else 0.0,
        vol_bid=base.vol_bid, vol_ask=base.vol_ask,
        n_snap=base.n_snap + 1,
    )

def _agrega_tick(atual: AgregadoSegundo | None, tick: Tick) -> AgregadoSegundo:
    seg = int(tick.ts.timestamp())
    base = atual or AgregadoSegundo(ts=seg, bid=tick.bid, ask=tick.ask,
                                    mid=(tick.bid + tick.ask) / 2)
    vol_bid = base.vol_bid + (int(tick.volume) if tick.lado > 0 else 0)
    vol_ask = base.vol_ask + (int(tick.volume) if tick.lado < 0 else 0)
    return AgregadoSegundo(
        ts=base.ts, bid=base.bid, ask=base.ask, mid=base.mid,
        nivel_bid=base.nivel_bid, nivel_ask=base.nivel_ask,
        vol_bid=vol_bid, vol_ask=vol_ask, n_snap=base.n_snap,
    )

__all__ = ["EstadoDeMercado", "ColetarSnapshot", "lado_inferido", "LADO_BID", "LADO_ASK"]
