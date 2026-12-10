from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger("core.wiring")
from collections import deque
from dataclasses import dataclass, field

from ..aplicacao.coletar_snapshot import ColetarSnapshot, EstadoDeMercado
from ..aplicacao.decidir_entrada import DecidirEntrada
from ..aplicacao.ligar_ponta import LigarPonta
from ..aplicacao.publicar_estado import montar_estado
from ..aplicacao.sessao import SessaoA9
from ..aplicacao.tratar_comando import TratarComando
from ..portas.fonte_mercado import FonteDeMercado
from ..portas.persistencia import (
    LeitorDeHistorico, RepositorioDeBook, RepositorioDeTrades,
)
from ..portas.saidas import ExecutorDeOrdem, PublicadorDeEstado
from .config import Config

@dataclass
class Aplicacao:

    config: Config
    estado: EstadoDeMercado
    sessao: SessaoA9
    coletar: ColetarSnapshot
    decidir: DecidirEntrada
    comandos: TratarComando
    cobertura: object = field(default=None)
    ponta: LigarPonta | None = None
    provedor_estado: object = field(default=None)
    gravador: RepositorioDeBook | None = None
    gravador_decisoes: RepositorioDeTrades | None = None
    fonte_book: FonteDeMercado | None = None
    fonte_tick: FonteDeMercado | None = None
    publicador: PublicadorDeEstado | None = None
    leitor: LeitorDeHistorico | None = None
    executor: ExecutorDeOrdem | None = None
    coletor: object | None = None
    guardiao: object | None = None

    def tratar_cmd(self, msg: dict) -> dict:
        return self.comandos.executar(msg)

    def idade_dado_s(self) -> float | None:
        with self.estado.lock:
            snap = self.estado.snapshot
        if snap is None or getattr(snap, "t_recv_ns", None) is None:
            return None
        return max(0.0, (time.monotonic_ns() - snap.t_recv_ns) / 1e9)

    def tem_ordem_indeterminada(self) -> bool:
        return getattr(self.sessao, "estado_indeterminado", None) is not None

    def _marca_fluxos(self) -> tuple:
        with self.estado.lock:
            snap = self.estado.snapshot
            book = snap.t_recv_ns if snap is not None else None
            tick = self.estado.n_tick
        return book, tick

    def leitura_muda(self, pausa_s: float | None = None) -> dict:
        if self.sessao.ponte != "ligada":
            return {"book": False, "tick": False, "qualquer": False, "algum": False}

        pausa_s = 2.0 if pausa_s is None else pausa_s

        b_depois, t_depois = self._marca_fluxos()
        if pausa_s <= 0:
            with self.estado.lock:
                antes = self._marca_anterior
                self._marca_anterior = (b_depois, t_depois, time.time())
            if antes is None:
                return {"book": False, "tick": False,
                        "qualquer": False, "algum": False}
            b_antes, t_antes, t_antes_s = antes
            if time.time() - t_antes_s < pausa_s:
                return {"book": False, "tick": False,
                        "qualquer": False, "algum": False}
        else:
            b_antes, t_antes = self._marca_fluxos()
            time.sleep(pausa_s)

        def _parou(antes, depois, iam):
            if antes is None:
                return depois is None and time.time() - self.estado.inicio > pausa_s * 2
            return depois == antes

        book_mudo = _parou(b_antes, b_depois, True)
        tick_mudo = _parou(t_antes, t_depois, True)

        return {"book": book_mudo, "tick": tick_mudo,
                "qualquer": book_mudo or tick_mudo,
                "algum": book_mudo and tick_mudo}

    def snapshot_estado(self) -> dict:
        with self.estado.lock:
            snap = self.estado.snapshot
        if self.ponta is not None:
            self.ponta.armar_pendente()
        e = self.sessao.estado()
        micro = (self.estado.micro.leitura().como_dict()
                 if getattr(self.estado, "micro", None) is not None else None)

        arquivo = (self.gravador.estatisticas()
                   if self.gravador is not None else {})
        arquivo["ticks_fora_de_ordem"] = self.ticks_fora_de_ordem

        return montar_estado(
            snap, e, self.sessao.agressao(),
            self.estado.stats(),
            arquivo,
            ciclo_ms=self._ciclo_ms,
            ciclos=self._ciclos,
            ciclo_p50=self._ciclo_percentil(0.50),
            ciclo_p95=self._ciclo_percentil(0.95),
            ciclo_p99=self._ciclo_percentil(0.99),
            watchdog=self.watchdog.stats() if self.watchdog is not None else None,
            volume_agressao=self.sessao.volume_agressao(),
            microestrutura=micro,
            risco=(self.guardiao.decisao if self.guardiao is not None
                   else None),
            vol_por_segundo=self.coletar.vol_agressivo_recente(),
        )

    def _ciclo_percentil(self, q: float) -> float | None:
        with self._lock_ciclos:
            amostras = sorted(self._ciclos_ms)
        if not amostras:
            return None
        idx = min(int(len(amostras) * q), len(amostras) - 1)
        return round(amostras[idx], 2)

    _ciclo_ms: float = 0.0
    _ciclos: int = 0
    ticks_fora_de_ordem: int = 0
    _ciclos_ms: deque[float] = field(default_factory=lambda: deque(maxlen=300))
    _lock_ciclos: threading.Lock = field(default_factory=threading.Lock)
    watchdog: object | None = None
    _marca_anterior: tuple | None = None

    def ciclo(self) -> dict | None:
        ini = time.perf_counter()
        self.coletar.repoe_agressao()

        if self.guardiao is not None:
            try:
                self.guardiao.talvez_avaliar(
                    idade_dado_s=self.idade_dado_s(),
                    tem_indeterminada=self.tem_ordem_indeterminada(),
                    perdas_consecutivas=getattr(
                        self.sessao, "perdas_consecutivas", 0),
                )
            except Exception as e:  # noqa: BLE001
                log.error("[risco] avaliacao falhou: %s", e)

        evento = self.decidir.executar()
        if evento is not None:
            self._arquiva_decisao(evento)
        self._ciclo_ms = (time.perf_counter() - ini) * 1000
        self._ciclos += 1
        with self._lock_ciclos:
            self._ciclos_ms.append(self._ciclo_ms)
        return evento

    def _arquiva_decisao(self, evento: dict) -> None:
        if self.gravador_decisoes is not None:
            self.gravador_decisoes.gravar_evento(evento)

    def arquiva(self) -> None:
        if self.gravador is None:
            return
        for snap in self.coletar.drenar_snapshots():
            self.gravador.gravar_book(snap)
        with self.estado.lock:
            ticks = list(self.estado.ticks)
        for tk in ticks:
            if tk.t_recv_ns <= getattr(self, "_ultimo_tick_arq", -1):
                self.ticks_fora_de_ordem += 1
                continue
            self._ultimo_tick_arq = tk.t_recv_ns
            self.gravador.gravar_tick(tk)
        for a in self.coletar.drenar_agregados(int(time.time()) - 2):
            self.gravador.gravar_agregado(a)

def montar(config: Config, *, com_banco: bool = True,
           com_websocket: bool = True) -> Aplicacao:
    from ..adaptadores.coletor import Coletor
    from ..adaptadores.mt5 import ExecutorMT5, FonteMT5
    from ..adaptadores.postgres import GravadorPostgres, LeitorPostgres
    from ..adaptadores.websocket import PublicadorWS
    from .revisao_intencoes import _revisa_intencoes_pendentes

    estado = EstadoDeMercado(config.simbolo)
    if config.estrategia == "nenhuma":
        from ..estrategias.base import EstrategiaNula  # noqa: PLC0415

        sessao = EstrategiaNula()
    elif config.estrategia == "a9":
        sessao = SessaoA9(config.simbolo, modo="paper",
                          latencia_execucao_ms=100)
    else:
        raise ValueError(
            f"WBL_ESTRATEGIA={config.estrategia!r} desconhecida; "
            f"use 'a9' ou 'nenhuma'")
    coletar = ColetarSnapshot(estado, sessao)
    from ..infra.diario_intencoes import DiarioDeIntencoes

    diario = DiarioDeIntencoes(config.caminho_intencoes)
    decidir = DecidirEntrada(sessao, diario=diario)

    app = Aplicacao(config=config, estado=estado, sessao=sessao,
                    coletar=coletar, decidir=decidir,
                    comandos=TratarComando(sessao))

    app.fonte_book = FonteMT5(config.mt5_host, config.mt5_port, config.simbolo,
                              com_book=True)
    app.fonte_tick = FonteMT5(config.mt5_host, config.mt5_port, config.simbolo,
                              com_book=False)
    app.coletor = Coletor(config.simbolo, fonte_book=app.fonte_book,
                          fonte_tick=app.fonte_tick, coletar=coletar,
                          sessao=sessao)

    from ..aplicacao.guardiao_risco import GuardiaoDeRisco

    executor = ExecutorMT5(app.fonte_tick)
    app.guardiao = GuardiaoDeRisco(
        executor,
        symbol=config.simbolo,
        escopo="nosso",
    )
    app.decidir.risco = app.guardiao

    try:
        sessao.capacidade_execucao = executor.capacidade()
    except Exception as e:  # noqa: BLE001
        log.warning("[wiring] capacidade do executor indisponivel: %s", e)
        sessao.capacidade_execucao = None

    if not com_banco:
        app.ponta = LigarPonta(sessao, app.coletor)
        app.comandos.ponta = app.ponta
        app.provedor_estado = app.snapshot_estado
        return app

    app.decidir.executor = executor

    _revisa_intencoes_pendentes(app)
    gravador = GravadorPostgres(config.simbolo, dsn_url=config.dsn)
    app.gravador = gravador
    app.gravador_decisoes = gravador
    app.leitor = LeitorPostgres(config.dsn)
    from ..adaptadores.historico import LeitorHistorico
    app.comandos.historico = LeitorHistorico(config.dsn)
    app.provedor_estado = app.snapshot_estado

    leitor = app.leitor
    simbolo = config.simbolo
    from ..adaptadores.postgres import CoberturaPostgres
    app.cobertura = CoberturaPostgres(config.dsn)
    app.coletar.cobertura = app.cobertura
    app.ponta = LigarPonta(sessao, app.coletor)
    app.ponta.provedor = lambda: leitor.mids_do_dia(simbolo)
    app.comandos.ponta = app.ponta

    if com_websocket:
        app.publicador = PublicadorWS(app.snapshot_estado, app.tratar_cmd,
                                      host=config.ws_host, porta=config.ws_port)
    return app

__all__ = ["Aplicacao", "montar"]
