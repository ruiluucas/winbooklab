from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import time

_AQUI = os.path.dirname(os.path.abspath(__file__))
_PY = os.path.join(_AQUI, "python")
if _PY not in sys.path:
    sys.path.insert(0, _PY)

from winbookcore.dominio.parametros import CONFIRMACAO_REAL  # noqa: E402
from winbookcore.infra.config import Config  # noqa: E402
from winbookcore.infra.wiring import montar  # noqa: E402

log = logging.getLogger("core")

PASSO_S = float(os.getenv("WBL_PASSO_S", "0.1"))
CHECAGEM_LEITURA_S = float(os.getenv("WBL_CHECAGEM_LEITURA_S", "2.0"))
TENTATIVAS_SEM_ESPERA = 10

REABERTURAS_ATE_DESISTIR = 8
ESPERA_SEM_DADO_TETO_S = 320.0
P999_INTERVALO_TICK_S = 0.481
ESPERA_SEM_DADO_S = float(os.getenv(
    "WBL_ESPERA_SEM_DADO_S", str(max(10.0, 20 * P999_INTERVALO_TICK_S))))

def configura_log(nivel: str):
    logging.basicConfig(
        level=getattr(logging, nivel, logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)-16s %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
        force=True)

class CicloSemDado:

    def __init__(self, inicial_s: float | None = None,
                 teto_s: float | None = None,
                 ate_desistir: int | None = None):
        self._inicial = (ESPERA_SEM_DADO_S if inicial_s is None else inicial_s)
        self._teto = (ESPERA_SEM_DADO_TETO_S if teto_s is None else teto_s)
        self._ate = (REABERTURAS_ATE_DESISTIR if ate_desistir is None
                     else ate_desistir)
        self._falhas = 0

    def espera_inicial_s(self) -> float:
        return self._inicial

    def espera_teto_s(self) -> float:
        return self._teto

    def espera_atual_s(self) -> float:
        if self._falhas <= 0:
            return self._inicial
        return min(self._inicial * (2 ** (self._falhas - 1)), self._teto)

    def deve_reabrir(self) -> bool:
        return self._falhas < self._ate

    def falhas(self) -> int:
        return self._falhas

    def registra_falha(self) -> float:
        self._falhas += 1
        return self.espera_atual_s()

    def registra_sucesso(self) -> None:
        self._falhas = 0

class Core:

    def __init__(self, config: Config):
        self.config = config
        self.app = montar(config)
        self.coletor = None
        self.watchdog = None
        self.parando = False
        self.n_eventos = 0
        self.ultimo_evento = None
        self._ponta_tentada = None
        self._proxima_checagem = 0.0
        self._tentativas_rapidas = 0
        self.ciclo_sem_dado = CicloSemDado()

    @property
    def estado(self):
        return self.app.estado

    async def _com_heartbeat(self, fn, *args):
        fut = asyncio.ensure_future(asyncio.to_thread(fn, *args))
        t0 = time.time()
        while True:
            try:
                return await asyncio.wait_for(asyncio.shield(fut), 2.0)
            except asyncio.TimeoutError:
                log.info("%s ainda rodando há %.0f s (a ponte não respondeu)",
                         getattr(fn, "__name__", fn), time.time() - t0)

    def _liga_ponta_a_sistema(self) -> None:
        ponta = self.app.ponta
        if ponta is None:
            return
        s = self.app.sessao
        if s.ponte != "desligada" or ponta.tem_pedido():
            return
        modo = self.config.boot_modo
        confirmacao = None
        if modo == "real":
            if self.config.allow_trading:
                confirmacao = CONFIRMACAO_REAL
            else:
                log.warning("WBL_BOOT_MODO=real sem MT5_ALLOW_TRADING=1: "
                            "ligando em paper")
                modo = "paper"
        r = ponta.abrir(modo, confirmacao)
        if r.get("ok"):
            self._ponta_tentada = None
            log.info("ponta ligada a sistema em %s: %s", modo, r.get("msg"))
        else:
            if r.get("msg") != self._ponta_tentada:
                self._ponta_tentada = r.get("msg")
                log.warning("ponta nao ligou: %s (tenta de novo)", r.get("msg"))

    def _ao_travar(self, atraso_s: float) -> None:
        log.error("LACO TRAVADO: %.1f s sem batimento. Processo vivo; "
                  "sem auto-restart (modo real exige decisao humana).",
                  atraso_s)
        try:
            self.app.ultimo_travamento_s = atraso_s
        except Exception:  # noqa: BLE001 — vigia nunca derruba o vigiado
            pass

    async def rodar(self):
        app = self.app

        if app.gravador is not None:
            app.gravador.iniciar()

        self.coletor = app.coletor
        await asyncio.to_thread(self._liga_ponta_a_sistema)

        if app.publicador is not None:
            await app.publicador.iniciar_async()

        from winbookcore.infra.watchdog import LIMITE_PADRAO_S, Watchdog
        self.watchdog = Watchdog(
            limite_s=float(os.getenv("WBL_WATCHDOG_S",
                                     str(LIMITE_PADRAO_S))),
            ao_travar=self._ao_travar).iniciar()
        app.watchdog = self.watchdog

        log.info("core ativo: %s | ponta liga a sistema; app pode desligar",
                 self.config.simbolo)
        ult_arquivo = ult_log = 0.0
        self._proxima_checagem = time.time() + CHECAGEM_LEITURA_S
        while not self.parando:
            await asyncio.sleep(self.config.passo_s)
            if self.watchdog is not None:
                self.watchdog.bater()
            app = self.app
            s = app.sessao
            if s.ponte == "desligada":
                reab = (await self._com_heartbeat(app.ponta.religar_pendente)
                        if app.ponta is not None else None)
                if reab is not None:
                    log.info("religando a pedido do operador: %s", reab.get("msg"))
                    await asyncio.sleep(CHECAGEM_LEITURA_S)
                    continue
                if app.ponta is not None and app.ponta.tem_pedido():
                    continue
                if app.ponta is not None and app.ponta.parado_manual():
                    await asyncio.sleep(CHECAGEM_LEITURA_S)
                    continue
                self._liga_ponta_a_sistema()
                await asyncio.sleep(CHECAGEM_LEITURA_S)
                continue
            pendente = app.ponta.armar_pendente() if app.ponta is not None else None
            if pendente is not None:
                log.info("autorizacao aplicada: %s", pendente.get("msg"))
            if time.time() >= self._proxima_checagem:
                self._proxima_checagem = time.time() + CHECAGEM_LEITURA_S
                muda = await asyncio.to_thread(app.leitura_muda, 0)
                if muda["algum"]:
                    espera = self.ciclo_sem_dado.registra_falha()
                    if not self.ciclo_sem_dado.deve_reabrir():
                        log.error(
                            "feed mudo há %d tentativas: PARO de reabrir a ponta. "
                            "Leio o feed existente; dado novo reseta. "
                            "Próxima tentativa em %.0f s.",
                            REABERTURAS_ATE_DESISTIR, espera)
                        self._proxima_checagem = time.time() + espera
                        await asyncio.sleep(min(espera, 1.0))
                        continue
                    log.warning(
                        "ponta sem dado: book e tick parados, fechando "
                        "(tentativa %d/%d, próxima em %.0f s)",
                        self.ciclo_sem_dado.falhas(),
                        REABERTURAS_ATE_DESISTIR, espera)
                    await asyncio.to_thread(app.ponta.fechar, False)
                    app.ponta.pedir_reabrir_vigia()
                    self._proxima_checagem = time.time() + espera
                    await asyncio.sleep(min(espera * 0.1, 1.0))
                    continue
                if self.ciclo_sem_dado.falhas():
                    log.info("feed voltou após %d tentativa(s) sem dado: "
                             "backoff zerado",
                             self.ciclo_sem_dado.falhas())
                    self.ciclo_sem_dado.registra_sucesso()
                if muda["qualquer"]:
                    qual = "book" if muda["book"] else "tick"
                    log.warning("fluxo degradado: %s parado, o outro segue", qual)
                    app.estado.registra_degradado(qual)
                    try:
                        await asyncio.to_thread(app.ponta.reassinar, qual)
                    except Exception:  # noqa: BLE001 — reassinar é best-effort
                        log.exception("reassinar %s falhou", qual)
                    continue
            if app.guardiao is not None:
                try:
                    app.guardiao.talvez_avaliar(
                        idade_dado_s=app.idade_dado_s(),
                        tem_indeterminada=app.tem_ordem_indeterminada(),
                        perdas_consecutivas=getattr(
                            s, "perdas_consecutivas", 0),
                    )
                except Exception:  # noqa: BLE001
                    log.exception("avaliacao de risco falhou")

            if self.estado.n_snap == 0:
                continue
            ev = app.ciclo()
            if ev is not None:
                self.n_eventos += 1
                self.ultimo_evento = ev
                log.info("EVENTO %s %s pnl=%s motivo=%s", ev.get("evento"),
                         ev.get("direcao"), ev.get("pnl"), ev.get("motivo"))
            agora = asyncio.get_running_loop().time()
            if agora - ult_arquivo >= 0.2:
                app.arquiva()
                ult_arquivo = agora
            if agora - ult_log >= 30:
                ult_log = agora
                st = self.estado.stats()
                snap = self.estado.snapshot
                log.info("snap=%d tick=%d mid=%.1f lat=%sms p95=%sms ciclo=%.2fms",
                         st["n_snap"], st["n_tick"], snap.mid if snap else 0,
                         st["lat_med"], st["lat_p95"], app._ciclo_ms)

    async def encerrar(self):
        if self.parando:
            return
        self.parando = True
        log.info("encerrando...")
        app = self.app
        if self.watchdog is not None:
            self.watchdog.parar()
            self.watchdog = None
            app.watchdog = None
        if app.publicador is not None:
            await app.publicador.parar_async()
        if app.ponta is not None:
            await asyncio.to_thread(app.ponta.fechar, False)
        elif self.coletor is not None:
            await asyncio.to_thread(self.coletor.parar)
        app.arquiva()
        if app.gravador is not None:
            await asyncio.to_thread(app.gravador.parar)
        resumo = app.gravador.estatisticas() if app.gravador is not None else {}
        log.info("resumo: snap=%d tick=%d eventos=%d gravados=%s",
                 self.estado.n_snap, self.estado.n_tick, self.n_eventos,
                 resumo.get("gravados"))

async def amain(config: Config):
    core = Core(config)
    loop = asyncio.get_running_loop()
    parada = asyncio.Event()

    def pede_parada(sig):
        log.info("sinal %s recebido", sig)
        parada.set()

    for s in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(s, pede_parada, s)
        except NotImplementedError:
            signal.signal(s, lambda *_: parada.set())

    tarefa = asyncio.create_task(core.rodar(), name="core")
    espera_parada = asyncio.create_task(parada.wait(), name="sinal")
    feito, _ = await asyncio.wait({tarefa, espera_parada},
                                  return_when=asyncio.FIRST_COMPLETED)
    espera_parada.cancel()
    falhou = False
    if tarefa in feito:
        exc = tarefa.exception()
        if exc:
            log.error("core caiu: %s", exc, exc_info=exc)
            falhou = True
    await core.encerrar()
    return 1 if falhou else 0

def main() -> int:
    config = Config.do_ambiente()
    configura_log(config.log_level)
    log.info("core iniciando: simb=%s MT5_HOST=%s MT5_PORT=%s pid=%d",
             config.simbolo, config.mt5_host, config.mt5_port, os.getpid())
    codigo = 0
    try:
        codigo = asyncio.run(amain(config))
    except KeyboardInterrupt:
        log.info("interrompido pelo teclado")
    finally:
        logging.shutdown()
    return codigo

if __name__ == "__main__":
    sys.exit(main())
