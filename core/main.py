"""Entrypoint do core — PID 1 quando roda no container.

    MT5 --RPyC--> ColetarSnapshot --> EstadoDeMercado + SessaoA9
                                            |            |
                                            |            +--> DecidirEntrada --> (real) ordem
                                            +--> Gravador (lote, 0,2 s)   +--> WS :8765

ORDEM DO DESENHO, que é o ponto todo: a estratégia lê a MEMÓRIA, nunca o banco.
O banco é escrito depois, em lote; se ele cair, o sinal continua.

ESTE ARQUIVO SÓ ORQUESTRA. A montagem dos objetos está em
`winbookcore/infra/wiring.py` e a regra em `winbookcore/aplicacao/`.

SHUTDOWN
    SIGTERM/SIGINT -> para o WS, para o coletor (join), faz drain do gravador e
    sai com 0. PID 1 ignorando SIGTERM faz `docker stop` esperar até matar na
    marra, e a última sessão fica sem drain no banco.
"""
from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys

# O pacote vive em `core/python/winbookcore`. No container o PYTHONPATH já
# aponta para /app/python, mas rodar da raiz (`python main.py`) sem essa
# variável precisa funcionar também — sem isso é ModuleNotFoundError.
_AQUI = os.path.dirname(os.path.abspath(__file__))
_PY = os.path.join(_AQUI, "python")
if _PY not in sys.path:
    sys.path.insert(0, _PY)

from winbookcore.infra.config import Config  # noqa: E402
from winbookcore.infra.wiring import montar  # noqa: E402

log = logging.getLogger("core")

PASSO_S = float(os.getenv("WBL_PASSO_S", "0.1"))


def configura_log(nivel: str):
    logging.basicConfig(
        level=getattr(logging, nivel, logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)-16s %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,   # flush garantido no shutdown
        force=True)


class Core:
    """Orquestra o ciclo. A lógica está nas camadas; aqui é só o ritmo."""

    def __init__(self, config: Config):
        self.config = config
        self.app = montar(config)
        self.coletor = None
        self.parando = False
        self.n_eventos = 0
        self.ultimo_evento = None

    @property
    def estado(self):
        return self.app.estado

    async def rodar(self):
        app = self.app

        # aquecimento: SELECT único, fora do loop de decisão
        if app.leitor is not None:
            mids = await asyncio.to_thread(app.leitor.mids_do_dia,
                                           self.config.simbolo)
            if mids:
                n = app.sessao.aquecer(mids)
                log.info("aquecido com %d mids do dia", n)

        if app.gravador is not None:
            app.gravador.iniciar()

        # coletor: uma thread para book, outra para tick (RPyC serializa)
        from winbookcore.compat.coletor import Coletor
        self.coletor = Coletor(self.config.simbolo,
                               fonte_book=app.fonte_book,
                               fonte_tick=app.fonte_tick,
                               coletar=app.coletar, sessao=app.sessao)
        await asyncio.to_thread(self.coletor.prepara)
        self.coletor.iniciar()

        if app.publicador is not None:
            await app.publicador.iniciar_async()

        log.info("core ativo: %s | estrategia em paper (ligar pelo app)",
                 self.config.simbolo)
        ult_arquivo = ult_log = 0.0
        while not self.parando:
            await asyncio.sleep(self.config.passo_s)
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
        if app.publicador is not None:
            await app.publicador.parar_async()
        if self.coletor is not None:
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
        except NotImplementedError:  # Windows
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
