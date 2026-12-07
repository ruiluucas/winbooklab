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

# BACKOFF DE REABERTURA (07/12/2026 — medido: 187 reaberturas em 40 min)
#
#   Com o MT5 vivo mas MUDO (`ponte ok`, book e tick parados) o laço fechava e
#   reabria a ponta a cada 10 s, para sempre. Medido: p50 = 10 s entre
#   fechamentos, 187 vezes em 2.443 s (4,61/min; 6/min no regime estável).
#
#   Cada ciclo abre DUAS conexões RPyC. O histórico desse mesmo módulo
#   (`coletor.py:147-158`) registra que reconexão em rajada levou o
#   `mt5server.exe` a 2.300 ms por chamada e a coleta a ZERO (+107 fds/s,
#   1.374 conexões ESTAB). Insistir contra um feed mudo pode transformar
#   "MT5 mudo" em "MT5 recusa".
#
#   O backoff interno (`_trata_falha`) NÃO pega isto: ele só dispara quando a
#   fonte LEVANTA erro. Aqui a ponte responde `ok` — é o mesmo erro do P1,
#   noutra camada: confundir "respondeu" com "entregou".
#
#   Os três números abaixo existem para isso. Antes, `TENTATIVAS_SEM_ESPERA`
#   era documentado e não lido por ninguém, e `_tentativas_rapidas` era
#   inicializado e nunca incrementado.
REABERTURAS_ATE_DESISTIR = 8      # 8 degraus: 10,20,40,80,160,320,320,320 s
ESPERA_SEM_DADO_TETO_S = 320.0    # ~5,3 min entre tentativas no pior caso
# p99,9 do intervalo entre ticks observado NO PREGÃO (10h-17h), medido em
# 20/11 sobre os 4 dias gravados: 0,481 s (p99 = 0,219 s; p99,99 = 2,50 s).
# Constante escrita aqui, e não consultada do banco a cada boot: o coletor não
# deve depender de um SELECT para saber quanto esperar, e o número precisa ser
# versionável. Quando os dados novos derem um p99,9 diferente, este valor e
# este comentário são atualizados juntos.
P999_INTERVALO_TICK_S = 0.481
# ESPERA LONGA QUANDO O DADO PARA (mercado fechado, terminal sem feed).
#
# DERIVADO DA DISTRIBUIÇÃO EMPÍRICA, NÃO ESCOLHIDO.
#    Medido em 20/11 sobre os 4 dias gravados, dentro do pregão (10h-17h):
#        p99     = 0,219 s
#        p99,9   = 0,481 s   <-- base
#        p99,99  = 2,500 s
#    O timeout é 20x o p99,9 (10 s) e nunca menos que `CHECAGEM_LEITURA_S`.
#    Com 10 s, um silêncio de 0,5 s — que ocorre ~1 vez em 1000 ticks — NÃO
#    dispara fechamento; só dispara o que está 20x acima do pior intervalo
#    normal, que é falha de feed de verdade.
#
# POR QUE O PISO E NÃO UM VALOR FIXO
#    O p99,9 anterior era 0,52 s e o timeout antigo era 60 s — 115x o p99,9.
#    Isso mascarava falhas reais: um feed morto levava 1 min para ser
#    percebido, e nesse minuto o painel mostrava preço velho. 60 s também não
#    tinha justificativa: era o primeiro número redondo que funcionou.
#
# POR QUE NÃO 300 s
#    Seria 576x o p99,9. O botão continuaria "ligado" com dado de 5 min atrás.
ESPERA_SEM_DADO_S = float(os.getenv(
    "WBL_ESPERA_SEM_DADO_S", str(max(10.0, 20 * P999_INTERVALO_TICK_S))))


def configura_log(nivel: str):
    logging.basicConfig(
        level=getattr(logging, nivel, logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)-16s %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,   # flush garantido no shutdown
        force=True)


class CicloSemDado:
    """Backoff do ciclo fechar/reabrir quando o feed para (07/12/2026).

    Separado do `Core` para poder ser testado sem asyncio, sem ponte e sem
    banco: a política é aritmética pura, e é ela que estava errada.

    O PROBLEMA QUE RESOLVE
        Com o MT5 vivo mas MUDO (`ponte ok`, book e tick parados), o laço
        fechava e reabria a ponta a cada 10 s, INDEFINIDAMENTE. Medido:
        187 fechamentos em 2.443 s. Cada ciclo abre duas conexões RPyC contra
        o `mt5server.exe` — o mesmo padrão de carga que `coletor.py:147-158`
        registra ter levado o servidor a 2.300 ms/chamada e a coleta a zero.

        O backoff interno (`_trata_falha`) não pega: ele reage a EXCEÇÃO.
        Aqui a ponte responde `ok`; o silêncio é do dado.

    AS TRÊS REGRAS
        1. A espera cresce a cada falha: 10, 20, 40, … até o teto.
        2. Depois de `REABERTURAS_ATE_DESISTIR`, PARA de reabrir — mas só até
           chegar dado novo. Desistir de vez seria pior: o furo viraria
           permanente em vez de atrasado.
        3. Qualquer leitura COM dado zera. Sem isso a correção vira latch e um
           silêncio de manhã deixaria o sistema em espera máxima à tarde.
    """

    def __init__(self, inicial_s: float | None = None,
                 teto_s: float | None = None,
                 ate_desistir: int | None = None):
        self._inicial = (ESPERA_SEM_DADO_S if inicial_s is None else inicial_s)
        self._teto = (ESPERA_SEM_DADO_TETO_S if teto_s is None else teto_s)
        self._ate = (REABERTURAS_ATE_DESISTIR if ate_desistir is None
                     else ate_desistir)
        self._falhas = 0

    # ---- leitura de estado (o laço consulta estas) --------------------
    def espera_inicial_s(self) -> float:
        return self._inicial

    def espera_teto_s(self) -> float:
        return self._teto

    def espera_atual_s(self) -> float:
        """Quanto esperar AGORA. Cresce a cada falha, satura no teto."""
        if self._falhas <= 0:
            return self._inicial
        return min(self._inicial * (2 ** (self._falhas - 1)), self._teto)

    def deve_reabrir(self) -> bool:
        """Ainda vale a pena fechar e reabrir a ponta?"""
        return self._falhas < self._ate

    def falhas(self) -> int:
        """Quantos ciclos sem dado seguidos (para o log)."""
        return self._falhas

    # ---- transições ---------------------------------------------------
    def registra_falha(self) -> float:
        """Um ciclo sem dado. Devolve quanto esperar até o próximo."""
        self._falhas += 1
        return self.espera_atual_s()

    def registra_sucesso(self) -> None:
        """Chegou dado. Volta ao primeiro degrau — não é latch."""
        self._falhas = 0


class Core:
    """Orquestra o ciclo. A lógica está nas camadas; aqui é só o ritmo."""

    def __init__(self, config: Config):
        self.config = config
        self.app = montar(config)
        self.coletor = None
        #: Vigia o laço por batimento, de outra thread. None até `rodar()`.
        self.watchdog = None
        self.parando = False
        self.n_eventos = 0
        self.ultimo_evento = None
        self._ponta_tentada = None
        self._proxima_checagem = 0.0
        self._tentativas_rapidas = 0
        #: Backoff do ciclo fechar/reabrir quando o feed fica mudo (07/12/2026).
        self.ciclo_sem_dado = CicloSemDado()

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

    def _ao_travar(self, atraso_s: float) -> None:
        """Chamado pelo watchdog quando o laço fica sem bater.

        NÃO mata o processo e NÃO reinicia nada. No modo `real` um restart
        cego pode reabrir posição ou perder o fio de uma ordem em voo —
        trocar um travamento por uma ação cega de dinheiro é pior. O que
        este callback faz é deixar o travamento AUDITÁVEL: log de erro com
        o tempo exato, e o estado visível no contrato do app.
        """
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

        # A ponta (conexões + as duas threads) é ligada pelo laço, como o
        # botão do app faria. Até ela subir, a sessão já pode ter histórico.
        self.coletor = app.coletor
        await asyncio.to_thread(self._liga_ponta_a_sistema)

        if app.publicador is not None:
            await app.publicador.iniciar_async()

        # WATCHDOG (02/12/2026, arquitetura): vigia o laço DE FORA.
        #   A detecção de fluxo parado (`leitura_muda`) roda dentro deste
        #   laço, a cada 2 s — cobre "a ponte parou e o laço gira". Não cobre
        #   "o laço parou": aí a detecção morre junto, o painel congela no
        #   último frame e parece mercado parado.
        #   O callback NÃO mata o processo: no modo `real`, restart cego é
        #   pior que travamento. Registra e deixa o operador decidir.
        from winbookcore.infra.watchdog import LIMITE_PADRAO_S, Watchdog
        # DEFAULT VEM DA CONSTANTE (03/12/2026 — env var escondia o valor)
        #   Estava `os.getenv("WBL_WATCHDOG_S", "15")` — literal fixo. Mudar
        #   `LIMITE_PADRAO_S` em `watchdog.py` não tinha efeito nenhum: o log
        #   continuava "limite 15.0" e o watchdog disparava em TODA queda.
        #   Custou três rodadas de teste de fogo para descobrir que a
        #   constante não era quem decidia.
        #
        #   Agora o default é a constante, e a env var só sobrepõe se o
        #   operador quiser.
        self.watchdog = Watchdog(
            limite_s=float(os.getenv("WBL_WATCHDOG_S",
                                     str(LIMITE_PADRAO_S))),
            ao_travar=self._ao_travar).iniciar()
        app.watchdog = self.watchdog

        log.info("core ativo: %s | ponta liga a sistema; app pode desligar",
                 self.config.simbolo)
        ult_arquivo = ult_log = 0.0
        # O vigia só confere `CHECAGEM_LEITURA_S` depois do boot: a primeira
        # verificação logo no início viraria uma pausa de 2 s no primeiro passo.
        self._proxima_checagem = time.time() + CHECAGEM_LEITURA_S
        while not self.parando:
            await asyncio.sleep(self.config.passo_s)
            # BATIMENTO NO TOPO DA VOLTA (02/12/2026)
            #   O que este watchdog vigia é "o laço está girando", não "há
            #   dado chegando". Posto lá embaixo, depois do `continue` de
            #   `n_snap == 0`, o laço podia girar por 94 s esperando o
            #   primeiro snapshot e ainda assim o vigia lia 2,1 s de atraso
            #   — diagnóstico errado da própria saúde.
            #   Aqui é sinal de vida puro e barato (um float + um lock).
            if self.watchdog is not None:
                self.watchdog.bater()
            app = self.app          # o mesmo objeto; o `app` local vira cópia fácil
            s = app.sessao
            # `ligando` = outro thread está falando com o MT5 (comando do app
            # ou esta ligação a sistema). LIGAR encurta isto; este laço não
            # enfileira uma segunda tentativa atrás dele.
            if s.ponte == "desligada":
                # RELIGAÇÃO CONTÍNUA, não só no boot.
                #
                # Antes: `if self._ponta_tentada is None` — a religação
                # automática acontecia UMA vez, no boot. Se a ponte (MT5/Wine)
                # ainda não estivesse de pé naquele instante, o core ficava
                # 12 h com `n_tick=0` e a única forma de voltar era alguém
                # clicar no app. Medido em 25/11: uptime 43.280 s, zero
                # tentativas, `ponta=None`, coleta parada a manhã inteira.
                #
                # Agora: enquanto a ponte estiver fora, tenta de novo a cada
                # `CHECAGEM_LEITURA_S`, para sempre. O log só escreve quando a
                # mensagem muda (`_ponta_tentada`), então não vira spam.
                reab = (await self._com_heartbeat(app.ponta.religar_pendente)
                        if app.ponta is not None else None)
                if reab is not None:
                    log.info("religando a pedido do operador: %s", reab.get("msg"))
                    # NÃO VOLTAR NA HORA (03/12/2026 — 3 religações em 3 s)
                    #   `continue` sem espera devolvia o laço ao topo em
                    #   microssegundos. Se `s.ponte` ainda não fosse
                    #   "ligada" na checagem seguinte — e logo depois de
                    #   `_abrir()` ela pode estar em "ligando" — a chamada
                    #   se repetia. Medido no log:
                    #
                    #     13:25:49 coletor ativo + religando
                    #     13:25:52 coletor ativo + religando
                    #
                    #   Duas aberturas do coletor para um evento só. Cada
                    #   uma refaz as threads e a assinatura do book numa
                    #   ponte que está saindo de uma queda.
                    #
                    #   Esperar `CHECAGEM_LEITURA_S` dá tempo de o estado
                    #   assentar; se a religação falhou, a penalidade é o
                    #   mesmo intervalo de antes.
                    await asyncio.sleep(CHECAGEM_LEITURA_S)
                    continue
                if app.ponta is not None and app.ponta.tem_pedido():
                    continue        # pedido pendente: não é o laço quem religa
                # PARADA MANUAL: o operador clicou em PARAR no app. Religar
                # aqui desfaria a decisão dele em 2 s.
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
                # `pausa_s=0`: NÃO dormir. `leitura_muda` comparava dois
                # instantes dormindo 2 s dentro da thread; com checagem a
                # cada 2 s, o laço gastava 2 s esperando a cada 2 s.
                # Medido em 02/12: 24 voltas em 12 s em vez de 119, e o maior
                # intervalo entre voltas era 2,10 s — o próprio watchdog
                # apontou. Em modo 0 ele compara com a amostra da checagem
                # anterior, que o laço já coletou de graça.
                muda = await asyncio.to_thread(app.leitura_muda, 0)
                # `muda` é dict: {"book","tick","qualquer","algum"}.
                # Antes era um bool olhando só o BOOK — e um book mudo
                # fechava a ponta inteira, matando a fita que funcionava.
                if muda["algum"]:
                    # os DOIS pararam (ou o terminal caiu): fechar é honesto —
                    # melhor o painel dizer "sem dado há X" do que mostrar
                    # preço velho como se estivesse lendo.
                    espera = self.ciclo_sem_dado.registra_falha()
                    if not self.ciclo_sem_dado.deve_reabrir():
                        # BACKOFF ESGOTADO (07/12/2026 — 187 reaberturas em 40 min)
                        #   Insistir em reabrir um feed MUDO abre duas conexões
                        #   RPyC a cada ciclo contra o mt5server.exe — o mesmo
                        #   padrão de carga que já o derrubou (coletor.py:147).
                        #   Passado o teto, para de fechar/reabrir e só relê o
                        #   feed existente; o dado que voltar reseta o ciclo.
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
                    # recuperação AUTOMÁTICA: canal separado do operador
                    app.ponta.pedir_reabrir_vigia()
                    self._proxima_checagem = time.time() + espera
                    await asyncio.sleep(min(espera * 0.1, 1.0))
                    continue
                # CHEGOU DADO: zera o backoff (07/12/2026)
                #   Sem isto a correção viraria latch: um silêncio de manhã
                #   deixaria o sistema em espera máxima pelo resto do pregão,
                #   trocando um defeito (reabrir demais) por outro (reagir de
                #   menos). O reset é o que torna a escalada segura.
                if self.ciclo_sem_dado.falhas():
                    log.info("feed voltou após %d tentativa(s) sem dado: "
                             "backoff zerado",
                             self.ciclo_sem_dado.falhas())
                    self.ciclo_sem_dado.registra_sucesso()
                if muda["qualquer"]:
                    # UM fluxo parou, o outro continua. NÃO fechar: fechar
                    # mataria o que está bom. Marca o degradado e tenta
                    # reassinar só o lado caído, sem tocar na ponta inteira.
                    qual = "book" if muda["book"] else "tick"
                    log.warning("fluxo degradado: %s parado, o outro segue", qual)
                    app.estado.registra_degradado(qual)
                    try:
                        await asyncio.to_thread(app.ponta.reassinar, qual)
                    except Exception:  # noqa: BLE001 — reassinar é best-effort
                        log.exception("reassinar %s falhou", qual)
                    continue
            # ─── RISCO TAMBÉM SEM SNAPSHOT (03/12/2026) ──────────────────
            #   O `continue` de `n_snap == 0` pulava o ciclo INTEIRO,
            #   incluindo o guardião. Com o book caído — ou o mercado
            #   fechado — o kill switch ficava cego exatamente quando a
            #   proteção mais importa: é aí que uma posição pode estar
            #   aberta sem ninguém vendo.
            #
            #   Aqui o risco roda em todo ciclo. `idade_dado_s()` devolve
            #   None sem snapshot, e o risco trata como dado ausente —
            #   BLOQUEANDO entrada, que é o certo, sem zerar as cegas.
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
        # Parar o watchdog ANTES do resto: senão o shutdown (que faz join de
        # threads e pode levar segundos) seria reportado como travamento.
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
