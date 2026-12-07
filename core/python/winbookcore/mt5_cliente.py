"""Cliente da ponte MT5 — uma fonte so, dois transportes.

POR QUE NAO `mt5linux.MetaTrader5` NO CAMINHO PADRAO
    A classe `mt5linux.MetaTrader5(host=, port=)` NAO e um cliente RPyC: o
    `__init__` instancia um `ContainerManager`, que procura um container
    publicando aquela porta e, se nao achar, **baixa a imagem lprett/mt5linux e
    cria um container novo** (medido em 18/11/2026: 66 s e um `docker pull` de
    ~4 GB, criando `mt5linux-18813` e tomando a 8080 do firecrawl). Num compose
    onde o MT5 ja e servico (`mt5:8001`), isso e pior que inutil: inventa um
    segundo terminal com `initialize() -> False` e sem conta logada.
    A API do modulo remoto e a MESMA do MetaTrader5 original, entao o transporte
    correto aqui e `rpyc.classic` direto — que e exatamente o que o coletor v5
    usava em producao contra a ponte.

    `MT5_CLIENT=mt5linux` fica disponivel para quem quiser o wrapper, mas nao e
    o padrao e nao e o que o container usa.

O que este modulo garante:
  - leitura de book com a semantica do v5: lado 2 = bid, lado 1 = ask, e o
    PIOR preco vem primeiro (bid = max do lado 2, ask = min do lado 1);
  - reconexao com backoff exponencial e `vivo()` por chamada real;
  - `order_send` so existe se MT5_ALLOW_TRADING=1, e mesmo assim o chamador
    precisa estar em modo real confirmado. Ordem nao e efeito colateral de
    configuracao.
"""
from __future__ import annotations

import logging
import os

#: Teto do HANDSHAKE RPyC, em segundos (03/12/2026).
#:
#: MEDIDO: com o `sync_request_timeout` de trabalho (20 s) valendo também no
#: handshake, conectar numa ponte que aceita o socket e não responde levava
#: 20.0 s. O default da própria lib é 30 s. Cinco segundos é folga larga para
#: um loopback e corta antes de o laço parecer travado.
TIMEOUT_HANDSHAKE_S = 5

#: Chamadas do boot que devem falhar rápido: não têm trabalho pesado e rodam
#: enquanto a ponte pode ainda estar subindo.
_BOOT_RAPIDO = frozenset({"initialize", "symbol_select", "market_book_add"})
import threading
import time

import rpyc
from typing import Any

log = logging.getLogger("core.mt5")

LADO_BID = 2
LADO_ASK = 1

# Flags do MT5 para `copy_ticks_from` (mesmos valores de `bridge/server.py`).
COPY_TICKS_ALL = -1
COPY_TICKS_INFO = 1
COPY_TICKS_TRADE = 2

DEFAULT_HOST = "mt5"
DEFAULT_PORT = 8001


def _cfg() -> tuple[str, int]:
    return (os.getenv("MT5_HOST", DEFAULT_HOST),
            int(os.getenv("MT5_PORT", DEFAULT_PORT)))


class ErroPonte(RuntimeError):
    """Falha de transporte ou de IPC. Quem chama deve reconectar."""


class _TickDict(dict):
    """Dict com acesso por ATRIBUTO, para manter o contrato de `tick()`.

    A ponte restrita devolve o tick como dict (JSON). O contrato histórico do
    `ClienteMT5.tick()` é objeto com `.bid`/`.ask`/`.time_msc` — o `Tick` do
    MT5 tem esses atributos e `test_tick_tem_campos_do_v5` cravou isso.

    Em vez de reescrever os chamadores (adaptador, testes, scripts), este dict
    aceita as DUAS formas: `t["bid"]` e `t.bid`. Continua sendo dict de
    verdade, então `isinstance(x, dict)` também segue valendo.
    """

    def __getattr__(self, nome):
        try:
            return self[nome]
        except KeyError as e:
            raise AttributeError(nome) from e


class ClienteMT5:
    """Conexao RPyC com a ponte, com reconexao.

    NAO e thread-safe de proposito: o coletor usa uma instancia por thread
    (book e tick), como o v5 fazia. RPyC classico serializa request/response
    por conexao; compartilhar entre threads transforma o polling de 100 ms em
    fila.
    """

    def __init__(self, host=None, port=None, simbolo=None,
                 com_book=False, timeout=20, tentativas_conexao=0):
        # TIMEOUT DE REQUEST 60 -> 20 s (03/12/2026 — cinco quedas medidas)
        #   60 s ≈ dois ciclos inteiros do laço parados quando a ponte aceita
        #   a conexão mas não responde. O watchdog (15 s) disparava em toda
        #   reconexão e o banco ficava sem gravar nesse intervalo.
        #
        #   20 s ainda cobre uma chamada lenta legítima (a recuperação de fita
        #   usa 8 s próprios, medidos: 10.000 ticks em 76 ms) e corta antes de
        #   o processo parecer morto por dois ciclos seguidos.
        h, p = _cfg()
        self.host = host or h
        self.port = port or p
        self.simbolo = simbolo
        self.com_book = com_book
        self.timeout = timeout
        self.tentativas_conexao = tentativas_conexao
        self._conn = None
        self._mt5 = None
        self._conv_fn = None
        self._lock = threading.Lock()
        self.ultimo_erro = None
        # RTT da última chamada a `copy_ticks_from` — mede a PONTE sozinha,
        # sem o custo de desempacotar a lista no cliente.
        self.ultimo_rtt_ns = 0

    # ------------------------------------------------------------- conexao
    @property
    def conectado(self) -> bool:
        return self._conn is not None and self._mt5 is not None

    def conectar(self):
        """Abre a conexao, inicializa o MT5 e seleciona o simbolo.

        `initialize()` e obrigatorio: contra um servidor RPyC generico ele pode
        devolver False mesmo com o terminal vivo (foi o caso do mt5linux
        recem-criado). Aqui o False e erro — dado sem terminal e dado falso.
        """
        self._fecha_quieto()
        modo = os.getenv("MT5_CLIENT", "rpyc").strip().lower()
        if modo == "mt5linux":
            return self._conectar_mt5linux()
        return self._conectar_rpyc()

    def _conectar_rpyc(self):
        import socket

        import rpyc
        from rpyc.core.stream import SocketStream
        from rpyc.utils.factory import connect_stream

        try:
            # `rpyc.classic.connect` NÃO serve aqui (01/12/2026).
            #   Ele passa `SlaveService` como serviço do CLIENTE e, no
            #   handshake, exige `getmodule`/`eval` do servidor. Contra a ponte
            #   restrita isso morre em `AttributeError: cannot access 'eval'`
            #   — e stubs no servidor só empurrariam o erro adiante.
            #   `rpyc.connect` puro fala com `exposed_*` sem exigir nada.
            # TIMEOUT DE CONEXÃO REAL (03/12/2026 — seis quedas medidas)
            #   `rpyc.connect(..., config={"connect_timeout": 5})` NÃO FAZ
            #   NADA: no rpyc 6.0.2 esse parâmetro é ignorado em
            #   `connect_stream` (verificado lendo a fonte da lib dentro do
            #   container). Eu havia acreditado nele e medi
            #   `ciclo=20000.52ms` mesmo com ele configurado.
            #
            #   O que funciona é abrir o SOCKET com timeout e entregar o
            #   stream pronto via `connect_stream`. Assim o handshake tem
            #   teto de 5 s: com a ponte morta, o SO já recusa em 1,2 ms; com
            #   a ponte aceitando-mas-muda, paramos em 5 s em vez dos 60 s do
            #   `sync_request_timeout`.
            sock = socket.create_connection(
                (self.host, self.port), timeout=5)
            # NÃO elevar o timeout do socket aqui (03/12/2026 — medido)
            #   Eu fazia `sock.settimeout(self.timeout)` (20 s) logo após
            #   abrir, e o HANDSHAKE RPyC passava a esperar 20 s: medi
            #   "ponte MUDA: ErroPonte em 20.0 s" mesmo com
            #   `create_connection(timeout=5)`. O teto da abertura não cobre
            #   o handshake.
            #
            #   Ficando em 5 s até o fim do handshake, o pior caso total é
            #   ~5 s. O timeout longo (self.timeout) volta a valer DEPOIS,
            #   em `configure_timeout`, para as chamadas de trabalho.
            # `connect_stream` espera um `Stream` do rpyc, não um socket cru
            # (a 1ª tentativa passou o socket e morreu em
            # "'socket' object has no attribute 'MAX_IO_CHUNK'").
            # HANDSHAKE COM TETO CURTO (03/12/2026 — medido, 3ª tentativa)
            #   O `sync_request_timeout` é quem manda no handshake: com ele
            #   em 20 s, a conexão contra uma ponte MUDA levava 20.0 s
            #   (medido: "ponte MUDA: ErroPonte em 20.0 s"), mesmo com
            #   `create_connection(timeout=5)`. Default da lib é 30 s.
            #
            #   Abrimos com 5 s e elevamos para `self.timeout` só DEPOIS do
            #   handshake — as chamadas de trabalho merecem a folga, a
            #   abertura não.
            conn = connect_stream(
                SocketStream(sock),
                config={
                    "sync_request_timeout": TIMEOUT_HANDSHAKE_S,
                    # O CLIENTE também precisa poder ler dict devolvido pelo
                    # servidor. Sem isto, `r.get("ok")` morre com
                    # `cannot access 'get'` — o erro é do lado Linux, não do
                    # Wine, e engana quem depura olhando o log da ponte.
                    # `allow_exposed_attrs` só libera nomes `exposed_*`; dict
                    # comum já passa por não ser Netref de objeto remoto.
                    "allow_exposed_attrs": True,
                    "allow_public_attrs": True,
                    "allow_safe_attrs": True,
                })
            # Ponte RESTRITA (bridge/server.py): tem `exposed_*` e NÃO tem
            # `execute`/`eval` — daí `_mt5` apontar para `conn.root`, não para
            # o módulo. Ponte antiga (SlaveService): só `conn.modules`.
            self._restrita = getattr(conn.root, "exposed_ping", None) is not None
            if self._restrita:
                mt5 = conn.root
                # `_mt5` precisa existir ANTES de `_chama` — ele é o guarda.
                self._conn, self._mt5 = conn, mt5
                r = self._chama("initialize")
                if not r.get("ok"):
                    raise ErroPonte(
                        f"initialize() falhou: {r.get('erro_codigo')} "
                        f"{r.get('erro_msg')} (host={self.host} port={self.port})")
                if self.simbolo:
                    self._chama("symbol_select", self.simbolo, True)
                    if self.com_book:
                        self._chama("market_book_add", self.simbolo)
            else:
                # Ponte antiga: `conn.modules` só existe no cliente `classic`,
                # que é justamente o que a restrita não aceita. Reconecta com
                # ele — dois caminhos, cada um com o cliente que lhe serve.
                conn.close()
                conn = rpyc.classic.connect(self.host, self.port)
                conn._config["sync_request_timeout"] = self.timeout
                mt5 = conn.modules["MetaTrader5"]
                if not mt5.initialize():
                    raise ErroPonte(
                        f"initialize() falhou: {mt5.last_error()} "
                        f"(host={self.host} port={self.port})")
                if self.simbolo:
                    mt5.symbol_select(self.simbolo, True)
                    if self.com_book:
                        mt5.market_book_add(self.simbolo)
        except ErroPonte:
            raise
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"conexao {self.host}:{self.port}: {e}") from e

        # Handshake concluído: agora vale o timeout de trabalho (20 s) para
        # as chamadas normais. Antes disto o socket fica em 5 s, que é o teto
        # do HANDSHAKE — medido: deixar 20 s aqui fazia a conexão contra uma
        # ponte muda demorar 20.0 s.
        # Boot concluído: elevar para o timeout de trabalho.
        try:
            sock.settimeout(self.timeout)
            conn._config["sync_request_timeout"] = self.timeout
        except Exception:  # noqa: BLE001 — socket já pode estar fechado
            pass
        self._conn, self._mt5 = conn, mt5
        self.ultimo_erro = None
        log.info("ponte ok %s:%s simbolo=%s book=%s",
                 self.host, self.port, self.simbolo, self.com_book)
        return self

    def _conectar_mt5linux(self):
        from mt5linux import MetaTrader5

        try:
            mt5 = MetaTrader5(host=self.host, port=self.port, timeout=self.timeout)
            if not mt5.initialize():
                raise ErroPonte("initialize() falhou via mt5linux")
            if self.simbolo:
                mt5.symbol_select(self.simbolo, True)
                if self.com_book:
                    mt5.market_book_add(self.simbolo)
        except ErroPonte:
            raise
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"mt5linux {self.host}:{self.port}: {e}") from e
        self._mt5 = mt5
        self._conn = getattr(mt5, "container", None)
        log.warning("usando mt5linux (gerencia container); padrao e rpyc")
        return self

    def _fecha_quieto(self):
        """Fecha a conexão RPyC de verdade — e encerra a sessão do MT5.

        VAZAMENTO QUE ISSO CORRIGE (23/11/2026)
            Medido: +107 fds/s no `mt5server.exe`, chegando a 4.179 fds e
            1.374 conexões ESTAB (603 com `Recv-Q > 0`). O servidor passou a
            levar 2.300 ms por chamada contra 10 ms saudável, e a coleta morreu.

            Três defeitos contribuíam:

            1. `getattr(self._mt5, "close", None)` num `Netref` de MÓDULO
               remoto devolve None (módulo não tem `close`). Nada era feito.
               Agora `_mt5` é descartado sem tentar fechá-lo — o que fecha é
               a conexão.

            2. `mt5.initialize()` era chamado em cada reconexão SEM
               `mt5.shutdown()` antes. O MT5 dentro do Wine mantém um IPC por
               sessão inicializada; sem o shutdown, cada reconexão deixava uma
               sessão órfã.

            3. `conn.close()` sozinho deixa o socket em FIN_WAIT até o timeout
               de 60 s. Fechar explicitamente o stream também libera o fd no
               lado do servidor mais rápido.

        Ordem importa: shutdown ANTES de derrubar a conexão (depois dela não
        há mais como falar com o MT5).
        """
        # 1) Encerra a sessão do MT5 usando a conexão AINDA ABERTA.
        mt5 = getattr(self, "_mt5", None)
        if mt5 is not None:
            try:
                mt5.shutdown()
            except Exception:  # noqa: BLE001 — ponte morta: nada a encerrar
                pass

        # 2) Fecha o stream e a conexão RPyC.
        conn = getattr(self, "_conn", None)
        if conn is not None:
            for metodo in ("close",):
                try:
                    fn = getattr(conn, metodo, None)
                    if callable(fn):
                        fn()
                except Exception:  # noqa: BLE001
                    pass
            # `conn.close()` do rpyc fecha o canal mas deixa o socket para
            # coleta do GC. Fechar o stream libera o fd agora.
            try:
                stream = getattr(conn, "_channel", None)
                if stream is not None:
                    s = getattr(stream, "stream", None)
                    if s is not None:
                        s.close()
            except Exception:  # noqa: BLE001
                pass

        self._conn = None
        self._mt5 = None
        self._conv_fn = None

    def fechar(self):
        with self._lock:
            self._fecha_quieto()

    # ------------------------------------------------------ reconexao/backoff
    def reconectar(self, parar: threading.Event | None = None,
                   base=0.5, teto=15.0, tentativas=None):
        """Backoff exponencial. Devolve True quando reconectou.

        O v5 morria mudo quando a ponte caia: o `except` dormia 0.5 s e nada
        reconectava. Aqui a falha e explicita e o backoff e limitado, entao o
        processo continua tentando sem inundar o log.
        """
        limite = tentativas if tentativas is not None else self.tentativas_conexao
        espera = base
        i = 0
        while True:
            if parar is not None and parar.is_set():
                return False
            i += 1
            try:
                self.conectar()
                if i > 1:
                    log.info("reconectado na tentativa %d", i)
                return True
            except ErroPonte as e:
                self.ultimo_erro = str(e)
                log.warning("reconexao %d falhou: %s", i, str(e)[:120])
                if limite and i >= limite:
                    return False
            if parar is not None:
                if parar.wait(espera):
                    return False
            else:
                time.sleep(espera)
            espera = min(espera * 2, teto)

    # -------------------------------------------------------------- leituras
    def _chama(self, nome, *args):
        """Chama `nome` na ponte, preferindo o método RESTRITO.

        ORDEM (01/12/2026): ponte restrita primeiro, módulo remoto depois.
            `bridge/server.py` expõe `exposed_<nome>`, que roda dentro do Wine
            e devolve dado já convertido. A ponte antiga (`SlaveService`) só
            tem o módulo `MetaTrader5` remoto — e cada atributo lido do
            resultado é um round-trip RPyC.

            A escolha é por existência do método exposto, não por try/except:
            mascarar `ErroPonte` aqui confundiria ponte caída com ponte velha.
        """
        if self._mt5 is None:
            raise ErroPonte("sem conexao")
        alvo = self._exposto(nome) or getattr(self._mt5, nome, None)
        if alvo is None:
            raise ErroPonte(f"{nome}: nem exposto nem no modulo remoto")
        try:
            # CHAMADAS DE BOOT COM TETO CURTO (03/12/2026 — medido)
            #   `initialize`, `symbol_select` e `market_book_add` rodam no
            #   `conectar()`, que é justamente o momento em que a ponte
            #   acabou de subir e ainda pode estar lenta. Com o
            #   `sync_request_timeout` de 20 s, uma delas pendurada deixa o
            #   laço parado 20 s (`ciclo=20002.56ms`, medido) e o watchdog
            #   dispara.
            #
            #   Estas três não têm trabalho pesado: respondem em ms quando a
            #   ponte está viva. 5 s é teto generoso e falha rápido quando
            #   não está.
            if nome in _BOOT_RAPIDO and self.timeout > TIMEOUT_HANDSHAKE_S:
                try:
                    self._conn._config["sync_request_timeout"] = (
                        TIMEOUT_HANDSHAKE_S)
                except (AttributeError, TypeError, KeyError):
                    # `_conn` ainda é None nas primeiras chamadas do boot:
                    # nesse caso o `sync_request_timeout` da config do
                    # `connect_stream` (já 5 s) continua valendo — é
                    # exatamente o que se quer.
                    pass
            r = alvo(*args)
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"{nome}: {e}") from e
        return self._desembrulha(r)

    @staticmethod
    def _desembrulha(r):
        """JSON da ponte restrita -> objeto Python.

        A ponte restrita serializa TUDO que é composto em JSON antes de
        atravessar (ver `_plano` em bridge/server.py). Devolver dict ou lista
        cru faz o RPyC entregar um `netref`: dict recusa `.get()` e lista
        custa um round-trip por item — justamente a lentidão que a ponte
        existe para eliminar. `str` atravessa como str; desserializa aqui.
        """
        if isinstance(r, str):
            import json

            try:
                return json.loads(r)
            except (ValueError, TypeError):
                return r
        return r

    def _exposto(self, nome):
        """`root.exposed_<nome>` se a ponte restrita estiver no ar, senão None."""
        if self._conn is None:
            return None
        alvo = getattr(self._conn.root, f"exposed_{nome}", None)
        if alvo is None:
            alvo = getattr(self._conn.root, nome, None)
        return alvo


    def vivo(self) -> bool:
        """Chamada REAL — `isAlive` de socket mente quando o IPC morreu."""
        try:
            if self.com_book and self.simbolo:
                r = self._chama("market_book_get", self.simbolo)
            else:
                r = self._chama("symbol_info_tick", self.simbolo)
            return r is not None
        except ErroPonte:
            return False

    def agora_servidor(self) -> int:
        """Segundo epoch em UTC, do relógio do servidor (ver `exposed_*`).

        NÃO usar `tick()["time"]`: aquele campo é o do ÚLTIMO NEGÓCIO e está
        em UTC. Com o mercado parado ele fica velho, e a janela de ticks cai
        num intervalo vazio — 0 negócios, sem erro (medido 03/12/2026).
        """
        return self._chama("agora_servidor", self.simbolo)

    def posicoes(self, symbol: str | None = None):
        """Posições ABERTAS na corretora (ver `exposed_positions_get`)."""
        return self._chama("positions_get", symbol or self.simbolo)

    def negocios(self, de_epoch_s: int, ate_epoch_s: int,
                 symbol: str | None = None):
        """Negócios FECHADOS no intervalo (ver `exposed_history_deals_get`)."""
        return self._chama("history_deals_get", int(de_epoch_s),
                           int(ate_epoch_s), symbol or self.simbolo)

    def tick(self):
        """Último tick do símbolo, re-selecionando se ele sumiu do Market Watch.

        MEDIDO em 25/11/2026: o notebook reiniciou, o MT5 voltou com o Market
        Watch vazio e `symbol_info_tick("WINZ26")` passou a devolver `None`
        para sempre. A ponte respondia, `terminal_info()` era válido, e a
        coleta ficou 12 h zerada. `symbol_select` só era chamado UMA vez, no
        `conectar()` — depois disso, nada reselecionava.

        Aqui: se vier `None`, tenta o `select` uma vez e reconsulta. Custa uma
        chamada RPyC a mais só quando já está quebrado.
        """
        r = self._chama("symbol_info_tick", self.simbolo)
        if r is None:
            try:
                self._chama("symbol_select", self.simbolo, True)
                r = self._chama("symbol_info_tick", self.simbolo)
            except ErroPonte:
                raise
        return _TickDict(r) if isinstance(r, dict) else r

    def copy_ticks_from(self, from_epoch_s: int, count: int = 2000,
                        flags: int = COPY_TICKS_TRADE,
                        timeout: float | None = None) -> list:
        """Negócios a partir de `from_epoch_s`, medindo o RTT da chamada.

        Devolve lista de tuplas `(time, bid, ask, last, volume, time_msc,
        flags, volume_real)`.

        DUAS PONTES, UM CONTRATO (23/11/2026)
            Ponte NOVA: expõe `exposed_copy_ticks_from`, que já converte o
            ndarray dentro do Wine (evita milhares de round-trips).

            Ponte ANTIGA (binário `mt5server.exe` desatualizado): só tem o
            módulo `MetaTrader5` remoto. Aí o ndarray vem cru e é convertido
            AQUI. Custa N round-trips, mas funciona — e sem isso o coletor
            levantava `ValueError: truth value of an array is ambiguous` e a
            thread do tick morria em loop.

        `timeout` limita A CHAMADA (03/12/2026). Sem ele vale o
        `sync_request_timeout` do cliente, que é longo de propósito para
        operações de trabalho — e foi ele que deixou a thread do tick presa
        20.000 ms quando a ponte ficou muda. Dublês de teste que não aceitam
        o kwarg continuam funcionando: o adaptador só o passa quando a
        fonte os suporta (ver `ler_ticks_janela`).

        `list(r or ())` estava errado para ndarray: o `or` testa o valor
        booleano da array, que é ambíguo com mais de um elemento.
        """
        t0 = time.perf_counter_ns()
        try:
            return self._copy_ticks_duas_pontes(from_epoch_s, count, flags,
                                                timeout=timeout)
        finally:
            self.ultimo_rtt_ns = time.perf_counter_ns() - t0

    #: Pedaço de tempo por chamada de `copy_ticks_range`, em segundos.
    #:
    #: 15 S, NÃO 60 (07/12/2026 — medido ao vivo)
    #:   Com 60 s, a recuperação de uma lacuna de 39 s virava UM pedaço que não
    #:   cabia no `sync_request_timeout` de 20 s do cliente:
    #:
    #:       14:38:29 WARNING recuperacao [1796654250,1796654254] falhou
    #:                apos 20.0s: result expired
    #:
    #:   O gate da ponte estava disposto a esperar 40 s; quem desistia era o
    #:   SOCKET do cliente, com 20. O pedaço não pode passar do menor dos dois.
    #:
    #:   15 s dá folga de 5 s sobre a varredura medida (1 s de intervalo custa
    #:   ~0,2 s no MT5) e mantém a chamada bem abaixo dos 20 s do socket. Uma
    #:   lacuna de 60 s vira 4 pedaços rápidos em vez de 1 que expira.
    JANELA_RANGE_S = 15
    #: MEDIDO 07/12/2026 (o dia em que a recuperação passou a usá-la):
    #:   `copy_ticks_range` VARRE o intervalo e o `ThreadedServer` serializa
    #:   por conexão. Pedir 30 min de fita travou a ponte e o coletor ficou
    #:   esperando atrás da consulta — 454 conexões em 1 min, 16 min de pregão
    #:   perdidos (10:13-10:29). Mais que isso, a recuperação (que roda NO
    #:   pregão) vira carga para a própria coleta que ela existe para salvar.

    #: Teto de pedaços por chamada de `copy_ticks_range`.
    #: 60 s × 30 = 30 min. Acima disso devolve o que tem; quem chamou vê que
    #: a cobertura ficou curta e pede o resto no próximo ciclo.
    PEDACOS_RANGE_MAX = 30

    #: Teto por pedaço. Uma rajada pode ter milhares por segundo; 10.000 é o
    #: mesmo `LOTE_RECUPERACAO` do domínio.
    TICKS_RANGE_MAX = 10_000

    def copy_ticks_range(self, de_epoch_s: int, ate_epoch_s: int,
                         flags: int = COPY_TICKS_TRADE,
                         timeout: float | None = None) -> list:
        """Negócios no intervalo [de, ate), em SEGUNDOS — sem teto de `count`.

        POR QUE NÃO PAGINAR `copy_ticks_from` (07/12/2026 — medido)
            O cursor dele é `from_epoch_s`, com resolução de SEGUNDO. Um
            segundo tem centenas de ticks, então paginar rebobina: a
            tentativa devolveu 9.932 registros num minuto que tem ~8.870.
            Duplica em vez de completar.

        PEDAÇOS DE `JANELA_RANGE_S`
            A ponte expõe `exposed_copy_ticks_range` (varredura real no MT5),
            que é cara. Picar a janela limita o custo por round-trip e deixa
            a recuperação intercalar com os polls. Se um pedaço encher
            `TICKS_RANGE_MAX`, avança para o segundo seguinte do último
            `time_msc` recebido — nada é perdido e nada é duplicado.

        Comprimento zero se a ponte não expõe a função: quem chama trata como
        "sem dado" e declara a lacuna, que é o comportamento honesto.
        """
        if self._conn is None:
            return []
        exposto = getattr(self._conn.root, "exposed_copy_ticks_range", None)
        if exposto is None:
            return []
        de = int(de_epoch_s)
        ate = int(ate_epoch_s)
        t0 = time.perf_counter_ns()
        saida: list = []
        try:
            for _ in range(self.PEDACOS_RANGE_MAX):
                if de >= ate:
                    break
                fim = min(de + self.JANELA_RANGE_S, ate)
                # `permitir_ao_vivo=True` — SIM, E É CERTO (07/12/2026)
                #   Tentei pôr `False` e isso quebraria a recuperação: a
                #   guarda recusa quando há cliente conectado no core, e
                #   DURANTE O PREGÃO sempre há. A recuperação roda no pregão
                #   justamente porque é lá que a lacuna acontece.
                #
                #   A guarda foi feita para VARREDURA MANUAL (auditoria), não
                #   para o caminho de recuperação — que é single-thread, roda
                #   logo após um poll bem-sucedido e é limitado a janelas de
                #   `JANELA_RANGE_S`.
                bruto = exposto(self.simbolo, de, fim, int(flags), True)
                linhas = self._desembrulha(bruto) or []
                # "MT5 OCUPADO" NÃO É LISTA (07/12/2026 — medido)
                #   O gate da ponte devolve
                #       {"erro": "MT5 ocupado: ... não pegou o lock em 15.0s",
                #        "servidor_ocupado": True}
                #   quando outra chamada segura o MT5. Sem este teste, o dict
                #   seguia como se fosse lista de linhas e estourava mais
                #   adiante com "string index out of range" — sintoma que
                #   parecia bug de parsing e é só resposta legítima do gate.
                #
                #   `ErroDeFonte` (e não lista vazia): o buraco continua vivo
                #   para a próxima volta. Devolver `[]` faria o chamador
                #   acreditar que o MT5 não tinha tick ali e declarar lacuna.
                if isinstance(linhas, dict):
                    motivo = str(linhas.get("erro") or linhas)[:160]
                    raise ErroPonte(f"MT5 ocupado: {motivo}")
                if not linhas:
                    de = fim
                    continue
                linhas = sorted(linhas, key=lambda x: int(x[5]))
                saida.extend(linhas)
                # SEGUE DO ÚLTIMO MS, cheio ou não (07/12/2026)
                #   O mesmo segundo que já foi varrido até ali não precisa
                #   ser varrido de novo. Contar só o caso "saturou" é
                #   perda: o teto do servidor corta o segmento e a varredura
                #   nunca enche — 60 s a 450 ticks/s = 27.000 linhas.
                de = max(de + 1, int(linhas[-1][5]) // 1000 + 1)
        finally:
            self.ultimo_rtt_ns = time.perf_counter_ns() - t0
        return saida

    def _copy_ticks_duas_pontes(self, from_epoch_s: int, count: int,  # noqa: PLR0912
                                flags: int, timeout: float | None = None) -> list:
        """Negócios como tuplas, convertidos DENTRO do Wine.

        MEDIDO (23/11/2026, ao vivo contra a ponte antiga)
            copy_ticks_from(500) remoto ..........      3 ms
            iterar 500 ticks campo a campo aqui ... 11.497 ms
            converter os mesmos 500 DENTRO do Wine .     2 ms

        Ou seja: a ponte nunca foi lenta. O `SlaveService` expõe `eval` remoto,
        então `t["last"]` no lado Linux é UMA CHAMADA DE REDE (8 por tick, como
        o `cliente` iterando o ndarray). Pedir 500 ticks custava ~11 s e
        travava o `market_book_get` na fila — daí o bookmap engasgar.

        A correção é não trazer o ndarray: um único `conn.execute` define a
        conversão lá dentro e a lista de tuplas prontas volta de uma vez pelo
        pickle. Custo por poll: ~5 ms em vez de ~11.500 ms.

        Ordem canônica da tupla (a mesma de `bridge/_converte_ticks`):
            (time, bid, ask, last, volume, time_msc, flags, volume_real)
        """
        if self._mt5 is None:
            raise ErroPonte("sem conexao")
        fn = self._conversor_remoto()
        if fn is not None:
            try:
                if timeout is not None:
                    # ASSÍNCRONO COM TETO (03/12/2026 — três quedas medidas)
                    #   `sync_request` não tem teto por chamada: com o
                    #   timeout de 60 s do cliente, a recuperação travava o
                    #   laço por 60.000 ms e a captura parava. `async_`
                    #   devolve na hora um objeto que pode ser esperado com
                    #   prazo — e abandonado sem segurar a thread.
                    async_r = rpyc.async_(fn)(
                        self.simbolo, int(from_epoch_s), int(count),
                        int(flags))
                    # rpyc 6.0.2: `wait()` não recebe prazo — quem define o
                    # teto é `set_expiry`, e `expired` diz se estourou.
                    # (A 1ª versão usou `wait(timeout)` e recebeu
                    # "takes 1 positional argument but 2 were given".)
                    async_r.set_expiry(timeout)
                    # `wait()` LEVANTA `AsyncResultTimeout` quando expira —
                    # não devolve False (verificado na fonte do rpyc 6.0.2).
                    # A 1ª versão testava `if not wait(...)` e depois
                    # `if async_r.expired`, inalcançável.
                    try:
                        async_r.wait()
                    except Exception as exc:      # AsyncResultTimeout
                        raise TimeoutError(
                            f"chamada sem resposta em {timeout:.0f}s") from exc
                    if async_r.expired:
                        raise TimeoutError(
                            f"chamada sem resposta em {timeout:.0f}s")
                    r = async_r.value
                else:
                    r = fn(self.simbolo, int(from_epoch_s), int(count),
                           int(flags))
            except TimeoutError:
                raise
            except Exception as e:  # noqa: BLE001
                raise ErroPonte(f"copy_ticks_from no Wine: {e}") from e
            # `_desembrulha` e NAO `list(...)` (01/12/2026)
            #   A ponte restrita devolve JSON (str). `list("[[1,2],...")`
            #   fatia em CARACTERES: a lista virava ['[','[','1',...] e o
            #   coletor recebia lixo com n campos = 1. Era o que fazia
            #   `n_tick=0` mesmo com a ponte respondendo 200 ticks.
            return self._desembrulha(r) or []
        # Sem conversão remota (ponte de teste): traz o array e converte aqui.
        try:
            arr = self._mt5.copy_ticks_from(self.simbolo, int(from_epoch_s),
                                            int(count), int(flags))
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"copy_ticks_from: {e}") from e
        if arr is None:
            return []
        saida = []
        for t in arr:
            try:
                if isinstance(t, dict):
                    saida.append((int(t["time"]), float(t["bid"]), float(t["ask"]),
                                  float(t["last"]), float(t["volume"]),
                                  int(t["time_msc"]), int(t["flags"]),
                                  float(t["volume_real"])))
                elif isinstance(t, (tuple, list)):
                    # Ponte de teste devolve tuplas prontas (ordem canônica).
                    saida.append(t)
                else:
                    # numpy void record do MT5 real
                    saida.append((int(t["time"]), float(t["bid"]), float(t["ask"]),
                                  float(t["last"]), float(t["volume"]),
                                  int(t["time_msc"]), int(t["flags"]),
                                  float(t["volume_real"])))
            except (ValueError, KeyError, TypeError, IndexError):
                continue
        return saida

    #: Faz a chamada E a conversão DENTRO do Wine, numa só ida e volta.
    #:
    #: ANTES: `mt5.copy_ticks_from(...)` devolvia o ndarray pela rede e a
    #: conversão era um SEGUNDO round-trip (`_wbl_converte(arr)`). O array
    #: atravessava a rede duas vezes — e num pico de mercado o lote cresce,
    #: a serialização demora e a thread fica pendurada em `sync_request`
    #: (medido: stack parada em `rpyc sync_request` por 25 s). Sintoma:
    #: ~200-1500 negócios e depois NADA, sem erro e sem morrer.
    #:
    #: AGORA: um `execute` define a função que chama o MT5 e devolve as tuplas
    #: prontas. O ndarray nunca cruza a rede.
    _CONV_FONTE = (
        "def _wbl_ticks(symbol, desde, count, flags):\n"
        "    import MetaTrader5 as mt5\n"
        "    ticks = mt5.copy_ticks_from(symbol, int(desde), int(count), int(flags))\n"
        "    if ticks is None:\n"
        "        return []\n"
        "    out = []\n"
        "    for t in ticks:\n"
        "        try:\n"
        "            out.append((int(t['time']), float(t['bid']), float(t['ask']),\n"
        "                        float(t['last']), float(t['volume']),\n"
        "                        int(t['time_msc']), int(t['flags']),\n"
        "                        float(t['volume_real'])))\n"
        "        except TypeError:\n"
        "            out.append(t)   # ja veio em tupla (ponte de teste)\n"
        "    return out\n"
    )

    def _conversor_remoto(self):
        """Função `(symbol, desde, count, flags) -> [(8 campos)]` roda no Wine.

        Definida uma vez por conexão. Devolve None se não der para instalar —
        quem chama trata como "sem dado", sem exceção.
        """
        if getattr(self, "_conv_fn", None) is not None:
            return self._conv_fn
        if self._conn is None:
            return None
        # Ponte RESTRITA: `exposed_copy_ticks_from` já converte dentro do Wine
        # e é UM round-trip. Não precisa instalar nada — é estritamente melhor
        # que `execute`, e é a razão de a ponte restrita não precisar de RCE.
        if getattr(self, "_restrita", False):
            exposto = getattr(self._conn.root, "exposed_copy_ticks_from", None)
            if exposto is not None:
                self._conv_fn = exposto
                return exposto
        # Ponte de teste (ou mock) pode não expor `execute`/`namespace`.
        # Nesse caso não há conversão remota: quem chama usa o caminho local.
        if not hasattr(self._conn, "execute") or not hasattr(self._conn, "namespace"):
            return None
        try:
            self._conn.execute(self._CONV_FONTE)
            fn = self._conn.namespace["_wbl_ticks"]
        except Exception:  # noqa: BLE001
            return None
        self._conv_fn = fn
        return fn

    def book_bruto(self):
        """Livro L2 como lista de `(tipo, preco, volume)`.

        PONTE NOVA: `exposed_market_book_get` devolve tuplas prontas numa
        chamada só. PONTE ANTIGA (`SlaveService`): só existe
        `mt5.market_book_get`, que devolve ndarray — 3 round-trips por nível
        ao iterar. Com 10 níveis é aceitável (medido 79 ms), mas evitável.

        A distinção é por existência do método, não por exceção: engolir
        `ErroPonte` aqui mascararia ponte caída como "ponte antiga".
        """
        if self._mt5 is None:
            raise ErroPonte("sem conexao")
        exposto = getattr(self._mt5, "market_book_get", None)
        try:
            if exposto is not None:
                # `_desembrulha`: a ponte restrita devolve o livro como JSON;
                # sem isto chegaria string e o chamador iteraria caracteres.
                return self._desembrulha(exposto(self.simbolo))
        except Exception:  # noqa: BLE001 — exposto existe mas falhou: cai no bruto
            pass
        try:
            return self._mt5.market_book_get(self.simbolo)
        except Exception as e:  # noqa: BLE001
            raise ErroPonte(f"market_book_get: {e}") from e

    def book(self):
        """Book normalizado: (bid, ask, ladder).

        Devolve os 10 niveis como [(lado, preco_int, volume_int)] com bid
        primeiro (melhor para o pior) e depois ask (melhor para o pior). Um
        book sem os dois lados e None: mid sem bid E ask nao existe — e o
        estrategia.js exigia os dois antes de aceitar um snapshot.
        """
        b = self.book_bruto()
        if not b:
            return None
        bids = []
        asks = []
        for x in b:
            # Dois formatos: ndarray do MT5 (`x.type`, `x.price`, `x.volume`)
            # ou tupla de `exposed_market_book_get` (`(tipo, preco, volume)`).
            if isinstance(x, (tuple, list)) and len(x) >= 3:
                tipo, preco, vol = int(x[0]), int(round(x[1])), int(x[2])
            else:
                tipo = int(x.type)
                preco = int(round(x.price))
                vol = int(x.volume)
            if tipo == LADO_BID:
                bids.append((LADO_BID, preco, vol))
            elif tipo == LADO_ASK:
                asks.append((LADO_ASK, preco, vol))
        if not bids or not asks:
            return None
        bids.sort(key=lambda t: -t[1])   # bid: maior primeiro (melhor)
        asks.sort(key=lambda t: t[1])    # ask: menor primeiro (melhor)
        melhor_bid = bids[0][1]
        melhor_ask = asks[0][1]
        # book cruzado e dado invalido; mid negativo nao pode entrar em zona
        if melhor_bid >= melhor_ask:
            return None
        return melhor_bid, melhor_ask, bids + asks

    def ordem_habilitada(self) -> bool:
        return os.getenv("MT5_ALLOW_TRADING", "0") == "1"

    def envia_ordem(self, etapa, direcao, volume, preco, simbolo=None,
                    magic=None, ident=None):
        """TRADE_ACTION_DEAL. Recusa se MT5_ALLOW_TRADING != 1.

        O modo real confirmado pelo operador liga a INTENCAO; esta variavel
        liga a CAPACIDADE. Duas travas porque uma ordem enviada nao volta.
        """
        if not self.ordem_habilitada():
            raise ErroPonte("MT5_ALLOW_TRADING != 1: envio de ordem bloqueado")
        sym = simbolo or self.simbolo
        tipo = 0 if direcao > 0 else 1  # ORDER_TYPE_BUY / ORDER_TYPE_SELL
        req = {
            "action": 1,               # TRADE_ACTION_DEAL
            "symbol": sym,
            "volume": float(volume),
            "type": tipo,
            "price": float(preco),
            "deviation": 20,
            "magic": int(magic or 20261118),
            # `ident` quando existir: é o que permite reencontrar esta ordem
            # no histórico da corretora. Sem ele, o comentário genérico
            # `a9-entrada` não distingue duas entradas da mesma sessão.
            "comment": (str(ident)[:31] if ident else f"a9-{etapa}"),
            "type_time": 0,            # ORDER_TIME_GTC
            "type_filling": 2,         # ORDER_FILLING_IOC
        }
        r = self._chama("order_send", req)
        # Ponte restrita devolve dict; ponte antiga devolve objeto do MT5.
        # Normalizar AQUI evita que o chamador tenha de saber qual ponte está
        # no ar — e o log de auditoria precisa do mesmo campo nos dois casos.
        if isinstance(r, dict):
            log.info("ordem %s retcode=%s", etapa, r.get("retcode"))
        else:
            log.info("ordem %s retcode=%s", etapa, getattr(r, "retcode", r))
        return r

    def envia_ordem_crua(self, request: dict):
        """`order_send` com o PAYLOAD PRONTO (03/12/2026 — achado K1).

        POR QUE EXISTE SEPARADO DE `envia_ordem`
            `envia_ordem` monta um `TRADE_ACTION_DEAL` NOVO a partir de
            (etapa, direcao, volume, preco) — é a abertura, não o fechamento.
            Ela nunca põe o campo `position`, que é justamente o que faz o MT5
            FECHAR uma posição em vez de abrir a contrária.

            O zeramento de emergência (`aplicacao/emergencia.py`) já monta o
            payload completo com `position=ticket`. Passar aquilo por
            `envia_ordem` abriria posição no sentido oposto. Daí este caminho
            separado: payload cru, sem reinterpretação.

        A checagem de `MT5_ALLOW_TRADING` continua AQUI também. O fechamento
        de emergência não é exceção: se a capacidade está desligada, nada sai
        — e o guardião registra que não conseguiu zerar.
        """
        if not self.ordem_habilitada():
            raise ErroPonte("MT5_ALLOW_TRADING != 1: envio de ordem bloqueado")
        r = self._chama("order_send", request)
        if isinstance(r, dict):
            log.info("ordem crua retcode=%s (position=%s)",
                     r.get("retcode"), request.get("position"))
        else:
            log.info("ordem crua retcode=%s (position=%s)",
                     getattr(r, "retcode", r), request.get("position"))
        return r
