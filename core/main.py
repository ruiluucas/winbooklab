"""Entrypoint do core — PID 1 quando roda no container.

    MT5 --RPyC--> ColetarSnapshot --> EstadoDeMercado + SessaoA9
                                            |            |
                                            |            +--> DecidirEntrada --> (real) ordem
                                            +--> Gravador (lote, 0,2 s)   +--> WS :8765

ORDEM DO DESENHO, que é o ponto todo: a estratégia lê a MEMÓRIA, nunca o banco.
O banco é escrito depois, em lote; se ele cair, o sinal continua.

ESTE ARQUIVO SÓ ORQUESTRA. A montagem dos objetos está em
`winbookcore/infra/wiring.py` e a regra em `winbookcore/aplicacao/`.

LIGAR A PONTA NO BOOT
    O app tem UM controle de operação (ligar/parar = abrir/fechar a leitura
    do MT5). Quando o core sobe sozinho — `docker compose up` e o app ainda
    não abriu — este laço liga a mesma coisa `a sistema`, esperando o MT5
    responder. A partir daí o app só precisa do botão para desligar e
    religar; `parar` vindo do app não é desfeito por este laço.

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
import time

# O pacote vive em `core/python/winbookcore`. No container o PYTHONPATH já
# aponta para /app/python, mas rodar da raiz (`python main.py`) sem essa
# variável precisa funcionar também — sem isso é ModuleNotFoundError.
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
# Depois de N tentativas de ligar seguidas sem sucesso, o laço espaça as
# tentativas em `CHECAGEM_LEITURA_S` (o MESMO intervalo do vigia, para um
# teste não depender de adivinhar dois números).
TENTATIVAS_SEM_ESPERA = 10
# ESPERA LONGA QUANDO O DADO PARA (mercado fechado, terminal sem feed).
#
# MEDIDO em 19/11 com o mercado fechado às 18:25: o vigia fechava a leitura,
# chamava `pedir_reabrir()` e o laço religava em ~1 s; 2 s depois fechava de
# novo. 18 ciclos por minuto, cada um abrindo conexão RPyC com o MT5 — ~19 mil
# conexões inúteis até a abertura do dia seguinte.
#
# A distinção que faltava: reabrir RÁPIDO faz sentido quando a ponte caiu (o
# operador pode ter subido o MT5 agora); quando o dado para com a ponte NO AR,
# o caso provável é mercado fechado — e aí tentar de novo em 1 s não muda nada.
# 60 s é curto o bastante para o dado voltar sozinho na abertura e longo o
# bastante para não inundar o MT5.
ESPERA_SEM_DADO_S = float(os.getenv("WBL_ESPERA_SEM_DADO_S", "60.0"))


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
        self._ponta_tentada = None
        self._proxima_checagem = 0.0
        self._tentativas_rapidas = 0

    @property
    def estado(self):
        return self.app.estado

    async def _com_heartbeat(self, fn, *args):
        """Roda `fn` (bloqueante) fora do loop, avisando no log a cada 2 s.

        `asyncio.to_thread` não tem como cancelar: quando o RPyC trava, o
        `await` não volta. O aviso distingue "o MT5 não respondeu" de "o core
        inteiro travou" — que seriam o mesmo sintoma (tela parada) no log.
        """
        fut = asyncio.ensure_future(asyncio.to_thread(fn, *args))
        t0 = time.time()
        while True:
            try:
                return await asyncio.wait_for(asyncio.shield(fut), 2.0)
            except asyncio.TimeoutError:
                log.info("%s ainda rodando há %.0f s (a ponte não respondeu)",
                         getattr(fn, "__name__", fn), time.time() - t0)

    def _liga_ponta_a_sistema(self) -> None:
        """Tenta ligar a ponta uma vez; registra o motivo quando falha.

        Chamado do laço, com intervalo. Não roda em paralelo com outra troca
        de estado: `abrir()` recusa enquanto `ponte` for "ligando", e o laço
        é o único que chama por este caminho.
        """
        ponta = self.app.ponta
        if ponta is None:
            return
        s = self.app.sessao
        if s.ponte != "desligada" or ponta.tem_pedido():
            return              # ligada/ligando, ou o operador já pediu
        # Modo do boot: `real` só com as duas travas. Sem CONFIRMACAO_REAL a
        # sessão recusaria e a ponta ficaria ligada sem regra — então o pedido
        # já sai em paper quando falta a capacidade.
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
            self._ponta_tentada = None        # ligou: não tenta de novo
            log.info("ponta ligada a sistema em %s: %s", modo, r.get("msg"))
        else:
            if r.get("msg") != self._ponta_tentada:   # loga só quando muda
                self._ponta_tentada = r.get("msg")
                log.warning("ponta nao ligou: %s (tenta de novo)", r.get("msg"))

    async def rodar(self):
        app = self.app

        if app.gravador is not None:
            app.gravador.iniciar()

        # A ponta (conexões + as duas threads) é ligada pelo laço, como o
        # botão do app faria. Até ela subir, a sessão já pode ter histórico.
        self.coletor = app.coletor
        await asyncio.to_thread(self._liga_ponta_a_sistema)

        if app.publicador is not None:
            await app.publicador.iniciar_async()

        log.info("core ativo: %s | ponta liga a sistema; app pode desligar",
                 self.config.simbolo)
        ult_arquivo = ult_log = 0.0
        # O vigia só confere `CHECAGEM_LEITURA_S` depois do boot: a primeira
        # verificação logo no início viraria uma pausa de 2 s no primeiro passo.
        self._proxima_checagem = time.time() + CHECAGEM_LEITURA_S
        while not self.parando:
            await asyncio.sleep(self.config.passo_s)
            app = self.app          # o mesmo objeto; o `app` local vira cópia fácil
            s = app.sessao
            # `ligando` = outro thread está falando com o MT5 (comando do app
            # ou esta ligação a sistema). LIGAR encurta isto; este laço não
            # enfileira uma segunda tentativa atrás dele.
            if s.ponte == "desligada":
                self._tentativas_rapidas += 1
                if self._tentativas_rapidas > TENTATIVAS_SEM_ESPERA:
                    # A ponte não responde: tentar a cada 100 ms só faz fila de
                    # `Connection refused` no log. Espera um ciclo de vigia —
                    # o usuário sobe o MT5 em segundos, não em milissegundos.
                    self._tentativas_rapidas = 0
                    await asyncio.sleep(CHECAGEM_LEITURA_S)
                # Pedido do operador (clicou em ligar e o MT5 não respondeu)
                # tem prioridade: ele mesmo fez a primeira tentativa.
                reab = (await self._com_heartbeat(app.ponta.religar_pendente)
                        if app.ponta is not None else None)
                if reab is not None:
                    log.info("religando a pedido do operador: %s", reab.get("msg"))
                    continue
                if app.ponta is not None and app.ponta.tem_pedido():
                    continue        # pedido pendente: não é o boot quem religa
                # Religação automática: só no boot, e só enquanto ela ainda
                # não deu certo. Depois disso, ligar é do operador (ou do
                # vigia, que deixa pedido em `pedir_reabrir`).
                if (self._ponta_tentada is None
                        and self._tentativas_rapidas <= TENTATIVAS_SEM_ESPERA):
                    self._liga_ponta_a_sistema()
                continue
            pendente = app.ponta.armar_pendente() if app.ponta is not None else None
            if pendente is not None:
                log.info("autorizacao aplicada: %s", pendente.get("msg"))
            if time.time() >= self._proxima_checagem:
                self._proxima_checagem = time.time() + CHECAGEM_LEITURA_S
                if await asyncio.to_thread(app.leitura_muda):
                    # O terminal caiu OU o mercado fechou: fechar é honesto —
                    # melhor o painel dizer "sem dado há X" do que mostrar preço
                    # velho como se estivesse lendo.
                    log.warning("ponta sem dado: fechando a leitura")
                    await asyncio.to_thread(app.ponta.fechar, False)
                    # O fechamento foi do VIGIA, não do operador: o botão
                    # continua "ligado" e a ponta volta quando o dado voltar.
                    app.ponta.pedir_reabrir()
                    # ESPERA LONGA ANTES DE TENTAR DE NOVO. Sem isto o laço
                    # religava em ~1 s e o vigia fechava de novo em 2 s: 18
                    # ciclos/min, cada um abrindo conexão RPyC (medido 19/11 com
                    # o mercado fechado). `pedir_reabrir` continua valendo — o
                    # pedido do operador fica pendente e é atendido no próximo
                    # passo —, mas o CICLO do vigia passa a ter este espaçamento.
                    self._proxima_checagem = time.time() + ESPERA_SEM_DADO_S
                    await asyncio.sleep(ESPERA_SEM_DADO_S * 0.1)
                    continue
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
