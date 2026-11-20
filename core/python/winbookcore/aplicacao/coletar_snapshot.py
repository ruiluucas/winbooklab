"""Caso de uso: coletar snapshots/ticks e manter o estado da sessão vivo.

DONO ÚNICO DO ESTADO (corrige a violação V3)
    Antes o `Estado` do coletor e o `MotorA9` mantinham `mids`, `mids_dia` e
    `ticks` em paralelo, e o `main` copiava de um para o outro. Agora:
      - `EstadoDeMercado` guarda o que o app precisa (último snapshot, ladder,
        contadores, agregado por segundo para o arquivo);
      - `SessaoA9` guarda as janelas que a REGRA precisa;
      - este caso de uso é o único lugar que escreve nos dois, num passo só.
    Não existe mais cópia manual de janela entre camadas.

O QUE ELE NÃO FAZ
    Não cria thread, não dorme, não reconecta. Quem dita o ritmo é o
    orquestrador (infra). Aqui é `aplicar_snapshot(...)`/`aplicar_tick(...)`.
"""
from __future__ import annotations

import threading
import time

from ..dominio.lado import LADO_ASK, LADO_BID, lado_inferido
from ..dominio.mercado import AgregadoSegundo, Snapshot, Tick
from ..dominio.parametros import JAN_MEMORIA
from .sessao import SessaoA9


class EstadoDeMercado:
    """Memória compartilhada: o que o app desenha e o gravador arquiva.

    Lock curto e sem I/O dentro; escritas são troca de referência e `append`.
    """

    def __init__(self, simbolo: str, janela_dia: int = 200_000):
        self.simbolo = simbolo
        self.lock = threading.RLock()
        self.snapshot: Snapshot | None = None
        self.ladder: dict[tuple, int] = {}     # {(lado, preco): volume}
        self.mids: list[float] = []            # espelho p/ diagnóstico
        self.ticks: list[Tick] = []
        self.agregado: dict[int, AgregadoSegundo] = {}
        self.n_snap = 0
        self.n_tick = 0
        self.n_reconexao = 0
        self.latencias_ms: list[float] = []
        self.erros: list[str] = []
        self.ultimo_tick_ts = 0.0
        # Períodos em que só um dos fluxos estava chegando. Registrar aqui é
        # o que permite, depois, dizer "este trecho não tem book" sem
        # adivinhar pelo buraco na tabela: o dado faltante é DECLARADO na
        # hora, não inferido no fim.
        self.degradados: list[dict] = []
        self.janela_dia = janela_dia
        self.inicio = time.time()

    def registra_degradado(self, qual: str) -> None:
        """Anota que `qual` ('book' ou 'tick') parou e o outro continua.

        Não abre um período novo a cada checagem: se o último registro é do
        mesmo fluxo e tem menos de 60 s, é o MESMO período degradado.
        """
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
            return {
                "n_snap": self.n_snap,
                "n_tick": self.n_tick,
                "n_reconexao": self.n_reconexao,
                "lat_med": round(lat[len(lat) // 2], 1) if lat else None,
                "lat_p95": round(lat[int(len(lat) * 0.95)], 1) if lat else None,
                "uptime": round(time.time() - self.inicio, 1),
            }


class ColetarSnapshot:
    """Aplica leituras da fonte ao estado e à sessão."""

    def __init__(self, estado: EstadoDeMercado, sessao: SessaoA9,
                 max_ticks: int = 20_000):
        self.estado = estado
        self.sessao = sessao
        self.max_ticks = max_ticks

    # ----------------------------------------------------------- escritas
    def aplicar_snapshot(self, snap: Snapshot) -> bool:
        """Grava o snapshot e alimenta a sessão. False se o book é inválido."""
        if not snap.valido:
            return False
        with self.estado.lock:
            self.estado.snapshot = snap
            self.estado.ladder = snap.ladder_por_nivel()
            self.estado.n_snap += 1
            self.estado.mids.append(snap.mid)
            if len(self.estado.mids) > JAN_MEMORIA:
                del self.estado.mids[0]
            self.estado.agregado[int(snap.ts.timestamp())] = _agrega_snapshot(
                self.estado.agregado.get(int(snap.ts.timestamp())), snap)
        self.sessao.empurra(snap.mid, snap.ts.timestamp())
        return True

    def aplicar_tick(self, tick: Tick) -> None:
        with self.estado.lock:
            self.estado.ticks.append(tick)
            if len(self.estado.ticks) > self.max_ticks:
                del self.estado.ticks[0]
            self.estado.n_tick += 1
            self.estado.ultimo_tick_ts = tick.ts.timestamp()
            seg = int(tick.ts.timestamp())
            self.estado.agregado[seg] = _agrega_tick(
                self.estado.agregado.get(seg), tick)
        self.sessao.empurra_tick(tick.ts.timestamp(), tick.lado, tick.volume)

    def repoe_agressao(self) -> None:
        """Repassa à sessão os ticks dentro da janela de agressão.

        Substitui o acesso direto a `motor._ticks` que existia no `main`.
        """
        agora = self.estado.snapshot.ts.timestamp() if self.estado.snapshot else 0.0
        if not agora:
            return
        with self.estado.lock:
            # (ts, lado, volume): lado sem volume não existe em tick do MT5 —
            # mas se vier 0, o bookmap mostra 0, que é honesto.
            recentes = [(t.ts.timestamp(), t.lado, t.volume) for t in self.estado.ticks
                        if t.ts.timestamp() >= agora - 30 and t.lado]
        self.sessao.repoe_agressao(recentes)

    # ------------------------------------------------------------ leituras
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

    def drenar_agregados(self, antes_de_seg: int) -> list[AgregadoSegundo]:
        """Saca os segundos já fechados para o arquivo. Sem isso o dict cresce."""
        with self.estado.lock:
            prontos = [a for s, a in self.estado.agregado.items() if s < antes_de_seg]
            for a in prontos:
                self.estado.agregado.pop(a.ts, None)
        return prontos


def _agrega_snapshot(atual: AgregadoSegundo | None, snap: Snapshot) -> AgregadoSegundo:
    """Acumula um snapshot no agregado do segundo (médias ponderadas)."""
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
