"""Wiring — monta adaptadores concretos e injeta nas portas da aplicação.

ESTE É O ÚNICO ARQUIVO QUE SABE "MT5", "POSTGRES" E "WEBSOCKET" AO MESMO TEMPO.
Se um dia o projeto trocar de corretora, é aqui que muda a peça — a regra e
os casos de uso não são tocados.

MONTAGEM
    FonteMT5 ──┐
               ├─> ColetarSnapshot ──> EstadoDeMercado + SessaoA9
    EstadoDeMercado ─┘                    │
                                          ├─> DecidirEntrada(executor=ExecutorMT5)
                                          ├─> LigarPonta(coletor, leitor)
                                          ├─> TratarComando
                                          └─> PublicadorWS(montar_estado)
    GravadorPostgres <- book/tick/agregado/decisões
"""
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
    """Tudo montado e pronto para o loop. Nenhum I/O aconteceu ainda."""

    config: Config
    estado: EstadoDeMercado
    sessao: SessaoA9
    coletar: ColetarSnapshot
    decidir: DecidirEntrada
    comandos: TratarComando
    #: Onde a captura parou, persistido (05/12/2026). `None` = só memória.
    cobertura: object = field(default=None)
    # Ligar/parar a leitura do MT5 (abre/fecha o coletor e autoriza a regra).
    # `None` só numa `Aplicacao` construída à mão sem fonte.
    ponta: LigarPonta | None = None
    provedor_estado: object = field(default=None)
    gravador: RepositorioDeBook | None = None
    gravador_decisoes: RepositorioDeTrades | None = None
    fonte_book: FonteDeMercado | None = None
    fonte_tick: FonteDeMercado | None = None
    publicador: PublicadorDeEstado | None = None
    leitor: LeitorDeHistorico | None = None
    executor: ExecutorDeOrdem | None = None
    # Dono das threads de leitura. Construído AQUI: o entrypoint não monta
    # peças, só liga e desliga (era `from compat.coletor import Coletor`).
    coletor: object | None = None
    # GUARDIÃO DE RISCO (02/12/2026)
    #   Era uma camada construída, testada e DESLIGADA: `grep guardiao
    #   wiring.py` devolvia vazio, então nenhum limite era avaliado e a
    #   entrada nunca era bloqueada. Aqui ele passa a rodar no ciclo e
    #   `decidir` consulta `permitido` antes de abrir posição.
    guardiao: object | None = None

    # ---------------------------------------------------------- commandos
    def tratar_cmd(self, msg: dict) -> dict:
        """Ponto único de comando do app (o servidor WS chama isto)."""
        return self.comandos.executar(msg)

    # -------------------------------------------------------- ponta/leitura
    def idade_dado_s(self) -> float | None:
        """Há quantos segundos o último dado chegou. `None` = não sei.

        `None` não é zero: sem snapshot não há como saber a idade, e o risco
        trata isso como dado ausente (bloqueia entrada). Antes de a coleta
        produzir o primeiro snapshot, não se entra — que é o certo.
        """
        with self.estado.lock:
            snap = self.estado.snapshot
        if snap is None or getattr(snap, "t_recv_ns", None) is None:
            return None
        return max(0.0, (time.monotonic_ns() - snap.t_recv_ns) / 1e9)

    def tem_ordem_indeterminada(self) -> bool:
        """Há ordem cujo resultado é desconhecido? Bloqueia novas entradas.

        A fonte é a sessão (`estado_indeterminado`), preenchida pela
        reconciliação e pela revisão de boot. Consultar aqui evita que a
        regra abra posição em cima de uma ordem que pode ter executado.
        """
        return getattr(self.sessao, "estado_indeterminado", None) is not None

    def _marca_fluxos(self) -> tuple:
        """(t_recv_ns do book, contador de tick) — o que diz "chegou dado"."""
        with self.estado.lock:
            snap = self.estado.snapshot
            book = snap.t_recv_ns if snap is not None else None
            # `n_tick` já existe no estado; usar o contador evita campo novo
            # e captura tick repetido do mesmo preço (que o `t_recv_ns` do
            # snapshot não capturaria).
            tick = self.estado.n_tick
        return book, tick

    def leitura_muda(self, pausa_s: float | None = None) -> dict:
        """A ponte diz "ligada" mas o dado parou? Olha BOOK e TICK separados.

        BUG QUE ISTO CORRIGE (medido em 20/11)
            Antes devolvia um único bool, olhando só `estado.snapshot` (BOOK).
            Se o book parasse e os ticks continuassem chegando, a resposta era
            `True` e o `main` fechava a ponta INTEIRA — matando também a fita,
            que estava funcionando. Foi assim que 19/11 ficou com 821 snapshots
            de book em 7 h enquanto a fita tinha 18 mil ticks no mesmo período.

        O QUE DEVOLVE
            {"book": bool, "tick": bool, "qualquer": bool, "algum": bool}
              book/tick : o fluxo parou?
              qualquer  : ALGUM fluxo parou (recuperação parcial)
              algum     : TODOS pararam (fechar de fato)

            O chamador decide: `algum` -> fecha; `qualquer` -> mantém lendo o
            que funciona e reassina só o que caiu.

        POR QUE NÃO RETORNAR BOOL
            Um bool força a decisão mais grosseira (fecha tudo). Com dois
            campos o `main` pode escolher, e o teste consegue distinguir
            "caiu o book" de "caiu a fita" — que é o que precisa ser provado.
        """
        if self.sessao.ponte != "ligada":
            return {"book": False, "tick": False, "qualquer": False, "algum": False}

        pausa_s = 2.0 if pausa_s is None else pausa_s

        b_depois, t_depois = self._marca_fluxos()
        if pausa_s <= 0:
            # MODO SEM DORMIR (02/12/2026) — o que o laço usa.
            #
            # O BUG: esta função dormia `time.sleep(2.0)` para comparar dois
            # instantes. O `main` a chamava a cada 2 s via `to_thread`, então
            # o laço ESPERAVA 2 s para receber a resposta, a cada 2 s.
            # Medido: o laço fazia 24 voltas em 12 s em vez de 119, e o maior
            # intervalo entre voltas era 2,10 s — exatamente o valor que o
            # watchdog (recém-instalado) passou a acusar.
            #
            # O laço JÁ tem esses dois instantes: ele chamou esta função na
            # volta anterior. Basta guardar a marca, não dormir de novo.
            # Em modo `pausa_s <= 0` comparamos com a amostra da chamada
            # anterior; a primeira chamada só registra e não opina.
            with self.estado.lock:
                antes = self._marca_anterior
                self._marca_anterior = (b_depois, t_depois, time.time())
            if antes is None:
                return {"book": False, "tick": False,
                        "qualquer": False, "algum": False}
            b_antes, t_antes, t_antes_s = antes
            if time.time() - t_antes_s < pausa_s:
                # Chegou cedo demais para um veredito: ainda não deu tempo
                # de o fluxo mostrar vida no intervalo pedido.
                return {"book": False, "tick": False,
                        "qualquer": False, "algum": False}
        else:
            b_antes, t_antes = self._marca_fluxos()
            time.sleep(pausa_s)

        def _parou(antes, depois, iam):
            if antes is None:
                # nunca chegou: só conta como parado se as threads já tentam
                return depois is None and time.time() - self.estado.inicio > pausa_s * 2
            return depois == antes

        book_mudo = _parou(b_antes, b_depois, True)
        tick_mudo = _parou(t_antes, t_depois, True)

        return {"book": book_mudo, "tick": tick_mudo,
                "qualquer": book_mudo or tick_mudo,
                "algum": book_mudo and tick_mudo}


    # ------------------------------------------------------------ estado
    def snapshot_estado(self) -> dict:
        """Dict do contrato do WS. Lê memória; nunca toca banco nem ponte."""
        with self.estado.lock:
            snap = self.estado.snapshot
        # Ponte e regra viram "ligado" no MESMO push: `abrir()` fica com a
        # autorização pendente quando ainda não há dia, e é aqui (antes de
        # fotografar a sessão) que ela é aplicada se o dia já chegou.
        if self.ponta is not None:
            self.ponta.armar_pendente()
        e = self.sessao.estado()
        # Retrato da microestrutura: cópia barata (o cálculo já aconteceu no
        # `empurra_tick`/`empurra_snapshot`). Ver `dominio/rastreador.py`.
        micro = (self.estado.micro.leitura().como_dict()
                 if getattr(self.estado, "micro", None) is not None else None)

        # TICKS FORA DE ORDEM NO CONTRATO (04/12/2026 — achado N2)
        #   O contador existe para o operador saber que faltou dado. Contar
        #   sem publicar é o mesmo que não contar: vai no bloco `arquivo`,
        #   que é o retrato do caminho de gravação — o mesmo lugar em que o
        #   tick seria escrito.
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
            # Saúde do laço, vista de FORA dele (thread do watchdog).
            # Dentro do contrato porque o painel precisa distinguir
            # "mercado parado" de "core travado" — foi essa ambiguidade que
            # deixou 130.520 ticks parados parecendo normal em 23/11.
            watchdog=self.watchdog.stats() if self.watchdog is not None else None,
            volume_agressao=self.sessao.volume_agressao(),
            microestrutura=micro,
            # Risco publicado: o operador precisa saber POR QUE não entra.
            # Antes a camada existia e nada aparecia na tela.
            risco=(self.guardiao.decisao if self.guardiao is not None
                   else None),
            # Volume DISCRETO por segundo: cada coluna do bookmap pega o seu.
            # `volume_agressao` (janela de 30 s) continua no frame para o
            # painel; o bookmap usa este.
            vol_por_segundo=self.coletar.vol_agressivo_recente(),
        )

    def _ciclo_percentil(self, q: float) -> float | None:
        """Percentil do ciclo a partir da janela móvel (~30 s).

        O laço roda a 10 Hz com orçamento de 100 ms. `_ciclo_ms` de um instante
        não diz se o sistema está saudável: sem a cauda, um p95 de 90 ms passa
        despercebido num frame que mostra "22 ms".

        Cópia da janela antes de ordenar: `sorted` sobre o deque direto
        funcionaria, mas a cópia deixa explícito que o deque não é mutado.
        """
        with self._lock_ciclos:
            amostras = sorted(self._ciclos_ms)
        if not amostras:
            return None
        idx = min(int(len(amostras) * q), len(amostras) - 1)
        return round(amostras[idx], 2)

    _ciclo_ms: float = 0.0
    _ciclos: int = 0
    #: Ticks descartados por `t_recv_ns` fora de ordem (04/12/2026 — N2).
    #:
    #: Não é erro: descartar é a política de backpressure. Mas sem contar,
    #: o dado some sem rastro e o operador não sabe que faltou.
    #: `arquiva()` incrementa; o estado publicado expõe o número.
    ticks_fora_de_ordem: int = 0
    #: Janela móvel dos últimos ciclos (~30 s a 10 Hz). `deque(maxlen=)` em
    #: vez de lista: descarta o mais antigo em O(1).
    _ciclos_ms: deque[float] = field(default_factory=lambda: deque(maxlen=300))
    #: `ciclo()` escreve na thread principal; `snapshot_estado()` LÊ na thread
    #: do `asyncio.to_thread` (ver `servidor_ws._push`). Deque não é seguro
    #: para `sorted()` concorrente com `append()` — o lock é o que impede
    #: `RuntimeError: deque mutated during iteration` num frame.
    _lock_ciclos: threading.Lock = field(default_factory=threading.Lock)
    #: `Watchdog` do laço, injetado pelo `main`. None em testes e no replay.
    watchdog: object | None = None
    #: Amostra da checagem anterior de `leitura_muda` em modo sem dormir.
    _marca_anterior: tuple | None = None

    # ------------------------------------------------------------- ciclo
    def ciclo(self) -> dict | None:
        """Um passo: memória -> sessão -> (real) ordem -> arquivo.

        CUSTO REAL, MEDIDO (02/12/2026)
            O comentário antigo dizia "custo dominante é o zigzag sobre o dia".
            Medindo, era falso: `_recalcula()` custa 0,12 ms com 50.000 mids.
            O custo estava em `repoe_agressao` (8,31 ms de 22,9 ms do ciclo),
            chamando `.timestamp()` 40.000 vezes por ciclo — corrigido, hoje
            ~2,2 ms. Ver o comentário em `coletar_snapshot.repoe_agressao`.

        Nada aqui bloqueia em I/O, e o ciclo cabe no período de 100 ms.
        """
        ini = time.perf_counter()
        self.coletar.repoe_agressao()

        # ─── RISCO AVALIADO ANTES DE QUALQUER DECISÃO (02/12/2026) ────────
        #   Roda ANTES de `decidir.executar()` porque pode zerar posição: se a
        #   perda estourou, a ordem de fechamento tem de sair neste ciclo.
        #
        #   O `main` TAMBÉM chama `talvez_avaliar` antes do portão de
        #   `n_snap == 0` (03/12/2026): sem snapshot o ciclo não chega aqui, e
        #   o guardião ficaria cego com o book caído. O `talvez_avaliar` é
        #   idempotente por intervalo — chamar duas vezes na mesma volta não
        #   consulta a ponte duas vezes.
        if self.guardiao is not None:
            try:
                self.guardiao.talvez_avaliar(
                    idade_dado_s=self.idade_dado_s(),
                    tem_indeterminada=self.tem_ordem_indeterminada(),
                    # Perdas seguidas: contadas na sessão a cada operação
                    # fechada (02/12/2026). Antes o campo existia no limite e
                    # ninguém o alimentava, então a pausa nunca disparava.
                    perdas_consecutivas=getattr(
                        self.sessao, "perdas_consecutivas", 0),
                )
            except Exception as e:  # noqa: BLE001
                # Risco que levanta não pode derrubar a coleta. Mas também
                # não pode passar em silêncio: a entrada fica bloqueada
                # porque `permitido` continua no último valor conhecido.
                log.error("[risco] avaliacao falhou: %s", e)

        evento = self.decidir.executar()
        if evento is not None:
            self._arquiva_decisao(evento)
        self._ciclo_ms = (time.perf_counter() - ini) * 1000
        self._ciclos += 1
        # Percentis do ciclo: `_ciclo_ms` era medido desde sempre e só saía
        # num log a cada 30 s. Sem distribuição, não se sabe se "22 ms" é o
        # típico ou a cauda — e a decisão de arquitetura (threads? processos?)
        # era tomada no escuro. Medir sem publicar é o mesmo que não medir.
        with self._lock_ciclos:
            self._ciclos_ms.append(self._ciclo_ms)
        return evento

    def _arquiva_decisao(self, evento: dict) -> None:
        if self.gravador_decisoes is not None:
            self.gravador_decisoes.gravar_evento(evento)

    def arquiva(self) -> None:
        """Empurra o que acabou de ser lido para o gravador. Último passo.

        FILA DE SNAPSHOTS, NÃO SÓ O CORRENTE (bug de 23/11/2026)
            Antes gravava apenas `estado.snapshot` — o ÚLTIMO. Mas o
            `ThreadBook` lê a ~10 Hz e `arquiva()` roda a cada 200 ms no laço
            do `main`: os snapshots intermediários eram SOBRESCRITOS antes de
            serem gravados.

            Medido ao vivo: n_snap=7.482 em memória, 2.280 gravados, 345
            distintos no banco. Perda de ~95%. O heatmap recebia uma linha a
            cada ~2 s em vez de 10/s — daí os degraus planos.

            Agora o coletor mantém uma fila e `arquiva()` drena TODA ela.
        """
        if self.gravador is None:
            return
        for snap in self.coletar.drenar_snapshots():
            self.gravador.gravar_book(snap)
        with self.estado.lock:
            ticks = list(self.estado.ticks)
        for tk in ticks:
            # CHAVE SÓ PELO RELÓGIO MONOTÔNICO LOCAL (auditoria 01/12/2026)
            #
            #   Antes: `(tk.time_msc, tk.t_recv_ns)`, comparado
            #   LEXICOGRAFICAMENTE. `time_msc` vem do servidor e pode saltar
            #   (drift do broker, reancoragem em mt5.py, virada de dia). Um
            #   único tick com `time_msc` adiantado empurrava a chave para
            #   frente e TODO tick seguinte do dia caía no `continue` — perda
            #   silenciosa até o fim da sessão, sem erro no log. É a forma
            #   exata do incidente de 23/11.
            #
            #   `t_recv_ns` é `perf_counter_ns()` do processo: monotônico,
            #   sem saltos. Deduplica o que precisa (o mesmo tick entrando
            #   duas vezes no buffer) e nunca descarta em bloco.
            #
            # TICK FORA DE ORDEM É CONTADO (04/12/2026 — achado N2)
            #   Descartar continua sendo a política certa (backpressure que
            #   descarta, não bloqueia — AGENTS.md). O que faltava era
            #   CONTAR: um tick com `t_recv_ns` menor some e nada registra,
            #   então o operador não tem como saber que faltou dado.
            #
            #   Contador, não linha de erro: `estado.erros` tem teto de 20 e
            #   aparece no dashboard; uma rajada invertida entupiria a lista
            #   e esconderia os erros verdadeiros.
            if tk.t_recv_ns <= getattr(self, "_ultimo_tick_arq", -1):
                self.ticks_fora_de_ordem += 1
                continue
            self._ultimo_tick_arq = tk.t_recv_ns
            self.gravador.gravar_tick(tk)
        for a in self.coletar.drenar_agregados(int(time.time()) - 2):
            self.gravador.gravar_agregado(a)


def montar(config: Config, *, com_banco: bool = True,
           com_websocket: bool = True) -> Aplicacao:
    """Composition root. Não conecta em nada — só constrói."""
    from ..adaptadores.coletor import Coletor
    from ..adaptadores.mt5 import ExecutorMT5, FonteMT5
    from ..adaptadores.postgres import GravadorPostgres, LeitorPostgres
    from ..adaptadores.websocket import PublicadorWS
    from .revisao_intencoes import _revisa_intencoes_pendentes

    estado = EstadoDeMercado(config.simbolo)
    # LATÊNCIA DE EXECUÇÃO (07/12/2026 — medido, nunca foi passada)
    #
    #   `SessaoA9` aceita `latencia_execucao_ms`, e o default é 0 — que preenche
    #   a ordem no PREÇO DE SINAL, isto é, no **mid**. O mid não é preço
    #   tocável: numa venda, o book oferece o BID, que fica ~2,5 pts abaixo.
    #
    #   Medido em 08/12, trade real de 09:46:32 (venda):
    #       book   bid 167.500 / ask 167.505   (spread 5)
    #       mid    167.502,5
    #       entrada registrada  167.497,5   <- 5 pts abaixo do mid
    #
    #   Cada trade ganhava ~2,5 pts fictícios (68 trades -> ~170 pts de
    #   vantagem que o mercado nunca ofereceu). O custo de `CUSTO` já contém o
    #   spread, mas a ENTRADA do mid é benefício separado e não modelado.
    #
    #   100 ms é o valor que o próprio docstring de `_procura_entrada` usa como
    #   exemplo e o mínimo realista: a ordem sai, volta, e só então preenche no
    #   `ask` (compra) ou `bid` (venda) DO INSTANTE DE EXECUÇÃO.
    # ─── ESCOLHA DA ESTRATÉGIA (09/12/2026) ────────────────────────────
    #   `WBL_ESTRATEGIA=nenhuma` roda COLETA PURA: o coletor grava tick/book,
    #   publica estado no WS e NÃO decide trade nenhum. A sessão vira
    #   `EstrategiaNula`, que implementa tanto a interface nova (`on_tick`,
    #   `passo`) quanto a antiga (`empurra_tick`, `empurra_snapshot`,
    #   `repoe_agressao`) — por isso nada mais no coletor precisa mudar.
    #
    #   O default continua `"a9"`: o comportamento medido não muda por
    #   acidente.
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
    # DIÁRIO DE INTENÇÕES (02/12/2026, P0.1)
    #   Persiste a intenção ANTES do envio, para sobreviver a crash entre
    #   enviar e receber a resposta. Fica ao lado do estado do processo, não
    #   no volume do banco: é registro de execução, não dado de mercado.
    from ..infra.diario_intencoes import DiarioDeIntencoes

    diario = DiarioDeIntencoes(config.caminho_intencoes)
    decidir = DecidirEntrada(sessao, diario=diario)

    app = Aplicacao(config=config, estado=estado, sessao=sessao,
                    coletar=coletar, decidir=decidir,
                    comandos=TratarComando(sessao))

    # Duas conexões, duas threads: RPyC serializa request/response por conexão.
    app.fonte_book = FonteMT5(config.mt5_host, config.mt5_port, config.simbolo,
                              com_book=True)
    app.fonte_tick = FonteMT5(config.mt5_host, config.mt5_port, config.simbolo,
                              com_book=False)
    app.coletor = Coletor(config.simbolo, fonte_book=app.fonte_book,
                          fonte_tick=app.fonte_tick, coletar=coletar,
                          sessao=sessao)

    # ─── GUARDIÃO DE RISCO (02/12/2026) ──────────────────────────────────
    #   Criado ANTES do desvio por banco: a proteção não pode depender de
    #   haver banco. Construído só no ramo `com_banco` do wiring original,
    #   ficava `None` quando a app subia sem banco — e `decidir` não
    #   bloqueava nada.
    #
    #   Quando não há executor ligado ainda, `posicoes()` indisponível faz o
    #   risco tratar como "P&L desconhecido" e BLOQUEAR entrada. É o certo.
    from ..aplicacao.guardiao_risco import GuardiaoDeRisco

    # UMA instância do executor, não duas (auditoria de instanciação,
    # 03/12/2026). `ExecutorMT5` é stateless hoje, então duas instâncias sobre
    # a mesma fonte não causam race — mas no dia em que ele ganhar estado
    # (contador de ordens, cache de posição), guardião e decisão divergiriam
    # em silêncio.
    executor = ExecutorMT5(app.fonte_tick)
    app.guardiao = GuardiaoDeRisco(
        executor,
        symbol=config.simbolo,
        escopo="nosso",
    )
    app.decidir.risco = app.guardiao

    # CAPACIDADE PUBLICADA (03/12/2026 — achado K3)
    #   A sessão não tem o adaptador, então não sabe sozinha se consegue
    #   transmitir. Aqui é o único ponto que tem os dois em mãos.
    #
    #   Sem isto, `ligar("real","CONFIRMO")` virava `real` com
    #   `MT5_ALLOW_TRADING=0`, o adaptador recusava toda ordem e o painel
    #   dizia "operando".
    try:
        sessao.capacidade_execucao = executor.capacidade()
    except Exception as e:  # noqa: BLE001
        # Não saber NÃO é "desligado": `None` publica como desconhecido.
        log.warning("[wiring] capacidade do executor indisponivel: %s", e)
        sessao.capacidade_execucao = None

    if not com_banco:
        # Sem banco não há histórico para semear; a ponta ainda pode abrir.
        app.ponta = LigarPonta(sessao, app.coletor)
        app.comandos.ponta = app.ponta
        app.provedor_estado = app.snapshot_estado
        return app

    # MESMA instância do guardião (era `ExecutorMT5(...)` de novo aqui).
    app.decidir.executor = executor

    # ─── GUARDIÃO DE RISCO LIGADO (02/12/2026) ────────────────────────────
    #   Antes isto não existia: a camada estava testada e DESLIGADA, então
    #   nenhum limite era avaliado e a entrada nunca era bloqueada.
    #
    # ─── REVISÃO DE INTENÇÕES PENDENTES NO BOOT (02/12/2026, P0.1) ─────────
    #
    #   Se o processo morreu entre o envio e a resposta, o diário tem uma
    #   intenção `criada` ou `indeterminada` e a corretora PODE estar
    #   posicionada. Sem esta revisão o sistema volta a procurar sinal novo,
    #   achando que está zerado.
    #
    #   O que faz, e o que NÃO faz:
    #     - consulta `positions_get` e compara com o que o diário esperava;
    #     - havendo divergência, NÃO envia ordem nenhuma (nem de correção):
    #       só marca `estado_indeterminado` para o operador decidir.
    #
    #   Reenviar automaticamente seria pior: com resultado desconhecido, o
    #   retry pode DUPLICAR a posição. Corrigir exposição se decide olhando,
    #   não adivinhando.
    _revisa_intencoes_pendentes(app)
    gravador = GravadorPostgres(config.simbolo, dsn_url=config.dsn)
    app.gravador = gravador          # porta RepositorioDeBook
    app.gravador_decisoes = gravador  # porta RepositorioDeTrades
    app.leitor = LeitorPostgres(config.dsn)
    # PASSADO -> APP. `LeitorPostgres` já existia, mas só servia para semear o
    # zigzag da regra; o gráfico não tinha como pedir o histórico. Agora o app
    # manda `{"cmd":"historico"}` e recebe candles prontos, sem nunca abrir
    # conexão com o Postgres (a regra "app não fala com banco" continua valendo).
    from ..adaptadores.historico import LeitorHistorico
    app.comandos.historico = LeitorHistorico(config.dsn)
    app.provedor_estado = app.snapshot_estado

    # "Ligar" é abrir a leitura do MT5: as conexões e as duas threads. O
    # histórico é buscado na hora (callable), nunca aqui — `montar()` não I/O.
    leitor = app.leitor
    simbolo = config.simbolo
    # ONDE A CAPTURA PAROU, PERSISTIDO (05/12/2026)
    #   Sem isto, um SIGKILL zerava `CursorDeRecuperacao.ultimo_coberto_s` e
    #   o furo entre a última linha gravada e a abertura não era recuperado
    #   por ninguém. Anexado ao `coletar` (não ao `Coletor`) porque é o
    #   `ThreadTick` que recebe esse objeto e sabe o relógio do servidor.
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
