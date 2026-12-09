"""Adaptador de coleta: as duas threads que puxam mercado da fonte.

POR QUE ELAS MORAM AQUI E NÃO EM `compat/`
    Thread é detalhe de execução, não de regra nem de compatibilidade. O
    `main` antes fazia `from winbookcore.compat.coletor import Coletor` e
    construía o coletor na mão — ou seja, o composition root construía uma
    peça que o `wiring.montar()` deveria esconder, e passava pelo módulo de
    compatibilidade para isso. Agora o `wiring` monta o coletor e o entrypoint
    só chama `iniciar()`/`parar()`.

DUAS THREADS, DUAS CONEXÕES
    RPyC clássico serializa request/response por conexão. Compartilhar uma
    conexão entre book e tick transforma polling de 100 ms em fila. Por isso
    `FonteMT5` não é thread-safe de propósito: uma instância por thread.

O QUE ESTE MÓDULO NÃO FAZ
    Não decide nada e não interpreta mercado: só lê a porta
    `FonteDeMercado` e entrega ao caso de uso `ColetarSnapshot`.
"""
from __future__ import annotations

import logging
import threading
import time

from ..aplicacao.coletar_snapshot import ColetarSnapshot, EstadoDeMercado
from ..aplicacao.sessao import SessaoA9
from ..dominio.cursor_fita import CursorFita
from ..dominio.recuperacao_fita import (
    CursorDeRecuperacao,
    LOTE_RECUPERACAO,
    ORCAMENTO_RECUPERACAO_S,
)

#: COBERTURA QUE SOBREVIVE À PONTA (03/12/2026 — medido em queda real)
#:
#:   O `main.py` responde "ponta sem dado: book e tick parados, fechando",
#:   fecha a ponta e chama `pedir_reabrir_vigia()`. Isso CRIA um
#:   `ThreadTick` novo — e com ele um `CursorDeRecuperacao` zerado.
#:
#:   Resultado medido: queda de 40 s, tudo reconectou, `ciclo=0,02ms`,
#:   banco em tempo real, e `erros: []`. A lacuna existiu e não foi dita,
#:   porque a memória de ONDE a coleta parou morreu com o objeto antigo.
#:
#:   A cobertura é propriedade da COLETA, não de uma instância de thread.
#:   Vive no módulo e é reusada na reabertura.
_CURSOR_RECUPERACAO = CursorDeRecuperacao()


def cursor_de_recuperacao() -> CursorDeRecuperacao:
    """O cursor de cobertura da coleta — MESMO após fechar/reabrir a ponta."""
    return _CURSOR_RECUPERACAO


def semear_cobertura(persistencia, simbolo: str, agora_s: int,
                     janela_max_s: int = 3600) -> int | None:
    """Adota no BOOT onde a captura parou, lendo do banco (05/12/2026).

    POR QUE ISSO EXISTE
        `_CURSOR_RECUPERACAO` vive no módulo, então sobrevive a
        `fechar()/reabrir()` da ponta — mas NÃO sobrevive ao processo. Um
        SIGKILL, OOM ou reboot zerava `ultimo_coberto_s`, e `planejar()` lê 0
        como "começo de sessão, sem referência": o furo entre a última linha
        gravada e a abertura do pregão não era recuperado por ninguém.

    AS TRÊS GUARDAS
        1. `None` (nunca gravou) -> não semeia. Primeira execução não tem
           furo: o presente começa agora.
        2. Valor ABSURDO no futuro (relógio do banco adiantado, ou linha de
           outro dia vinda de um `TRUNCATE` que não limpou) -> não semeia.
           Semear com futuro faria `planejar()` calcular intervalo negativo e
           o coletor considerar tudo coberto para sempre.
        3. Valor mais velho que `janela_max_s` -> não semeia e registra: o
           que passou disso o MT5 pode ter rotacionado, e pedir de qualquer
           jeito criaria lacuna declarada maior que a real.

    Devolve o valor semeado, ou `None` se não semeou.
    """
    try:
        lido = persistencia.ler_cobertura(simbolo)
    except Exception as e:  # noqa: BLE001
        log.warning("[cobertura] leitura no boot falhou: %s", str(e)[:120])
        return None
    if lido is None:
        log.info("[cobertura] sem registro no banco: primeira sessão")
        return None
    if lido > agora_s:
        log.error("[cobertura] registro no FUTURO (%ds a frente de agora): "
                  "ignorado — semear assim faria tudo parecer coberto", 
                  lido - agora_s)
        return None
    atraso = agora_s - lido
    if atraso > janela_max_s:
        log.warning("[cobertura] último coberto há %ds (> %ds): furo grande "
                    "demais para recuperar sozinho; será declarado lacuna",
                    atraso, janela_max_s)
        return None
    _CURSOR_RECUPERACAO.semear(lido)
    log.info("[cobertura] semeado em %d (%ds atrás): o furo desde então "
             "será recuperado ao ligar", lido, atraso)
    return lido


def zerar_recuperacao_para_teste() -> None:
    """Só para teste: recomeça a cobertura como num processo novo."""
    global _CURSOR_RECUPERACAO
    _CURSOR_RECUPERACAO = CursorDeRecuperacao()
from ..portas.fonte_mercado import ErroDeFonte

log = logging.getLogger("core.coletor")

INTERVALO_MS = 100          # alvo de polling do book (~10 snap/s)
INTERVALO_TICK_S = 0.05     # polling do tick (20 Hz)
FALHAS_PARA_RECONECTAR = 3

#: Leituras vazias SEGUIDAS antes de considerar a ponte morta.
#:
#: Um lote vazio isolado é mercado parado e não deve custar reconexão. Mas a
#: ponte morta também devolve `[]` sem erro — e cada vazio chamava `_sucesso()`,
#: zerando `falhas` e o backoff, de modo que `FALHAS_PARA_RECONECTAR` nunca era
#: atingido e o core ficava preso num socket morto, mostrando na tela
#: "fd cannot be a negative integer" e "release unlocked lock".
#:
#: SILÊNCIO EM SEGUNDOS, NÃO EM POLLS (auditoria 02/12/2026, achado #7)
#:   O limite era `SILENCIO_MAX_LOTES = 120`, com o comentário dizendo
#:   "≈ 60 s a 2 Hz". Mas `INTERVALO_TICK_S = 0.05` — 20 Hz. Os 120 lotes
#:   representavam **6 s**, não 60: dez vezes mais sensível do que se
#:   pretendia, e disparando reconexão em silêncio legítimo.
#:
#:   A constante em lotes é derivada da taxa real, para não voltar a divergir
#:   quando `INTERVALO_TICK_S` mudar. Se você mexer no intervalo, o limite
#:   acompanha sozinho.
SILENCIO_MAX_S = 60.0
SILENCIO_MAX_LOTES = max(1, int(SILENCIO_MAX_S / INTERVALO_TICK_S))
#: Prazo para as threads morrerem no `parar()`, em segundos.
#:
#: 5 -> 10 s (03/12/2026 — medido): o poll normal agora tem teto de 5 s por
#: chamada (`timeout=` em `ler_ticks_janela`). Uma thread presa numa chamada
#: não termina em 5 s — log real: "thread tick nao terminou em 5.0s",
#: "thread book nao terminou em 5.0s", e a ponta fechava com thread viva.
#:
#: 10 s = teto da chamada (5 s) + folga para o desenrolar do laço.
PRAZO_PARADA_S = 10.0

#: Backoff entre reconexões CONSECUTIVAS. Dobra a cada ciclo até o teto.
#:
#: POR QUE (23/11/2026 — realimentação positiva que matou a coleta)
#:     `_trata_falha` reconectava a cada 3 falhas, sem espera acumulada. Com
#:     o laço a 20 Hz isso dava ~6 reconexões por segundo. Cada uma abria um
#:     socket novo no `mt5server.exe`, e o `close()` do cliente não fazia o
#:     servidor liberar o fd na hora (fica pendente até o timeout de 60 s).
#:
#:     Resultado medido: +107 fds/s no servidor, 1.374 conexões ESTAB, 603
#:     com `Recv-Q > 0`. O servidor passou a levar 2.300 ms por chamada (contra
#:     10 ms saudável), o laço não conseguia mais drenar, falhava mais, e
#:     reconectava ainda mais rápido. O dia acabou com 130.520 ticks e zero
#:     depois das 10:04.
#:
#:     Com teto de 30 s o pior caso vira 2 tentativas por minuto — lento o
#:     bastante para o servidor respirar, rápido o bastante para voltar.
RECONEXAO_ESPERA_BASE_S = 2.0
RECONEXAO_ESPERA_TETO_S = 30.0

#: Piso entre reassinaturas do MESMO fluxo. Ver `Coletor.reassinar`.
COOLDOWN_REASSINAR_S = 30.0


class _Leitor(threading.Thread):
    """Base das duas threads de leitura. Para por Event, não por daemon.

    Não-daemon de propósito: `parar()` sinaliza, faz `join` com prazo e o
    processo termina limpo. PID 1 ignorando SIGTERM faz `docker stop` esperar
    10 s para matar na marra.
    """

    def __init__(self, nome, aplica, fonte, parar: threading.Event,
                 filtro=None):
        super().__init__(name=nome, daemon=False)
        self.aplica = aplica
        self.fonte = fonte
        self.parar_ev = parar
        #: Barreira de sessão (FASE 0, 09/12/2026). `None` = sem filtro,
        #: que é o comportamento antigo — usado só por teste que não trata
        #: de sessão. Em produção o wiring sempre passa um.
        self.filtro = filtro
        self.falhas = 0
        #: Cobertura persistível (05/12/2026). A thread de tick é quem sabe o
        #: relógio do SERVIDOR — o único que `copy_ticks_from` aceita — então
        #: semear e gravar precisa acontecer aqui, não no `Coletor`.
        #: `aplica` é o `ColetarSnapshot`, não o `Coletor`: a cobertura é
        #: anexada a ele pelo `Coletor`/`wiring` (ver `ColetarSnapshot.cobertura`).
        self.cobertura = getattr(aplica, "cobertura", None)
        self.simbolo = getattr(aplica, "simbolo", "")
        self.janela_cobertura_s = getattr(aplica, "janela_cobertura_s", 3600)
        #: Rotulo do fluxo ('tick' / 'book'), usado por `_sucesso` para
        #: limpar SO os proprios erros. Ver o docstring de `_sucesso`.
        self.rotulo = nome
        #: Espera acumulada entre reconexões. Cresce até o teto e zera na
        #: primeira leitura bem-sucedida. Ver `RECONEXAO_ESPERA_BASE_S`.
        self._espera_reconexao = RECONEXAO_ESPERA_BASE_S
        #: Leituras vazias seguidas. Ver SILENCIO_MAX_LOTES.
        self._silencioso_junto = 0
        #: A recuperação roda AQUI e também no primeiro poll que responder
        #: depois dela (07/12/2026). Dois gatilhos, nenhum buraco: a ponte pode
        #: estar "aceitando" a conexão sem responder a varredura, e aí o
        #: primeiro poll bom é a única hora em que o histórico é pedido de
        #: verdade. Ver `ThreadTick._run_janela`.
        self._recuperar_no_proximo_poll = False

    def _reconectar(self):
        log.warning("[%s] %d falhas seguidas, reconectando (espera %.0fs)",
                    self.name, self.falhas, self._espera_reconexao)
        ok = getattr(self.fonte, "reconectar", None)
        if ok is None or not ok(parar=self.parar_ev):
            raise ErroDeFonte(f"{self.name}: reconexao esgotada")
        self.falhas = 0

        # RECUPERA O BURACO DA QUEDA (04/12/2026 — achado N1)
        #
        #   `_recupera_buraco` existia desde 03/12, com medição real do custo
        #   (10 s em 40 ms, 60 s em 151 ms, 180 s em 503 ms) e orçamento de
        #   parede — e ZERO chamadores. Toda queda virava LACUNA declarada
        #   para sempre, mesmo com o MT5 tendo o histórico e ele sendo barato.
        #
        #   O lugar é AQUI: é o único ponto em que a ponte acabou de voltar e
        #   o intervalo perdido ainda é conhecido. `desde()` roda 20×/s e
        #   responde pelo presente — recuperação é evento de FALHA.
        #
        #   SÓ QUEM TEM: `_reconectar` mora em `_Leitor`, base de `ThreadTick`
        #   E `ThreadBook`; `_recupera_buraco` só existe em `ThreadTick` (book
        #   não tem fita para recuperar). Por isso o teste de existência.
        #
        #   RECUPERAR É OPCIONAL. Se estourar, a coleta tem de seguir do
        #   presente: perder o passado é ruim, perder o presente junto é pior.
        #   O próprio método já trata o caso de `planejar` falhar; o `try`
        #   aqui é a segunda rede, para erro fora dele.
        recupera = getattr(self, "_recupera_buraco", None)
        if callable(recupera):
            try:
                recupera()
            except Exception as e:  # noqa: BLE001
                log.warning("[%s] recuperar buraco falhou (%s): %s",
                            self.name, type(e).__name__, str(e)[:120])
                self._registra_erro(
                    f"{self.name}: recuperacao de lacuna falhou: {str(e)[:120]}")
        self._recuperar_no_proximo_poll = bool(callable(recupera))

    def _trata_falha(self, rotulo: str, e: Exception) -> bool:
        """Conta a falha e decide se continua. False = encerra a thread.

        BACKOFF EXPONENCIAL (23/11/2026)
            Antes, `falhas >= 3` reconectava imediatamente. Num laço de 20 Hz
            isso significava até 6 reconexões por segundo, e cada uma abria um
            socket novo no servidor. Foi assim que a coleta morreu: +107 fds/s
            até o `mt5server.exe` levar 2.300 ms por chamada.

            Agora cada reconexão espera — 2 s, 4 s, 8 s… até 30 s. Um incidente
            real (MT5 fechado) continua sendo recuperado; um soluço passageiro
            não vira tempestade de conexões.
        """
        self.falhas += 1
        self._registra_erro(f"{rotulo}: {str(e)[:120]}")
        if self.falhas < FALHAS_PARA_RECONECTAR:
            self.parar_ev.wait(0.5)
            return True
        # Espera ANTES de reconectar, e aumenta para a próxima.
        if self.parar_ev.wait(self._espera_reconexao):
            return False
        try:
            self._reconectar()
        except ErroDeFonte as e2:
            self.aplica.estado.erros.append(str(e2)[:200])
            del self.aplica.estado.erros[:-20]
            self.parar_ev.set()
            return False
        self._espera_reconexao = min(self._espera_reconexao * 2,
                                     RECONEXAO_ESPERA_TETO_S)
        return True

    def _sucesso(self, prefixo: str = "") -> None:
        """Leitura boa: zera contadores, o backoff E os erros DESTE fluxo.

        BUG CORRIGIDO (02/12/2026 — "os dois avisos ficam fixos no dashboard")
            `_registra_erro` acrescenta a `estado.erros`, que é publicada no
            WebSocket e mostrada no dashboard. Nada nunca a REMOVIA: um
            "result expired" de horas atrás continuava na tela mesmo com
            `tick_ok=true`, `idade_tick_s=0.3` e a coleta inteira saudável.

            Medido antes desta correção, com a coleta sã:
                tick_ok=True  book_ok=True  idade_tick_s=0.3
                erros=["tick: copy_ticks_from no Wine: result expired",
                       "book: result expired"]

            O operador via dois avisos de um problema que já tinha passado.

        POR QUE FILTRAR POR PREFIXO, E NÃO LIMPAR TUDO
            `estado.erros` é compartilhado por Book e Tick. Limpar a lista
            inteira quando o TICK lê bem apagaria o erro do BOOK — que pode
            ainda estar falhando, e aí o operador perderia o aviso verdadeiro.
            Cada `_Leitor` sabe seu rótulo (`'tick'`/`'book'`); `_sucesso`
            remove só as entradas que começam com ele.

            O formato casa com o que `_registra_erro` grava:
                f"{rotulo}: {msg}"   ->  "tick: copy_ticks_from ... expired"

            Erro que persiste volta a ser anotado na próxima falha (a
            `_registra_erro` deduplica pelo texto), então nada é escondido.
        """
        self.falhas = 0
        self._espera_reconexao = RECONEXAO_ESPERA_BASE_S
        prefixo = prefixo or getattr(self, "rotulo", "")
        if not prefixo:
            return
        erros = self.aplica.estado.erros
        # `[:]` para filtrar no lugar: `estado.erros` é lida por `stats()`
        # em outra thread sob `self.lock`, e trocar a lista por outra
        # deixaria a leitura antiga apontando para o objeto velho.
        erros[:] = [e for e in erros if not e.startswith(f"{prefixo}:")]

    def _registra_erro(self, msg: str) -> None:
        """Anota um erro na lista do estado, com teto e sem repetição.

        `estado.erros` era uma lista sem limite. Num laço de 20 Hz com a ponte
        caída, ela crescia milhares de entradas por minuto — memória indo embora
        e o WebSocket mandando megabytes de texto repetido a cada frame.

        Teto de 20, deduplicado: o operador precisa saber o que está falhando,
        não quantas vezes.
        """
        erros = self.aplica.estado.erros
        if msg in erros:
            return
        erros.append(msg)
        if len(erros) > 20:
            del erros[:-20]

    def _espera(self, inicio_ns: int, periodo_s: float) -> None:
        resto = periodo_s - (time.time_ns() - inicio_ns) / 1e9
        if resto > 0:
            self.parar_ev.wait(resto)


class ThreadBook(_Leitor):
    """Lê o book a ~10 Hz e alimenta o estado de mercado."""

    def run(self):
        while not self.parar_ev.is_set():
            t0 = time.time_ns()
            try:
                snap = self.fonte.ler_book()
                t1 = time.time_ns()
                if snap is None:
                    # book vazio logo após market_book_add é normal: não é falha
                    self.parar_ev.wait(INTERVALO_MS / 1000)
                    continue
                self._sucesso()
                # Grava SEMPRE — inclusive leilão. `aplicar_snapshot` devolve
                # False quando não alimentou a sessão (book cruzado), mas o
                # snapshot já entrou em `estado.snapshot`; se `arquiva()` pula
                # nos False, o book de leilão se perde de novo, só que numa
                # camada acima.
                # BARREIRA DE SESSÃO: não deixa book fora de pregão entrar.
                # Se o filtro recusa, o laço segue lendo — só não alimenta
                # o estado. O motivo fica em `filtro.ultimo_motivo`.
                if self.filtro is None or self.filtro.aceita(snap.ts):
                    self.aplica.aplicar_snapshot(snap)
                self.aplica.estado.latencias_ms.append((t1 - t0) / 1e6)
            except ErroDeFonte as e:
                if not self._trata_falha("book", e):
                    return
                continue
            except Exception as e:  # noqa: BLE001
                log.exception("[book] erro inesperado")
                self.aplica.estado.erros.append(f"book inesperado: {str(e)[:120]}")
                self.parar_ev.wait(1.0)
                continue
            self._espera(t0, INTERVALO_MS / 1000)


class ThreadTick(_Leitor):
    """Lê a fita por `copy_ticks_from` — janela, não instante.

    POR QUE NÃO É `symbol_info_tick` (até 21/11/2026)
        `symbol_info_tick` devolve o ÚLTIMO negócio. Dois defeitos silenciosos:

          1. entre dois polls (50 ms), centenas de negócios podem passar; o
             que não foi lido NAQUELE instante some;
          2. o laço descartava o repetido com `if t.time_msc != ant`, então
             dois negócios no mesmo milissegundo viravam um — justamente a
             varredura de book que importa para o Delta.

        `copy_ticks_from` devolve a JANELA e o `CursorFita` desambigua por
        assinatura + contagem. Ver `dominio/cursor_fita.py`.

    QUEM NÃO TEM `copy_ticks_from`
        A fonte pode ser um teste ou uma ponte antiga. Nesse caso cai no
        caminho de `symbol_info_tick`, mantendo o comportamento anterior —
        degradado, mas explícito, e sem quebrar.
    """

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.cursor = CursorFita(fallback_s=self._agora_do_servidor())
        # Cursor PARALELO (03/12/2026 — achado B): o `cursor` acima é sobre
        # identidade de negócio e é descartado na queda (`esquecer()`). Este
        # é sobre COBERTURA temporal e sobrevive à queda — sem ele a consulta
        # pós-reconexão volta só ao último segundo e o intervalo desaparece.
        # STATELESS DE PROPÓSITO: aponta para o cursor do MÓDULO, que
        # sobrevive ao close()/reabertura da ponta. Instanciar aqui dava um
        # cursor novo a cada reabertura e apagava a memória da lacuna.
        self.recuperacao = cursor_de_recuperacao()
        #: Há buraco a recuperar, a executar na próxima volta bem-sucedida.
        self.recuperacao_pendente = False
        # A fonte TEM de implementar `ler_ticks_janela` (o modelo de janela).
        # O caminho de polling, que lia um tick por vez sem buffer, foi
        # REMOVIDO em 05/12/2026: ele perdia rajada por desenho. Fonte sem a
        # janela é fonte desatualizada — falhar alto na construção é melhor
        # que degradar em silêncio para um modelo que já provou perder dado.
        if not callable(getattr(self.fonte, "ler_ticks_janela", None)):
            raise ErroDeFonte(
                f"{type(self.fonte).__name__} nao implementa ler_ticks_janela: "
                f"o caminho de polling foi removido (perdia rajada no mesmo ms)")

    #: Offset (segundos) entre o relógio do servidor MT5 e o local.
    #: Negativo = servidor atrás. Medido uma vez no start.
    _offset_srv_s: int | None = None

    def _relogio_servidor(self) -> int:
        """Segundo atual NO RELÓGIO DO MT5, a partir da âncora do start.

        O offset é medido UMA vez (`_agora_do_servidor`, de um tick real) e
        depois só somado ao relógio local. Medir a cada poll custaria um
        round-trip 20×/s sem ganho: o offset entre servidor e host não muda
        dentro do pregão.
        """
        if self._offset_srv_s is None:
            agora_srv = self._agora_do_servidor()
            if agora_srv > 0:
                self._offset_srv_s = agora_srv - int(time.time())
            else:
                return int(time.time())
        return int(time.time()) + self._offset_srv_s

    def _agora_do_servidor(self) -> int:
        """Segundo atual NO RELÓGIO DO MT5 — o único que `copy_ticks_from` aceita.

        BUG QUE ISSO CORRIGE (23/11/2026)
            O cursor usava `time.time()` local. O servidor MT5 estava 3 h
            atrás (UTC vs BRT), então a busca começava no FUTURO e
            `copy_ticks_from` devolvia 0 negócios — para sempre. A thread do
            tick entrava em loop de reconexão e nada era gravado.

            Aqui o offset é MEDIDO a partir de um tick real do servidor
            (`symbol_info_tick().time`), não presumido: fuso pode mudar com
            horário de verão ou servidor diferente.
        """
        ler = getattr(self.fonte, "agora_servidor", None)
        if callable(ler):
            try:
                t = int(ler() or 0)  # type: ignore[arg-type]
                if t > 0:
                    return t
            except Exception:  # noqa: BLE001
                pass
        # sem medição: cai no relógio local (comportamento antigo)
        return int(time.time())

    def run(self):
        return self._run_janela()

    # ---------------------------------------------------- caminho novo
    def _run_janela(self):  # noqa: PLR0912, PLR0915
        # DECLARA A LACUNA AO PARAR (03/12/2026 — medido em queda real)
        #   O `main.py` fecha a ponta quando book e tick param juntos:
        #       "ponta sem dado: book e tick parados, fechando"
        #   As threads morrem sem chegar ao `_sucesso()` que declararia a
        #   lacuna. Medido: queda de 40 s, reconexão perfeita, `erros: []`.
        #
        #   Ao sair do laço é a última chance: o trecho perdido é conhecido
        #   agora, e o cursor (do módulo) ainda tem a marca de onde parou.
        try:
            # SEMEAR A COBERTURA AO LIGAR (05/12/2026)
            #   `_CURSOR_RECUPERACAO` vive no módulo e sobrevive a
            #   fechar/reabrir da ponta — mas NÃO ao processo. Um SIGKILL
            #   (OOM, reboot, `docker kill`) zerava `ultimo_coberto_s`, e
            #   `planejar()` lê 0 como "começo de sessão, sem referência": o
            #   furo entre a última linha gravada e a abertura não era
            #   recuperado por ninguém, embora o MT5 o reenviasse de graça.
            #
            #   Aqui é o ponto certo: a fonte já respondeu o relógio do
            #   servidor (`_relogio_servidor`), que é o único que
            #   `copy_ticks_from` aceita. Semear com relógio local daria um
            #   cursor 3 h no futuro e a recuperação viraria laço vazio.
            if getattr(self, "cobertura", None) is not None \
                    and self.recuperacao.ultimo_coberto_s <= 0:
                try:
                    semeado = semear_cobertura(self.cobertura, self.simbolo,
                                               self._relogio_servidor(),
                                               janela_max_s=self.janela_cobertura_s)
                    # Semeou = há furo desde o último processo. Sinaliza para
                    # a volta seguinte buscar — o mesmo caminho do buraco de
                    # reconexão, que já está medido e testado. Não chama
                    # `_recupera_buraco` aqui: a ponte acabou de subir e a
                    # primeira chamada custa ~2 s (medido 03/12/2026).
                    if semeado is not None:
                        self.recuperacao_pendente = True
                except Exception as e:  # noqa: BLE001
                    log.warning("[cobertura] semear falhou: %s", str(e)[:120])
            while not self.parar_ev.is_set():
                t0 = time.time_ns()
                try:
                    # Relógio do SERVIDOR, não local: `copy_ticks_from` compara com
                    # a hora dele (medido: +3 h de offset nesta instalação). Reusa
                    # a âncora medida no start — o offset não muda dentro do
                    # pregão, e um round-trip por poll pagaria 20×/s à toa.
                    self.cursor.agora_s = self._relogio_servidor()
                    lote = self.fonte.ler_ticks_janela(self.cursor.desde(),
                                                       self.cursor.ultimo_msc)
                    # SUCESSO = a chamada respondeu. Pode ter vindo lote vazio
                    # (mercado parado) — isso NÃO é falha de conexão e não pode
                    # disparar reconexão. Ver RECONEXAO_ESPERA_BASE_S.
                    #
                    # MAS: sucesso repetido com lote vazio durante muito tempo é
                    # sinônimo de socket MORTO, não de mercado parado. A ponte para
                    # de responder e devolve `[]` sem erro — e cada `[]` chamava
                    # `_sucesso()`, que ZERAVA `self.falhas` e o backoff. Resultado
                    # medido (27/11): o coletor nunca chegava a
                    # FALHAS_PARA_RECONECTAR=3 e ficava preso num socket morto,
                    # exibindo na tela "tick: ... fd cannot be a negative integer"
                    # e "book: release unlocked lock".
                    #
                    # Correção: lote vazio NÃO zera o contador de silêncio; se o
                    # silêncio passar do limite, trata como falha e deixa o
                    # backoff reconectar.
                    self._silencioso_junto = 0 if (lote or []) else self._silencioso_junto + 1
                    if self._silencioso_junto > SILENCIO_MAX_LOTES:
                        self._silencioso_junto = 0
                        raise ErroDeFonte(
                            f"tick: {SILENCIO_MAX_LOTES} leituras vazias seguidas "
                            f"(ponte provavelmente morta)")
                    self._sucesso()
                    # ORDEM IMPORTA (03/12/2026)
                    #   1. RECUPERAÇÃO PENDENTE: roda depois de um poll bem-
                    #      sucedido (ponte quente), e ANTES de marcar cobertura.
                    #   2. MARCA COBERTURA: o lote que acabou de chegar cobre até
                    #      `agora_s`.
                    #
                    #   Se a ordem inverter, `marcar_coberto(agora)` avança a
                    #   cobertura para o presente e o buraco some da conta —
                    #   exatamente o defeito que este trabalho corrige.
                    # NÃO RECUPERAR PARA A MESMA SÉRIE (03/12/2026 — medido)
                    #
                    #   MEDIÇÃO que decidiu: a MESMA janela de 60 s pedida dos
                    #   dois jeitos devolve distribuições diferentes:
                    #
                    #     histórico (copy_ticks_from, flags=TRADE):
                    #       234,8 registros/s e só 607 time_msc únicos
                    #       = 22,6 registros por NEGÓCIO (o book muda a cada nível
                    #       e repete o preço executado)
                    #
                    #     ao vivo (poll de 1 s, COUNT_TICKS=150):
                    #       150,0 registros/s — o TETO batendo em todos os segundos,
                    #       porque o negócio real é p50 544/s
                    #
                    #   São duas CENSURAS distintas: o ao vivo é TRUNCADO em 150
                    #   (perde o resto do segundo), o histórico não. Enxertar o
                    #   histórico no buraco não cria continuidade — cria um degrau
                    #   de 1,57× na densidade, sem marcador que o denuncie.
                    #
                    #   Preferir buraco VISÍVEL a série forjada. O intervalo é
                    #   registrado como LACUNA e recuperado_depois, se preciso,
                    #   numa série própria marcada como tal.
                    if getattr(self, "recuperacao_pendente", False):
                        self.recuperacao_pendente = False
                        # RECUPERAR, NÃO SÓ DECLARAR (07/12/2026 — medido ao vivo)
                        #
                        #   `_declara_buraco()` só PERDE a conta do intervalo:
                        #   ele lê o plano e chama `confirmar(agora)`, que apaga
                        #   o plano sem pedir nada ao MT5. O `_recupera_buraco`,
                        #   logo abaixo no arquivo, é quem preenche — e só era
                        #   chamado quando `_recuperar_no_proximo_poll` estava
                        #   ligado, o que só acontecia dentro de `_reconectar`.
                        #
                        #   Medi ao vivo com o MT5 logado e a ponte saudável:
                        #
                        #       14:16:10 ERROR fita: LACUNA de 15s (nao recuperavel...)
                        #       14:16:25 ERROR fita: LACUNA de 14s (...)
                        #       14:16:40 ERROR fita: LACUNA de 14s (...)
                        #       14:17:10 ERROR fita: LACUNA de 14s (...)
                        #
                        #   Uma lacuna a cada 15 s, com o MT5 entregando tick a
                        #   14:15:39 e histórico disponível. O comentário do
                        #   `_recupera_buraco` já dizia o custo: "10 s em 40 ms,
                        #   60 s em 151 ms" — barato, e nunca era pedido.
                        #
                        #   Aqui é o ponto CERTO: o poll acabou de responder com
                        #   sucesso, então a ponte está quente. Se a recuperação
                        #   falhar, o `except` abaixo mantém o buraco registrado
                        #   e o próximo ciclo tenta de novo — declarar só depois
                        #   de uma tentativa real.
                        try:
                            self._recupera_buraco()
                        except Exception as e:  # noqa: BLE001
                            log.warning("[tick] recuperacao de lacuna falhou: %s",
                                        str(e)[:120])
                            self._declara_buraco()
                    # RECUPERAR NO PRIMEIRO POLL BOM (07/12/2026)
                    #   `_reconectar` já tentou; se a ponte estava aceitando a
                    #   conexão sem responder a varredura (medido às 10:36:
                    #   "reconexao 1 falhou: initialize: result expired"), a
                    #   única hora em que o histórico é pedido de verdade é
                    #   aqui — depois de o poll responder. Sem este segundo
                    #   gatilho, a recuperação morria em silêncio e a lacuna
                    #   era declarada para sempre.
                    if getattr(self, "_recuperar_no_proximo_poll", False):
                        self._recuperar_no_proximo_poll = False
                        try:
                            self._recupera_buraco()
                        except Exception as e:  # noqa: BLE001
                            log.warning("[tick] recuperacao pos-poll falhou: %s",
                                        str(e)[:120])
                    # `tem_dado=(lote or [])` — CORREÇÃO DE 07/12/2026
                    #   Antes esta linha era `marcar_coberto(self.cursor.agora_s)`
                    #   sem condição, então lote VAZIO também avançava a
                    #   cobertura até o relógio. Medido às 09:03 de 07/12 com o
                    #   MT5 entregando 0 barras M1 e 0 níveis de book:
                    #   `cobertura.ultimo_s` = 07/12 06:02 enquanto o último
                    #   tick real era 04/12 14:37 — três dias de pregão
                    #   "cobertos" que nunca existiram, e que `planejar()` nunca
                    #   mais pediria. Ver o docstring de
                    #   `CursorDeRecuperacao.marcar_coberto`.
                    self.recuperacao.marcar_coberto(
                        self.cursor.agora_s, tem_dado=bool(lote or []))
                    # GRAVA A COBERTURA, UMA VEZ POR SEGUNDO (05/12/2026)
                    #   É o que faz o cursor sobreviver ao processo. Só grava
                    #   quando o SEGUNDO muda (`a_persistir` devolve None no
                    #   resto): um UPSERT por lote seriam ~72 mil writes/dia
                    #   para reescrever o mesmo valor.
                    #   Falha não derruba a coleta: `marcou_persistido` só
                    #   anda com confirmação, então a próxima volta tenta de
                    #   novo com o mesmo valor.
                    valor = self.recuperacao.a_persistir()
                    if valor is not None and getattr(self, "cobertura", None):
                        try:
                            self.cobertura.gravar_cobertura(self.simbolo, valor)
                            self.recuperacao.marcou_persistido(valor)
                        except Exception as e:  # noqa: BLE001
                            log.warning("[cobertura] gravar falhou: %s",
                                        str(e)[:120])
                    novos = self.cursor.novos(lote or [], agora_ns=t0)
                    # ORDEM DE EMISSÃO NO `seq` (07/12/2026)
                    #   Dois negócios idênticos no mesmo ms precisam de DUAS
                    #   linhas no banco. O `t_recv_ns` sozinho não garante (a
                    #   conversão pode cair no mesmo ns); a posição no lote é
                    #   identidade do negócio. Ver `FonteMT5.tick_de_linha`.
                    for seq, linha in enumerate(novos, start=1):
                        t = self.fonte.tick_de_linha(linha, seq=seq)
                        # BARREIRA DE SESSÃO no tick. `t.ts` é o instante
                        # do recebimento; tick de lapso da corretora fora
                        # do pregão é DESCARTADO, não gravado.
                        if self.filtro is not None and not self.filtro.aceita(t.ts):
                            continue
                        self.aplica.aplicar_tick(t)
                    # MARCA COBERTURA ATÉ O DADO (07/12/2026)
                    #   O lote típico NÃO alcança `agora_s`: numa rajada o MT5
                    #   entrega os negócios mais antigos do segundo e os
                    #   recentes ficam para o poll seguinte. Marcar a cobertura
                    #   no relógio dava um plano VAZIO quando a ponte voltava
                    #   logo depois do último tick:
                    #
                    #     MEDIDO 07/12, minuto 10:36 — 62 ticks perdidos entre
                    #     10:35:40 e 10:36:42. A cobertura havia avançado até
                    #     ~10:36:42 (lotes não vazios), o MT5 só tinha tick até
                    #     10:35:40, e `planejar()` viu "buraco zero". O log
                    #     declarou LACUNA de 62 s e não pediu NADA.
                    #
                    #   `max(ultimo_msc // 1000, agora_s)` cobre dos dois lados:
                    #   o dado (piso) e o relógio (quando o poll veio vazio = o
                    #   MT5 já não tinha nada antes disso, então está coberto).
                    #   Lote vazio continua não movendo (a correção de 07/12
                    #   acima): só o `agora_s` não é evidência de cobertura.
                    if novos:
                        self.cursor.atualizar_cobertura()
                    self.recuperacao.marcar_coberto(
                        self.cursor.coberto_ate_s(),
                        tem_dado=bool(lote or []))
                    # sem negócio: espera o período todo antes do próximo poll
                except ErroDeFonte as e:
                    if not self._trata_falha("tick", e):
                        return
                    # `esquecer()` descarta a IDENTIDADE dos negócios (válido:
                    # após queda não há garantia de continuidade do msc), mas
                    # `self.recuperacao` guarda até ONDE a coleta parou — e é
                    # isso que permite preencher o buraco. Zerar a cobertura
                    # aqui era o defeito que perdia ~11.550 negócios numa queda
                    # de 30 s, com `tick_ok` voltando a True.
                    self.cursor.esquecer()
                    # RECUPERAR NO PRÓXIMO CICLO, NÃO AGORA (03/12/2026)
                    #   Medido em três quedas: a chamada IMEDIATAMENTE após
                    #   reconectar leva 2.029 ms (ponte ainda aceitando), contra
                    #   76 ms em regime. Uma queda de 60 s vira 15 pedaços: 30 s
                    #   no primeiro caso, 1,1 s no segundo.
                    #
                    #   Sinalizando aqui e executando na volta seguinte, a ponte
                    #   já respondeu um poll com sucesso quando a recuperação
                    #   começa. O presente (o poll) anda antes do passado.
                    self.recuperacao_pendente = True
                    continue
                except Exception as e:  # noqa: BLE001
                    log.exception("[tick] erro inesperado")
                    self.aplica.estado.erros.append(f"tick inesperado: {str(e)[:120]}")
                    self.parar_ev.wait(1.0)
                    continue
                self._espera(t0, INTERVALO_TICK_S)
        finally:
            # Ao SAIR do laço, declarar o que não foi coberto. É o caminho do
            # "ponta sem dado, fechando": as threads morrem sem chegar ao
            # `_sucesso()` que declararia, e a lacuna era perdida em silêncio
            # (medido: queda de 40 s, reconexão perfeita, `erros: []`).
            if self.recuperacao.ultimo_coberto_s > 0:
                try:
                    self._declara_buraco()
                except Exception as e:  # noqa: BLE001
                    log.warning("[tick] declarar lacuna ao sair falhou: %s",
                                str(e)[:100])


    def _declara_buraco(self) -> None:
        """Registra o intervalo perdido como LACUNA. Não inventa dado.

        POR QUE NÃO PREENCHER (03/12/2026 — medido)
            A mesma janela de 60 s devolve 234,8 registros/s pelo histórico
            contra 150,0/s ao vivo (o teto do poll batendo em todos os
            segundos). São censuras diferentes: ao vivo o segundo é TRUNCADO
            em 150; pelo histórico não. Enxertar um no outro produz um degrau
            de 1,57× na densidade — invisível para quem analisa depois.

            Buraco declarado é honesto: quem usa a série sabe que aquele
            trecho não existe. Buraco preenchido com outra distribuição é
            pior que buraco nenhum, porque não aparece.

        O que este método faz: avança a referência de cobertura para o
        presente (senão a lacuna seria recontada a cada ciclo) e publica o
        intervalo em `estado.erros`, que vai no WS.
        """
        try:
            agora = self._relogio_servidor()
            plano = self.recuperacao.planejar(agora)
        except Exception as e:  # noqa: BLE001
            log.warning("[tick] planejar lacuna falhou: %s", str(e)[:120])
            return

        # Avança SEM gravar nada: o intervalo existiu e foi perdido.
        perdeu = 0
        for intervalo in plano.intervalos:
            perdeu += intervalo.duracao_s
        for intervalo in plano.lacunas:
            perdeu += intervalo.duracao_s

        if perdeu > 0:
            msg = (f"fita: LACUNA de {perdeu}s (nao recuperavel sem misturar "
                   f"regime de amostragem)")
            self.aplica.estado.erros.append(msg)
            log.error("[tick] %s", msg)

        self.recuperacao.confirmar(agora)

    def _recupera_buraco(self) -> None:
        """Preenche o intervalo perdido — e REATIVA ESTE CAMINHO (07/12/2026).

        MEDIDO ANTES DE IMPLEMENTAR (03/12/2026)
            O MT5 tem o histórico e é barato: 10 s em 40 ms, 60 s em 151 ms,
            180 s em 503 ms. Não recuperar era escolha, não limitação.

        O QUE MUDOU DESDE 03/12 — E POR QUE ESTAVA MORTO (07/12/2026)
            Em 03/12 o `_run_janela` passou a chamar `_declara_buraco()` nas
            quedas e o `test_run_janela_nao_chama_recupera_na_queda` fixou
            como invariante "o laço não chama `_recupera_buraco`". O único
            outro chamador era `_Leitor._reconectar` (`getattr` pela
            existência), então a função ficou tecnicamente viva e
            operacionalmente morta.

            CUSTO MEDIDO NO LOG DE 07/12 (container `wbl-core`): 20+ linhas
            "fita: LACUNA de Ns" — 64 s às 10:11, 62 s às 10:14, 62 s às
            10:36 e 10:42, 98 s às 10:48, 427 s às 10:55 — com o MT5 tendo
            o histórico o tempo todo. O banco ficou com O MINUTO 10:12 VAZIO
            e o 10:13 com 51.293 ticks (três minutos num: o plano de
            recuperação e o cursor trataram o furo como coberto).

            A premissa do "degrau de 1,57×" era `150,0/s ao vivo` batendo
            no TETO do poll. Hoje o poll pagina (`PAGINA_COUNT`, 05/12) e a
            taxa medida de 07/12 é 60-120/s por minuto limpo: o histórico e o
            ao vivo são a MESMA régua. O argumento caducou, o código não.

        POR QUE AGORA É SEGURO
            - janelas de `PEDAGO_RECUPERACAO_S` (4 s) + `ORCAMENTO_RECUPERACAO_S`
              (5 s de parede) limitam o dano ao presente;
            - `ler_ticks_range`/`copy_ticks_range` em pedaços de 60 s: o custo
              por chamada cabe no de 1 s (a varredura de 30 min que travou a
              ponte às 10:13 foi a lição);
            - quem chama é `_Leitor._reconectar`, DEPOIS de a ponte ter
              respondido um poll (o "ADIAR" de 03/12 continua valendo).

        FALHA DE RECUPERAÇÃO NÃO DERRUBA A COLETA
            Se o pedido estourar, a coleta segue do presente e a lacuna fica
            registrada no estado (`erros`). Perder o passado é ruim; perder
            o presente junto, pior.
        """
        try:
            agora = self._relogio_servidor()
            plano = self.recuperacao.planejar(agora)
        except Exception as e:  # noqa: BLE001
            log.warning("[tick] planejar recuperacao falhou: %s", str(e)[:120])
            return

        if plano.lacunas:
            self.aplica.estado.erros.append(
                f"fita: LACUNA de {plano.como_dict()['segundos_lacuna']}s — "
                f"{plano.motivo_lacuna}")
            log.error("[tick] %s", plano.motivo_lacuna)

        if not plano.precisa_pedir:
            return

        total = plano.como_dict()["segundos_a_recuperar"]
        n_pedacos = len(plano.intervalos)
        log.info("[tick] recuperando %ss de fita perdida em %s pedaco(s)",
                 total, n_pedacos)

        # ORÇAMENTO DE PAREDE (03/12/2026 — TRÊS quedas medidas)
        #   Sem teto, a recuperação chamava a ponte logo após reconectar e o
        #   `copy_ticks_from` esperava 60 s até `result expired`. O laço
        #   principal não rodava nesse tempo: `ciclo=60000.64ms`, watchdog
        #   disparando, captura PARADA. A correção do buraco produzia um
        #   buraco maior.
        #
        #   Agora a recuperação tem 5 s. O que não couber fica para a próxima
        #   queda — o presente vale mais que o passado.
        inicio = time.monotonic()
        recuperados = 0
        #: Quantos ticks o histórico entregou. Zero com `recuperados > 0` é
        #: sinal de plano errado (foi o de 07/12: LACUNA de 62 s, 0 tick).
        ticks_recuperados = 0
        for intervalo in plano.intervalos:
            if self.parar_ev.is_set():
                return
            gasto = time.monotonic() - inicio
            if gasto > ORCAMENTO_RECUPERACAO_S:
                log.warning(
                    "[tick] orcamento de %ss estourou apos %s/%s pedacos "
                    "(%.1fs); %ss ficam para a proxima reconexao",
                    ORCAMENTO_RECUPERACAO_S, recuperados, n_pedacos, gasto,
                    total - (intervalo.de_s - plano.intervalos[0].de_s))
                return
            try:
                # RANGE, NÃO `count` (07/12/2026)
                #   `copy_ticks_from` TRUNCA em `count`: medido 1.000 num
                #   minuto que tem 2.659. Com `count=10.000` o corte só não
                #   aparecia porque rajadas abaixo disso cabiam — uma rajada
                #   de verdade não cabe. `copy_ticks_range` não tem teto.
                leitor = getattr(self.fonte, "ler_ticks_range", None)
                lote: list = []
                if callable(leitor):
                    lote = list(leitor(intervalo.de_s, intervalo.ate_s) or [])  # type: ignore[arg-type]
                else:
                    lote = list(self.fonte.ler_ticks_janela(
                        intervalo.de_s, 0, count=LOTE_RECUPERACAO) or [])
            except Exception as e:  # noqa: BLE001
                log.warning("[tick] recuperacao [%s,%s] falhou apos %.1fs: %s",
                            intervalo.de_s, intervalo.ate_s,
                            time.monotonic() - inicio, str(e)[:100])
                # Não avança: na próxima queda tenta de novo este trecho.
                return
            lote = lote or []
            for seq, linha in enumerate(lote, start=1):
                self.aplica.aplicar_tick(
                    self.fonte.tick_de_linha(linha, seq=seq))
            ticks_recuperados += len(lote)
            self.recuperacao.confirmar(intervalo.ate_s)
            recuperados += 1

        if ticks_recuperados == 0:
            # PLANO VAZIO É DEFEITO, NÃO SUCESSO (07/12/2026)
            #   "recuperados 15/15 pedacos" com 0 tick foi a assinatura do
            #   buraco de 62 s que nunca foi preenchido. Dizer isso alto é o
            #   único jeito de não repetir.
            msg = ("[tick] recuperacao cobriu %ss mas o MT5 devolveu 0 tick "
                   "— verifique cobertura.prior (`shared.cobertura`) e o "
                   "relogio do servidor" % total)
            log.error(msg)
            self.aplica.estado.erros.append(msg)

        log.info("[tick] recuperados %s/%s pedacos (%ss, %s ticks) em %.1fs",
                 recuperados, n_pedacos, total, ticks_recuperados,
                 time.monotonic() - inicio)


class Coletor:
    """Dono das duas threads. `prepara()`/`iniciar()`/`parar()` idempotentes.

    Recebe as FONTES já construídas (porta `FonteDeMercado`) quando o wiring as
    injeta; aceita `host`/`port` só para o caminho legado (testes de integração
    que conectam na ponte real de um MT5 aberto).
    """

    def __init__(self, simbolo, host=None, port=None, *,
                 cobertura=None, janela_cobertura_s: int = 3600,
                 fonte_book=None, fonte_tick=None, coletar=None, sessao=None,
                 filtro_sessao=None):
        self.simbolo = simbolo
        # BARREIRA DE SESSÃO (FASE 0, 09/12/2026).
        #   Sem isto o coletor gravava 24 h/dia e o único filtro de pregão
        #   ficava em research/cache_parquet.py, DEPOIS do banco.
        #   `FiltroDeSessao()` por padrão: filtrar é o comportamento novo e
        #   correto; desligar tem de ser explícito.
        if filtro_sessao is None:
            from winbookcore.adaptadores.filtro_sessao import FiltroDeSessao
            filtro_sessao = FiltroDeSessao()
        self.filtro_sessao = filtro_sessao
        self.host, self.port = host, port
        self.sessao = sessao or SessaoA9(simbolo)
        self.estado = EstadoDeMercado(simbolo)
        self.coletar = coletar or ColetarSnapshot(self.estado, self.sessao)
        self.parar_ev = threading.Event()
        # LOCK DO CICLO DE VIDA (03/12/2026 — achado C2)
        #   `reassinar()` e `parar()` percorrem e reescrevem `_threads` e
        #   `_eventos`. Sem lock comum, um `parar()` que chega na janela do
        #   `reassinar()` (entre fechar/reabrir a fonte e publicar a thread
        #   nova) NÃO vê a thread que está sendo criada: ele join-a o
        #   conjunto antigo, zera `_threads`, fecha as fontes RPyC — e a
        #   thread nova nasce lendo uma conexão já fechada.
        #
        #   REPRODUZIDO com o Coletor real sobre PonteFalsa: depois de
        #   `parar()`, `threading.enumerate()` ainda mostrava `['book']`.
        #
        #   O lock é RLock porque `reassinar` pode chamar caminhos que já
        #   o têm; e é SEPARADO do `parar_ev` (que é sinal, não exclusão).
        self._lock_ciclo = threading.RLock()
        self._threads: list[threading.Thread] = []
        #: Onde a captura parou, para sobreviver ao processo (05/12/2026).
        #: `None` = só memória (testes, execução sem banco).
        self.cobertura = cobertura
        #: Teto do furo que vale a pena recuperar sozinho. Acima disso o MT5
        #: pode ter rotacionado a fita e pedir criaria lacuna enganosa.
        self.janela_cobertura_s = janela_cobertura_s
        self.erro: str | None = None
        self._fonte_book = fonte_book
        self._fonte_tick = fonte_tick
        #: Última reassinatura por fluxo (epoch). Ver `reassinar`.
        self._ultima_reassinatura: dict[str, float] = {}

    def _constroi_fontes(self):
        if self._fonte_book is None or self._fonte_tick is None:
            from .mt5 import FonteMT5
            if self._fonte_book is None:
                self._fonte_book = FonteMT5(self.host, self.port, self.simbolo,
                                            com_book=True)
            if self._fonte_tick is None:
                self._fonte_tick = FonteMT5(self.host, self.port, self.simbolo,
                                            com_book=False)

    def prepara(self):
        """Conexões + market_book_add. Levanta ErroDeFonte se não responde.

        Se QUALQUER uma das duas falhar, a outra é fechada antes de levantar:
        uma conexão RPyC pendurada de uma tentativa falha não pode esperar a
        próxima — quem religa (o laço do `main`) tenta de novo em segundos.
        """
        self._constroi_fontes()
        try:
            self._fonte_book.abrir()
            # ESPERA PELO BOOK (03/12/2026) — era `time.sleep(1.0)` fixo.
            #
            #   `market_book_get` devolve nada logo depois do `market_book_add`
            #   enquanto o MT5 popula o livro. O sleep fixo de 1 s cobria isso
            #   pagando o pior caso SEMPRE — e `prepara()` roda a cada ciclo do
            #   laço quando a ponta não abre, então 1 s por tentativa.
            #
            #   Agora: pergunta ao book até ele responder, saindo assim que
            #   vier. O TETO é o mesmo 1 s, então quando o MT5 realmente demora
            #   o comportamento não muda. Uma leitura de book é barata (é a
            #   mesma chamada que a thread de book já faz 10×/s).
            #
            #   Isto NÃO é otimização de teste: no boot real com a ponte
            #   saudável, `prepara()` deixa de custar 1 s por tentativa.
            self._espera_book(limite_s=1.0)
            self._fonte_tick.abrir()
        except ErroDeFonte:
            self._fecha_fontes()
            raise
        return self

    def _espera_book(self, limite_s: float = 1.0) -> bool:
        """Espera o book responder, até `limite_s`. Devolve se veio.

        Não levanta: book vazio não é erro de conexão. A thread de book trata
        o caso depois; aqui só evitamos abrir a segunda conexão antes de a
        primeira ter dado sinal de vida.
        """
        leitor = getattr(self._fonte_book, "ler_book", None)
        if not callable(leitor):
            time.sleep(limite_s)
            return False
        t0 = time.monotonic()
        while True:
            try:
                if leitor() is not None:
                    return True
            except Exception:  # noqa: BLE001 — book vazio, não queda
                pass
            if time.monotonic() - t0 >= limite_s:
                return False
            time.sleep(0.02)

    def _fecha_fontes(self):
        for f in (self._fonte_book, self._fonte_tick):
            if f is not None:
                try:
                    f.fechar()
                except Exception:  # noqa: BLE001
                    pass

    def iniciar(self):
        # RECUSA COM ÓRFÃ (achado C1, 03/12/2026)
        #   `_threads` deixou de ser "tudo ou nada": `parar()` agora mantém
        #   as threads que não morreram. Iniciar um par novo sobre as mesmas
        #   `FonteMT5` enquanto uma viva ainda lê é o defeito do C1 —
        #   duas threads na MESMA conexão RPyC serializada.
        with self._lock_ciclo:
            return self._iniciar()

    def _iniciar(self):
        if self._threads:
            vivas = [t for t in self._threads if t.is_alive()]
            if vivas:
                nomes = ", ".join(sorted(t.name for t in vivas))
                self.erro = (f"iniciar recusado: thread(s) {nomes} ainda "
                             f"viva(s) de um parar() anterior")
                log.error("[coletor] %s", self.erro)
                return self
            # Registradas mas mortas: limpa e segue. É o caso normal de
            # uma thread que saiu sozinha (fonte caiu).
            self._threads = []
        self._constroi_fontes()
        self.parar_ev.clear()
        # UM EVENT POR FLUXO (auditoria 02/12/2026, achado #4)
        #   Antes as duas threads recebiam o MESMO `self.parar_ev`, e
        #   `reassinar("book")` fazia `.set()` nele — sinalizando BOOK e TICK.
        #   Só a thread solicitada era recriada; a outra morria calada e a
        #   coleta seguia pela metade, com log dizendo "reassinado: book".
        #
        #   Agora cada fluxo tem seu Event. `parar_ev` continua sendo a
        #   parada GLOBAL: `parar()` seta os dois.
        self._eventos = {"book": threading.Event(), "tick": threading.Event()}
        self._threads = [
            ThreadBook("book", self.coletar, self._fonte_book,
                       self._eventos["book"], self.filtro_sessao),
            ThreadTick("tick", self.coletar, self._fonte_tick,
                       self._eventos["tick"], self.filtro_sessao),
        ]
        for t in self._threads:
            t.start()
        log.info("coletor ativo: %s", self.simbolo)

    def reassinar(self, qual: str) -> dict:
        """Reassina UM fluxo sem derrubar o outro.

        POR QUE ISSO EXISTE
            `prepara()` abre os dois e, se um falha, fecha os dois. Quando o
            problema e so o book (assinatura de profundidade perdida no MT5),
            refazer tudo derruba a fita que estava funcionando — foi o que
            aconteceu em 19/11: o book parou, a ponta inteira fechou e
            perderam-se 6 h de ticks que estavam chegando.

        COOLDOWN DE 30 s (23/11/2026 — rajada de reassinaturas)
            Em 13:08 houve DEZ reassinaturas em 44 s, cada uma fechando e
            abrindo conexão. O tick não voltava porque o problema era o poll
            lento (lote saturado), não a conexão; reassinar só reabria o
            mesmo ciclo e multiplicava sockets.

            Agora há um piso de `COOLDOWN_REASSINAR_S` entre reassinaturas do
            MESMO fluxo. Uma reassinatura real (MT5 caiu) acontece; uma
            rajada causada por sintoma não.

        Devolve {"ok", "qual", "msg"} e NUNCA levanta: quem chama e o vigia,
        que nao pode morrer por causa de uma reassinatura.
        """
        if qual not in ("book", "tick"):
            return {"ok": False, "qual": qual, "msg": "fluxo desconhecido"}
        # SERIALIZA COM `parar()` (achado C2): sem isto, um parar concorrente
        # chega na janela entre reabrir a fonte e publicar a thread nova.
        with self._lock_ciclo:
            return self._reassinar(qual)

    def _reassinar(self, qual: str) -> dict:
        """Corpo de `reassinar` — já sob `_lock_ciclo`."""
        agora = time.time()
        ultimo = self._ultima_reassinatura.get(qual, 0.0)
        if agora - ultimo < COOLDOWN_REASSINAR_S:
            restante = COOLDOWN_REASSINAR_S - (agora - ultimo)
            return {"ok": False, "qual": qual,
                    "msg": f"cooldown: {restante:.0f}s restantes"}
        self._ultima_reassinatura[qual] = agora

        alvo = self._fonte_book if qual == "book" else self._fonte_tick
        if alvo is None:
            return {"ok": False, "qual": qual, "msg": "fonte nao construida"}

        # ORDEM OBRIGATÓRIA (auditoria 01/12/2026)
        #   1. sinaliza a thread ANTIGA a parar e espera ela morrer
        #   2. só então fecha/reabre a conexão que ELA estava usando
        #   3. por último sobe a nova, com um Event PRÓPRIO
        #
        #   Antes, `fechar()`/`abrir()` rodavam com a thread antiga lendo por
        #   cima: duas threads na MESMA conexão RPyC serializada (invariante e
        #   do AGENTS.md) e `shutdown()` concorrente com `sync_request`, que é
        #   exatamente o "fd cannot be a negative integer" que o cabeçalho
        #   deste arquivo diz ter corrigido. O tick contava em dobro.
        #
        #   `parar_ev.clear()` no evento COMPARTILHADO também podia desfazer um
        #   `parar()` em curso: o join de 5 s estourava e a fonte era fechada
        #   por baixo de uma thread ainda viva.
        antigas = [t for t in self._threads if t.name == qual]
        # SÓ o Event do fluxo pedido (achado #4). `self.parar_ev` é a parada
        # GLOBAL e não pode ser setada aqui: ela mata o fluxo que está bom.
        ev_antigo = self._eventos.get(qual) or threading.Event()
        ev_antigo.set()
        for t in antigas:
            t.join(PRAZO_PARADA_S)
        if any(t.is_alive() for t in antigas):
            log.error("[%s] nao terminou antes da reassinatura", qual)
            # Não reabre por baixo de uma leitura viva: seria o bug que esta
            # função corrige. Restaura o sinal e recusa.
            return {"ok": False, "qual": qual,
                    "msg": f"{qual} nao parou; reassinatura recusada"}

        try:
            alvo.fechar()
        except Exception:  # noqa: BLE001
            pass
        try:
            alvo.abrir()
            if qual == "book":
                time.sleep(1.0)      # market_book_get devolve 0 logo apos o add
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "qual": qual, "msg": f"reabrir falhou: {e}"}

        # Event NOVO por thread: uma reassinatura futura não pode reabrir
        # (via `clear`) um `parar()` que o operador já pediu.
        novo_ev = threading.Event()
        nova = (ThreadBook("book", self.coletar, self._fonte_book, novo_ev,
                           self.filtro_sessao)
                if qual == "book"
                else ThreadTick("tick", self.coletar, self._fonte_tick,
                                novo_ev, self.filtro_sessao))
        nova.start()
        self._threads = [t for t in self._threads if t.name != qual] + [nova]
        self._eventos[qual] = novo_ev
        log.info("reassinado: %s", qual)
        return {"ok": True, "qual": qual, "msg": f"{qual} reassinado"}

    def saudavel(self) -> bool:
        return self.coletar.saudavel()

    def parar(self, prazo: float = PRAZO_PARADA_S):
        # SERIALIZA COM `reassinar()` (achado C2). O lock cobre o join E a
        # zeragem de `_threads`: é exatamente a janela em que a reassinatura
        # publicaria uma thread nova depois de este método já ter percorrido
        # o conjunto antigo.
        with self._lock_ciclo:
            self._parar(prazo)

    def _parar(self, prazo: float) -> None:
        self.parar_ev.set()
        # Parada GLOBAL sinaliza também os Events por fluxo (achado #4):
        # com um Event por fluxo, setar só `parar_ev` deixaria as threads
        # girando para sempre.
        for ev in getattr(self, "_eventos", {}).values():
            ev.set()
        sobreviventes: list[threading.Thread] = []
        for t in self._threads:
            t.join(timeout=prazo)
            if t.is_alive():
                # NÃO ESQUECER A VIVA (achado C1, 03/12/2026)
                #   Antes: `log.error` e `self._threads = []`. A lista
                #   vazia fazia `iniciar()` (que só checa `if self._threads`)
                #   criar um PAR NOVO sobre as mesmas FonteMT5 — duas
                #   threads lendo a MESMA conexão RPyC serializada, com a
                #   fonte das antigas já fechada por baixo.
                #
                #   Medido com o Coletor real: 2 threads 'book' vivas para
                #   um fluxo só.
                #
                #   Agora a viva fica registrada. `iniciar()` recusa enquanto
                #   houver órfã, e o operador vê o motivo em `self.erro`.
                log.error("thread %s nao terminou em %.1fs — mantida no "
                          "registro (iniciar() recusa até ela sair)",
                          t.name, prazo)
                sobreviventes.append(t)
        self._threads = sobreviventes
        if sobreviventes:
            nomes = ", ".join(sorted(t.name for t in sobreviventes))
            self.erro = (f"parada incompleta: thread(s) {nomes} ainda viva(s) "
                         f"apos {prazo:.1f}s")
            # Fontes NÃO são fechadas por baixo de thread viva. É a regra
            # que já existia para o caso feliz; agora vale também aqui.
            log.error("[coletor] %s — fontes mantidas abertas", self.erro)
            return
        self.erro = None
        # DEPOIS do join, nunca antes (auditoria 01/12/2026): `_fecha_fontes`
        # faz `mt5.shutdown()`. Fechar por baixo de uma thread ainda viva é o
        # que produz "fd cannot be a negative integer" e socket reciclado.
        # Hoje o join já garante isso; a ordem está explícita porque a
        # reassinatura provou que ela não era óbvia.
        self._fecha_fontes()
        log.info("coletor parado: %s", self.estado.stats())


__all__ = ["Coletor", "ThreadBook", "ThreadTick"]
