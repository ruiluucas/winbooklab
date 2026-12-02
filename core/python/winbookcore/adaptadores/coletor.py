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
PRAZO_PARADA_S = 5.0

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

    def __init__(self, nome, aplica, fonte, parar: threading.Event):
        super().__init__(name=nome, daemon=False)
        self.aplica = aplica
        self.fonte = fonte
        self.parar_ev = parar
        self.falhas = 0
        #: Rotulo do fluxo ('tick' / 'book'), usado por `_sucesso` para
        #: limpar SO os proprios erros. Ver o docstring de `_sucesso`.
        self.rotulo = nome
        #: Espera acumulada entre reconexões. Cresce até o teto e zera na
        #: primeira leitura bem-sucedida. Ver `RECONEXAO_ESPERA_BASE_S`.
        self._espera_reconexao = RECONEXAO_ESPERA_BASE_S
        #: Leituras vazias seguidas. Ver SILENCIO_MAX_LOTES.
        self._silencioso_junto = 0

    def _reconectar(self):
        log.warning("[%s] %d falhas seguidas, reconectando (espera %.0fs)",
                    self.name, self.falhas, self._espera_reconexao)
        ok = getattr(self.fonte, "reconectar", None)
        if ok is None or not ok(parar=self.parar_ev):
            raise ErroDeFonte(f"{self.name}: reconexao esgotada")
        self.falhas = 0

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
        self.usa_janela = callable(getattr(self.fonte, "ler_ticks_janela", None))
        if not self.usa_janela:
            log.warning("[tick] fonte sem copy_ticks_from: usando polling de "
                        "symbol_info_tick (perde rajadas no mesmo ms)")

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
        if self.usa_janela:
            return self._run_janela()
        return self._run_polling()

    # ---------------------------------------------------- caminho novo
    def _run_janela(self):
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
                novos = self.cursor.novos(lote or [])
                for linha in novos:
                    self.aplica.aplicar_tick(
                        self.fonte.tick_de_linha(linha))
                if not novos:
                    self.parar_ev.wait(INTERVALO_TICK_S)
                # sem negócio: espera o período todo antes do próximo poll
            except ErroDeFonte as e:
                if not self._trata_falha("tick", e):
                    return
                self.cursor.esquecer()
                continue
            except Exception as e:  # noqa: BLE001
                log.exception("[tick] erro inesperado")
                self.aplica.estado.erros.append(f"tick inesperado: {str(e)[:120]}")
                self.parar_ev.wait(1.0)
                continue
            self._espera(t0, INTERVALO_TICK_S)

    # -------------------------------------------------- caminho legado
    def _run_polling(self):
        ant = None
        while not self.parar_ev.is_set():
            t0 = time.time_ns()
            try:
                t = self.fonte.ler_tick()
                self._sucesso()
                if t is None:
                    self.parar_ev.wait(INTERVALO_TICK_S)
                    continue
                if t.time_msc == ant:
                    self.parar_ev.wait(0.02)
                    continue
                ant = t.time_msc
                self.aplica.aplicar_tick(t)
            except ErroDeFonte as e:
                if not self._trata_falha("tick", e):
                    return
                ant = None
                continue
            except Exception:  # noqa: BLE001
                log.exception("[tick] erro inesperado")
                self.parar_ev.wait(1.0)
                continue
            self._espera(t0, INTERVALO_TICK_S)


class Coletor:
    """Dono das duas threads. `prepara()`/`iniciar()`/`parar()` idempotentes.

    Recebe as FONTES já construídas (porta `FonteDeMercado`) quando o wiring as
    injeta; aceita `host`/`port` só para o caminho legado (testes de integração
    que conectam na ponte real de um MT5 aberto).
    """

    def __init__(self, simbolo, host=None, port=None, *,
                 fonte_book=None, fonte_tick=None, coletar=None, sessao=None):
        self.simbolo = simbolo
        self.host, self.port = host, port
        self.sessao = sessao or SessaoA9(simbolo)
        self.estado = EstadoDeMercado(simbolo)
        self.coletar = coletar or ColetarSnapshot(self.estado, self.sessao)
        self.parar_ev = threading.Event()
        self._threads: list[threading.Thread] = []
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
            # market_book_get devolve 0 logo depois do add
            time.sleep(1.0)
            self._fonte_tick.abrir()
        except ErroDeFonte:
            self._fecha_fontes()
            raise
        return self

    def _fecha_fontes(self):
        for f in (self._fonte_book, self._fonte_tick):
            if f is not None:
                try:
                    f.fechar()
                except Exception:  # noqa: BLE001
                    pass

    def iniciar(self):
        if self._threads:
            return self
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
                       self._eventos["book"]),
            ThreadTick("tick", self.coletar, self._fonte_tick,
                       self._eventos["tick"]),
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
        nova = (ThreadBook("book", self.coletar, self._fonte_book, novo_ev)
                if qual == "book"
                else ThreadTick("tick", self.coletar, self._fonte_tick, novo_ev))
        nova.start()
        self._threads = [t for t in self._threads if t.name != qual] + [nova]
        self._eventos[qual] = novo_ev
        log.info("reassinado: %s", qual)
        return {"ok": True, "qual": qual, "msg": f"{qual} reassinado"}

    def saudavel(self) -> bool:
        return self.coletar.saudavel()

    def parar(self, prazo: float = PRAZO_PARADA_S):
        self.parar_ev.set()
        # Parada GLOBAL sinaliza também os Events por fluxo (achado #4):
        # com um Event por fluxo, setar só `parar_ev` deixaria as threads
        # girando para sempre.
        for ev in getattr(self, "_eventos", {}).values():
            ev.set()
        for t in self._threads:
            t.join(timeout=prazo)
            if t.is_alive():
                log.error("thread %s nao terminou em %.1fs", t.name, prazo)
        self._threads = []
        # DEPOIS do join, nunca antes (auditoria 01/12/2026): `_fecha_fontes`
        # faz `mt5.shutdown()`. Fechar por baixo de uma thread ainda viva é o
        # que produz "fd cannot be a negative integer" e socket reciclado.
        # Hoje o join já garante isso; a ordem está explícita porque a
        # reassinatura provou que ela não era óbvia.
        self._fecha_fontes()
        log.info("coletor parado: %s", self.estado.stats())


__all__ = ["Coletor", "ThreadBook", "ThreadTick"]
