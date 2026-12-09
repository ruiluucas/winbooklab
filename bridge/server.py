#!/usr/bin/env python3
"""server.py — servidor RPyC da ponte MT5 (roda DENTRO do Wine/Proton).

Este arquivo e o equivalente em fonte do `mt5server.exe` (PyInstaller). Rodar
este `.py` com o Python nativo do Wine nao e confiavel: o Python do Wine raramente
esta instalado. Na pratica o binario lançado pela ponte e o `mt5server.exe`
(que e este mesmo servico empacotado), invocado assim:

    wine mt5server.exe -p 18812

Por que RPyC e nao um protocolo proprio
---------------------------------------
RPyC serializa qualquer objeto Python com pickle e executa codigo remoto
(`conn.eval`, `conn.execute`). Nao existe cliente RPyC em Rust/Go e reimplementar
o protocolo seria inviavel. Por isso a ponte E um processo Python dentro do Wine.

O que este servico expoe
------------------------
Um `rpyc.Service` RESTRITO: so os metodos `exposed_*` declarados em
`MT5Service`, mais nada. Antes era `SlaveService`, que expoe
`execute`/`eval`/`getattr` remotos — RCE por design para quem alcanca a
porta, com o MT5 logado. Ver o docstring da classe.

`allow_public_attrs` e `allow_pickle` = False: sozinhos, os dois reabrem o
escape mesmo com `Service` restrito (`__class__`, `__reduce__`).
Nada de logica de negocio aqui — so a ligacao com o terminal MT5.

Pegadinha do pickling (POR QUE `_plain`)
----------------------------------------
As funcoes `mt5.terminal_info()`, `account_info()`, `symbol_info()` devolvem
namedtuples definidas no binario PyInstaller (classe `TerminalInfo` em
`builtins`). Ao atravessar o RPyC, o `obtain()`/pickle tenta resolver a classe
no cliente Linux e explode com:

    Can't pickle <class 'TerminalInfo'>: attribute lookup TerminalInfo on
    builtins failed

Solucao: o cliente usa `_plain()` (no lado REMOTO) ou serializa com
`json.dumps(..., default=str)` ANTES de atravessar. O health usa a segunda
forma (ver health.sh / python/healthcheck.py).

Uso
---
    python3 server.py [-p PORTA]     # equivalencia funcional ao mt5server.exe

Normalmente NAO chamado a mao: use `./start.sh`.
"""
from __future__ import annotations

import argparse
import sys
import threading

# ─── PATCH OBRIGATÓRIO PARA ORDER_SEND (03/12/2026 — medido) ────────────────
#
#   Sem isto, `mt5.order_send(dict)` devolve None e `last_error()` dá
#   `(-2, 'Invalid arguments')` — mesmo com request completo. O `dict` não
#   é convertido para `MqlTradeRequest` porque o hook de IAT não foi
#   instalado: o pacote do MetaTrader5 sob Wine depende dele para reescrever
#   o byte de estado da IPC.
#
#   MEDIDO ao vivo: `exposed_order_send` com todos os campos (action, symbol,
#   volume, type, price, sl, tp, deviation, magic, comment, type_time,
#   type_filling, position, order, stoplimit, expiration) -> retcode -2,
#   `None: Invalid arguments`. As LEITURAS funcionavam (tick, book,
#   positions_get): só o caminho de escrita estava quebrado.
#
#   O `winpy/server.py` (MCP) já importava o patch; a ponte do projeto não.
#   Por isso ordens NUNCA funcionaram por este caminho — e ninguém notou
#   porque `MT5_ALLOW_TRADING != 1` recusava antes de chegar ao broker.
#
#   Import condicional: fora do Wine o módulo não existe, e a ponte só roda
#   dentro dele. Falhar aqui seria correto, mas o teste unitário importa este
#   arquivo no Linux — `try/except ImportError` com aviso é a leitura honesta.
try:
    import patch_wine_mt5  # noqa: F401  — side effect: hook de IAT da IPC
    _PATCH_IPC = True
except ImportError:  # pragma: no cover — só em Linux/teste
    _PATCH_IPC = False

#: Estado do offset MT5 -> epoch local. Fica no MÓDULO porque o RPyC
#: instancia o serviço a cada chamada: atributo de `self` não sobrevive.
#: [0] offset em segundos, [1] último tick visto, [2] quando calibrou.
_OFFSET_MT5: list = [None, 0, 0]

#: CONTADORES DE CONEXAO (03/12/2026). O RPyC instancia o servico por
#: chamada, entao estado de instrumentacao vive no MODULO.
_CONTADOR_CONEX = [0, 0]            # [aceitas, encerradas]
#: Chave é o FD, não o objeto socket (03/12/2026).
#:   MEDIDO no incidente: aceitas=101, encerradas=100, abertas=101 — 100
#:   conexões entraram no set e NUNCA saíram. `discard(sock)` comparava por
#:   identidade e o objeto devolvido em `on_disconnect` não é o mesmo de
#:   `on_connect` (o rpyc reconstrói o stream).
#:
#:   O fd é estável dentro da vida da conexão e é o recurso que de fato
#:   vaza. Se o fd for reusado após o close, o registro do novo sobrescreve
#:   o antigo — que é o comportamento correto.
_CONEXOES_ABERTAS: dict = {}       # fd -> socket
_INICIO_CONEX: dict = {}           # fd -> instante


def _AGORA() -> float:
    import time  # noqa: PLC0415
    return time.time()


def _socket_de(conn):
    """Extrai o socket REAL da conexao, tolerando versoes do rpyc."""
    for caminho in (("_channel", "stream", "sock"),
                    ("_channel", "stream", "socket"),
                    ("_channel", "sock")):
        obj = conn
        try:
            for attr in caminho:
                obj = getattr(obj, attr)
        except AttributeError:
            continue
        if obj is not None:
            return obj
    return None


def _fd_de(sock) -> int | None:
    """O descritor, ou None. É a CHAVE de rastreio — objeto não serve."""
    if sock is None or not hasattr(sock, "fileno"):
        return None
    try:
        fd = int(sock.fileno())
    except (OSError, ValueError):
        return None
    return fd if fd >= 0 else None


def _recv_q_de(sock) -> int:
    """Bytes no `Recv-Q` do socket — dado recebido e nao lido pelo servidor."""
    import array  # noqa: PLC0415
    import socket as _socket  # noqa: PLC0415
    import struct  # noqa: PLC0415

    if sock is None or not hasattr(sock, "fileno"):
        return 0
    try:
        fd = sock.fileno()
        if fd < 0:
            return 0
        buf = array.array("i", [0])
        # FIONREAD: quantos bytes estao no buffer de recepcao
        _socket.ioctl(sock, 0x541B, buf)
        return int(buf[0])
    except (OSError, ValueError, AttributeError):
        return 0

try:
    import rpyc
    from rpyc.utils.server import ThreadedServer
except ImportError:  # pragma: no cover
    sys.exit("ERRO: rpyc nao instalado. Rode dentro de um venv com rpyc>=6.")


def _plano(obj):
    """Serializa para STRING JSON antes de atravessar o RPyC.

    POR QUE (01/12/2026)
        Sem isto, um `dict` devolvido por `exposed_initialize` chega ao cliente
        como `netref` (`<netref class 'rpyc.core.netref.builtins.dict'>`), e
        cada `.get()` vira chamada remota que o servidor RECUSA
        (`AttributeError: cannot access 'get'`) — porque a ponte é restrita de
        propósito. O erro aparece no traceback do Wine e engana quem depura
        olhando o lado Linux.

        JSON atravessa como texto, desserializa localmente, e não reabre nada:
        continua sem `eval`, sem `execute`, sem pickle do cliente.
    """
    import json  # noqa: PLC0415

    return json.dumps(obj, default=str)


# ══════════════════════════════════════════════════════════════════════════
# Serialização EXPLÍCITA do MT5 (07/12/2026 — causa raiz do travamento B2)
#
# O QUE ESTAVA ERRADO (medido, ver docs/arquitetura/BUGS.md B2)
#     O `ThreadedServer` do rpyc 6.0.2 chama `spawn(self._authenticate_and_serve_client,
#     sock) -> conn.serve_all()`, que BLOQUEIA enquanto houver pedido para servir.
#     `conn.serve_all()` executa o handler NA THREAD DA CONEXÃO; se o handler
#     está preso dentro do MT5 (`copy_ticks_range` varrendo um intervalo), a
#     thread não volta ao `Channel` e o `finally: sock.shutdown(...)` de
#     `_authenticate_and_serve_client` nunca roda.
#
#     MEDIDO no incidente: 7 `terminal64.exe` simultâneos, 86 sockets
#     CLOSE-WAIT na 18812 (9 de 9 com dono=bridge, `Recv-Q > 0`), e
#     `symbol_info_tick` estourando 30-90 s enquanto `ping` respondia em 0,00 s.
#     `ping` respondia porque é barato; os demais esperavam o lock invisível do
#     MT5, que serializa por ser estado de MÓDULO. O paralelismo de threads do
#     `ThreadedServer` não comprava nada — só permitia que 86 threads
#     esperassem em vez de 1.
#
# POR QUE UM SEMÁFORO REENTRANTE, E NÃO `threading.Lock`
#     O handler roda dentro do grid do RPyC e pode reentrar: o próprio
#     `exposed_agora_servidor` e o `_check_attr` do grid. Um `Lock` simples
#     deadlockaria em reentrada; `Semaphore(1)` com TRAVA-QUEM-JÁ-TEM evita
#     isso. É o mesmo motivo pelo qual `threading.RLock` é a forma certa de
#     segurar um recurso único reentrante.
#
# POR QUE O GATE COBRE TODA CHAMADA E NÃO SÓ O MT5
#     Se `ping` também pegasse o gate, ele pararia atrás de uma varredura longa.
#     Não pode: `exposed_ping` é o handshake de saúde e PRECISA responder
#     rápido. Mas os handlers de dados têm de pegar o gate — senão o caminho do
#     lock do MT5 fica invisível de novo. A solução: guarda o gate em volta
#     de TODOS os handlers, com teto curto (`TETO_ESPERA_S`), e os stats
#     internos (`exposed_stats_conexoes` sem... ver abaixo) abrem mão do teto.
#
# POR QUE TAMBÉM PROTEGE `Connection.serve` (a peça que fecha o loop)
#     O gate sozinho resolve o empilhamento — mas o servidor continuaria
#     segurando a conexão que chamou "ocupado" até ela fechar idealmente. Para
#     que o socket seja liberado de fato quando o cliente desiste, é preciso
#     que a camada de baixo também saia. Ver `_ServicoSobrecarregado`.
# ══════════════════════════════════════════════════════════════════════════

#: Teto de espera pelo MT5 para o poll quente do coletor.
#:   5 s é ~350x a mediana medida (poll real 5-14 ms). O adaptador já corta o
#:   cliente em 5 s e o watchdog em ~30 s; se a espera aqui fosse 30 s, o
#:   cliente desistiria primeiro e o servidor ficaria preso com uma requisição
#:   que ninguém vai esperar — é exatamente o CLOSE-WAIT medido.
TETO_ESPERA_S = 5.0

#: Teto para operações de trabalho (varredura de intervalo, ordem).
#:   Varredura legítima pode passar de 5 s; 15 s dá margem para ela terminar
#:   sem transformar disputa em falha. Ordem é o caso em que bloqueado é
#:   PIOR que esperar — perder a janela custa mais que esperar 15 s.
#:
#: 40 s PARA RECUPERAÇÃO DE FITA (07/12/2026 — medido ao vivo)
#:   Com 15 s, a recuperação de uma lacuna de 14 s (4 pedaços de 60 s) era
#:   RECUSADA com "MT5 ocupado" enquanto o coletor segurava o gate no poll
#:   seguinte. Medido: `recuperacao [...] falhou apos 15.0s: string index out
#:   of range` (o index-error vinha do dict de erro sendo lido como lista,
#:   corrigido à parte) e a lacuna ficava para sempre.
#:
#:   40 s cobre 4 pedaços com folga. O risco de um teto alto é segurar o gate
#:   — e para isso já existe a PRECLUSAO, que recusa trabalho NOVO depois de
#:   1 s de posse. O teto e a preclusão trabalham em sentidos opostos e é
#:   essa combinação que dá o comportamento certo: quem já está rodando pode
#:   terminar, quem chega depois espera.
TETO_TRABALHO_S = 40.0

#: OPERAÇÕES DE TRABALHO PODEM PRECLUSAR O GATE (07/12/2026 — medido)
#:   A varredura de intervalo (`copy_ticks_range`) segura o gate por SEGUNDOS.
#:   Sem preclusão, o coletor espera atrás dela — é a "espera na fila" do
#:   incidente que custou 16 min de pregão.
#:
#:   A preclusão é por TEMPO DE POSSE, não por prioridade: qualquer thread que
#:   já tenha o gate e o mantenha por mais de `PRECLUSAO_S` passa a recusar
#:   NOVOS pedidos de trabalho (respondendo "MT5 ocupado"), termina o atual e
#:   devolve o gate. Nada é interrompido — `copy_ticks_range` é varredura no
#:   MT5 e morta no meio vira resultado truncado; o cliente repica a janela.
#:   A prioridade de FILA (ver `_obter_gate`) é o que protege o coletor;
#:   a preclusão só evita que uma segunda varredura entre na fila. MEDIDO na
#:   mesma carga (4 concorrentes, coletor com poll de 10 ms), mediana/p95:
#:       só coletor .................. 10,1 / 10,1 ms
#:       +4 curtas de 10 ms .......... 10,1 / 10,2 ms   (fila FIFO: 46 / 93)
#:       +4 TRABALHO de 100 ms ....... 11,5 / 15,0 ms   (fila FIFO: 412 / 1.362)
#:   Ou seja: o poll paga o próprio trabalho, não a fila dos outros.
PRECLUSAO_S = 1.0

#: O gate NÃO é um `threading.Lock`: precisa de FILA POR CLASSE (ver
#: `_obter_gate`). `_GATE_MUTEX` protege só o estado abaixo (microssegundos).
_GATE_MUTEX = threading.Lock()
_GATE_COND = threading.Condition(_GATE_MUTEX)
_GATE_EM_USO = False
_GATE_TRABALHOS: collections.deque = __import__("collections").deque()
_GATE_CURTAS_EM_ESPERA = 0
#: DONO -> contagem de tomadas. Contagem, não só identidade: um handler que
#: reentra (grid do rpyc) precisa de DUAS liberações, senão a 1ª devolve um
#: lock que ainda está em uso por dois níveis de chamada.
_GATE_DONO: dict = {}               # {get_ident(): quantas tomadas}
#: Duas prioridades: "trabalho" (varredura/ordem) e "curta" (poll de tick,
#: book, status). Só trabalho PRECLUSA e é PRECLUDIDO.
_GATE_ATIVO: list = [False]         # a instrumentação está ligada?
_GATE_ESPERAS = [0, 0]              # [concessões, timeouts] — diagnóstico
_GATE_POSSE_INI: dict = {}          # {tid: perf_counter da 1ª tomada}
_GATE_PRECLUSO: dict = {}           # {tid: perf_counter de quando precluiu}


def _obter_gate(teto: float, nome: str, trabalho: bool = False) -> bool:
    """Toma o gate com teto. Devolve True se tomou.

    Reentrante por DONO: quem já tem incrementa a contagem e segue sem
    bloquear. Quem não tem espera até `teto`. False = "MT5 ocupado" — quem
    chama transforma isso em resposta JSON rápida, não em espera.

    DUAS CLASSES (ver `PRECLUSAO_S` e o bloco de comentário acima)
        `trabalho=False` (curta): poll de tick, book. Nunca é precluída e
          ENTRA NA FRENTE de trabalho já na fila.
        `trabalho=True` (trabalho): varredura de intervalo, ordem. Preclue
          (é recusada na hora) se o gate já está tomado há mais de
          `PRECLUSAO_S`, e cede a vez a qualquer curta que esteja esperando.
    """
    import time as _t  # noqa: PLC0415

    # `+=`/`-=` transformam a atribuição em LOCAL sem isto; as globais são o
    # estado do gate e mudam aqui de propósito.
    global _GATE_CURTAS_EM_ESPERA

    eu = threading.get_ident()
    if eu in _GATE_DONO:
        _GATE_DONO[eu] += 1
        return True

    limite = max(0.0, float(teto))
    with _GATE_MUTEX:
        # 1. Via livre: gate ocioso e, para trabalho, sem curta na fila.
        if not _GATE_EM_USO and not (trabalho and _GATE_CURTAS_EM_ESPERA):
            _concede(eu, _t)
            return True

        # 2. Preclusão: TRABALHO concorrente a uma posse longa é recusado na
        #    hora. Curta nunca — é o coletor, e ele tem de esperar a vez.
        if trabalho and _GATE_DONO:
            dono = next(iter(_GATE_DONO))
            posse = _t.perf_counter() - _GATE_POSSE_INI.get(dono, _t.perf_counter())
            if posse > PRECLUSAO_S:
                _GATE_PRECLUSO[dono] = _t.perf_counter()
                _GATE_ESPERAS[1] += 1
                print(f">>> MT5 ocupado: {nome} precluido (dono ha {posse:.1f}s)",
                      flush=True)
                return False

        # 3. Fila. `object()` como identidade estável do meu lugar na fila.
        tag = object()
        if trabalho:
            _GATE_TRABALHOS.append(tag)
        else:
            _GATE_CURTAS_EM_ESPERA += 1
        prazo = _t.perf_counter() + limite
        concedido = False
        try:
            while True:
                restante = prazo - _t.perf_counter()
                if restante <= 0:
                    break
                # CONDIÇÃO ANTES DE ESPERAR (07/12/2026 — deadlock medido)
                #   A versão anterior chamava `_GATE_COND.wait(restante)` e só
                #   então testava. Se o gate ficasse livre ANTES do wait (a
                #   thread que o soltou notificou enquanto esta ainda não
                #   estava dormindo), a notificação se perdia e o próximo
                #   `wait` só voltava no timeout inteiro.
                #
                #   Medido ao vivo: `exposed_copy_ticks_range desistiu em 40.0s`
                #   em 100% das tentativas, enquanto `exposed_ping` (sem gate)
                #   e `symbol_info_tick` respondiam em 0,00 s. O gate não
                #   estava preso — a fila de trabalho é que nunca acordava.
                #
                #   Agora a condição é avaliada A CADA VOLTA, dormindo ou não,
                #   e o `wait` tem teto curto: mesmo com notificação perdida,
                #   a próxima volta em 50 ms reavalia.
                if not _GATE_EM_USO:
                    if trabalho:
                        if not _GATE_CURTAS_EM_ESPERA and _GATE_TRABALHOS \
                                and _GATE_TRABALHOS[0] is tag:
                            _concede(eu, _t)
                            concedido = True
                            return True
                    else:
                        _concede(eu, _t)
                        concedido = True
                        return True
                _GATE_COND.wait(min(restante, 0.05))
        finally:
            # CONTADOR DA FILA DECREMENTADO EM TODOS OS CAMINHOS QUE ENTRARAM
            # (07/12/2026). Antes, `_GATE_CURTAS_EM_ESPERA -= 1` só rodava no
            # ramo `not concedido`. Quando a curta ENTRAVA, o contador ficava
            # positivo para sempre — e trabalho nunca mais passava, porque o
            # passo 1 exige `not _GATE_CURTAS_EM_ESPERA`. Um único poll de tick
            # deixava a recuperação morta até reiniciar a ponte.
            if trabalho:
                try:
                    _GATE_TRABALHOS.remove(tag)
                except ValueError:
                    pass
            else:
                _GATE_CURTAS_EM_ESPERA = max(0, _GATE_CURTAS_EM_ESPERA - 1)
            if not concedido:
                _GATE_ESPERAS[1] += 1
                print(f">>> MT5 ocupado: {nome} desistiu em {limite:.1f}s",
                      flush=True)
            _GATE_COND.notify_all()
    return False


def _concede(eu: int, _t) -> None:
    """Marca `eu` como dono. Só chamado com `_GATE_MUTEX` na mão."""
    global _GATE_EM_USO
    _GATE_EM_USO = True
    _GATE_DONO[eu] = 1
    _GATE_POSSE_INI[eu] = _t.perf_counter()
    _GATE_PRECLUSO.pop(eu, None)
    _GATE_ESPERAS[0] += 1


def _soltar_gate() -> None:
    """Devolve UMA tomada. No-op se não é dono (nunca libera para outro)."""
    eu = threading.get_ident()
    with _GATE_MUTEX:
        n = _GATE_DONO.get(eu)
        if not n:
            return
        if n > 1:
            _GATE_DONO[eu] = n - 1
            return
        del _GATE_DONO[eu]
        _GATE_POSSE_INI.pop(eu, None)
        _GATE_PRECLUSO.pop(eu, None)
        global _GATE_EM_USO
        _GATE_EM_USO = False
        _GATE_COND.notify_all()


def _ocupado(nome: str, teto: float | None = None) -> str:
    """Resposta PADRÃO do 'MT5 ocupado' — JSON, nunca exceção.

    Erro é dado: o cliente precisa distinguir "ocupado" de "caído". Um
    `TimeoutError` do rpyc derruba a conexão e dispara reconexão em loop; um
    JSON com `servidor_ocupado` deixa o adaptador descartar o lote e seguir.
    """
    if teto is None:
        teto = TETO_ESPERA_S
    return _plano({"erro": f"MT5 ocupado: {nome} não pegou o lock em "
                           f"{teto:.1f}s",
                   "servidor_ocupado": True})


def _gated(teto_ou_nome):
    """Decorador: segura o gate em torno do handler. Devolve "ocupado" rápido.

    O teto é resolvido em TEMPO DE CHAMADA, não de decoração (`TETO_ESPERA_S`
    é lido pelo NOME no módulo). Bug pego pelo teste em 07/12/2026: com o
    valor capturado no import, mudar `TETO_ESPERA_S` não tinha efeito nenhum —
    o handler esperava os 5 s do default e o ajuste parecia morto.
    """

    def _decora(fn):
        import functools  # noqa: PLC0415

        # Classe do pedido, decidida pelo nome do teto: quem usa
        # `TETO_TRABALHO_S` é varredura/ordem, e é o que preclue e é precluído.
        trabalho = "TRABALHO" in teto_ou_nome

        @functools.wraps(fn)
        def _envolve(self, *args, **kwargs):
            if not _GATE_ATIVO[0]:
                return fn(self, *args, **kwargs)
            teto = float(globals()[teto_ou_nome])
            if not _obter_gate(teto, fn.__name__, trabalho=trabalho):
                return _ocupado(fn.__name__, teto)
            try:
                return fn(self, *args, **kwargs)
            finally:
                _soltar_gate()

        return _envolve

    return _decora


class MT5Service(rpyc.Service):
    """Serviço RPyC RESTRITO — só os métodos abaixo, mais nada.
    POR QUE NÃO `SlaveService` (mudança de 23/11/2026)
        `SlaveService` expõe `execute`, `eval` e `getattr` remotos: quem
        alcança a porta roda CÓDIGO PYTHON ARBITRÁRIO dentro do Wine, com o
        MT5 logado. Não era problema enquanto a porta ficava em 127.0.0.1, mas
        era RCE por design esperando um bind errado.

        Aqui cada operação é declarada. Não há como chamar nada que não esteja
        nesta lista, mesmo com acesso à porta.

        BÔNUS DE DESEMPENHO: com métodos explícitos o `copy_ticks_from` já
        devolve tuplas prontas numa chamada só, em vez de o cliente iterar o
        ndarray campo a campo (8 round-trips por tick, medido ~11 s por 500).
    """

    def on_connect(self, conn):
        # Instrumentação ANTES do print: se o print falhar (stdout cheio num
        # log redirecionado), a contagem não pode se perder.
        self._registra_conexao(conn)
        print(f">>> cliente conectado: {conn}", flush=True)

    def on_disconnect(self, conn):
        self._esquece_conexao(conn)
        print(f">>> cliente saiu: {conn}", flush=True)

    def exposed_stats_conexoes(self) -> dict:
        """Conexões: aceitas/encerradas/abertas, idade e `recv_q`.

        POR QUE (03/12/2026 — incidente de conexão vazada)
            Medido: 15 conexões ESTAB na porta 18812, `Recv-Q=94` de dado não
            lido, e `positions_get` estourando timeout de 20 s — respondendo
            4,7 ms quando consultada DIRETO no Wine. A ponte estava soterrada.

            Reiniciar limpa o sintoma, não a causa. Sem contador, a única
            evidência era `ss -tn | grep -c 18812` — que mostra TAMBÉM
            conexões de outros processos e não diz QUEM abriu.

            `abertas` crescendo sem `encerradas` acompanhar É o vazamento.
            `recv_q` crescente com `abertas` estável é cliente lento — a
            distinção que o incidente não permitia fazer.
        """
        abertas = list(_CONEXOES_ABERTAS.values())
        # FILTRA PELO ESTADO REAL DO FD (03/12/2026)
        #   Medido depois da 1ª correção: o registro dizia 32 "abertas"
        #   enquanto `ss -tn state established | grep 18812` dizia 4, com
        #   `recv_q = 0`.
        #
        #   Não era socket vazado — eram ENTRADAS ÓRFÃS no registro. O
        #   `on_disconnect` não dispara em todo caminho (cliente que some,
        #   thread morta, kill do container), e o fd reciclado por outra
        #   conexão deixa o registro fora de sincronia.
        #
        #   Um fd cujo socket está fechado (`fileno() == -1`) não é conexão
        #   ativa: some do número. O registro é limpo junto, senão cresce sem
        #   limite numa mutação que nunca chega a `del`.
        vivas = []
        for fd, sock in list(_CONEXOES_ABERTAS.items()):
            if _fd_de(sock) is None:
                _CONEXOES_ABERTAS.pop(fd, None)
                _INICIO_CONEX.pop(fd, None)
                continue
            vivas.append(sock)
        abertas = vivas
        return _plano({
            "aceitas": _CONTADOR_CONEX[0],
            "encerradas": _CONTADOR_CONEX[1],
            "abertas": len(abertas),
            "recv_q": sum(_recv_q_de(s) for s in abertas),
            "idades_s": sorted(int(_AGORA() - t) for t in _INICIO_CONEX.values()),
        })

    def exposed_ping(self) -> str:
        """Sinal de vida. É o PRIMEIRO handshake do cliente.

        DE PROPÓSITO SEM O GATE (07/12/2026)
            Ampliar o lock para incluir `ping` derrubaria a única evidência de
            que o bridge está VIVO enquanto o MT5 está ocupado. Medido no
            incidente: `ping` em 0,00 s com `symbol_info_tick` estourando 30-90 s.
            Esse contraste é o que prova "a ponte não caiu, o MT5 está ocupado".
            O ping não toca o MT5 — não há nada a serializar.

        NÃO REMOVER (quebrado em 03/12/2026 por uma edição minha).
            `ClienteMT5` decide qual cliente RPyC usar checando
            `getattr(conn.root, "exposed_ping", None)`:

                tem  -> ponte RESTRITA, usa `exposed_*` (o certo)
                não  -> ponte ANTIGA, tenta `rpyc.classic.connect`

            `classic.connect` exige `getmodule`/`eval` do servidor — que a
            ponte restrita NÃO expõe de propósito. Resultado: cada tentativa
            abria uma conexão, falhava com `cannot access 'getmodule'` e
            reconectava.

            MEDIDO no incidente: 14.921 conexões aceitas na ponte, ~90 novas a
            cada 24 s, `abertas` crescendo sem parar, e a ponte soterrada.

            Sem este método a ponte funciona para tudo, MENOS para o cliente
            conectado — o modo de falha mais silencioso possível.
        """
        return "pong"

    def _registra_conexao(self, conn) -> None:
        """Guarda o socket e o instante de abertura. Nunca levanta."""
        socket_ = _socket_de(conn)
        _CONTADOR_CONEX[0] += 1
        fd = _fd_de(socket_)
        if fd is None:
            return
        _CONEXOES_ABERTAS[fd] = socket_
        _INICIO_CONEX[fd] = _AGORA()

    def _esquece_conexao(self, conn) -> None:
        """Remove o socket do registro. Nunca levanta."""
        socket_ = _socket_de(conn)
        _CONTADOR_CONEX[1] += 1
        fd = _fd_de(socket_)
        if fd is None:
            return
        _CONEXOES_ABERTAS.pop(fd, None)
        _INICIO_CONEX.pop(fd, None)

    # --------------------------------------------------------- ciclo de vida --
    # Os quatro abaixo fecham a lista que o `mt5_cliente.py` chama. Sem eles o
    # core só funcionava contra `SlaveService`, que paga `execute`/`eval`
    # remotos (RCE) em troca de acesso irrestrito ao módulo.

    @_gated("TETO_ESPERA_S")
    def exposed_initialize(self) -> dict:
        """`mt5.initialize()` → {ok, erro}. Nunca levanta: erro é dado.

        IDEMPOTENTE DE PROPÓSITO (01/12/2026)
            O cliente chama isto no `conectar()`. `mt5.initialize()` de novo
            numa sessão viva RESETA as assinaturas: o `market_book_add` feito
            antes vira inócuo e `market_book_get` passa a devolver [] para
            sempre — sem erro nenhum. Era o que acontecia a cada reconexão do
            coletor (a cada ~30 s, porque ele reassina).

            O servidor já inicializa no boot (ver `main`). Aqui só se verifica
            se há terminal; não se reabre sessão.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            info = mt5.terminal_info()
        except Exception as e:  # noqa: BLE001 — DLL ausente, Wine sem X, etc.
            return _plano({"ok": False, "erro": f"terminal_info levantou: {e}"})
        if info is None:
            # Sem sessão: aí sim precisa abrir.
            try:
                ok = bool(mt5.initialize())
            except Exception as e:  # noqa: BLE001
                return _plano({"ok": False, "erro": f"initialize levantou: {e}"})
            try:
                codigo, msg = mt5.last_error()
            except Exception:  # noqa: BLE001
                codigo, msg = 0, ""
            return _plano({"ok": ok, "erro_codigo": int(codigo or 0),
                           "erro_msg": msg or ""})
        try:
            codigo, msg = mt5.last_error()
        except Exception:  # noqa: BLE001
            codigo, msg = 0, ""
        return _plano({"ok": True, "erro_codigo": int(codigo or 0),
                       "erro_msg": msg or "", "reusada": True})

    @_gated("TETO_ESPERA_S")
    def exposed_last_error(self) -> tuple:
        """`(codigo, mensagem)` da última falha do MT5."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            codigo, msg = mt5.last_error()
            return _plano([int(codigo or 0), msg or ""])
        except Exception as e:  # noqa: BLE001
            return _plano([-1, f"last_error falhou: {e}"])

    @_gated("TETO_ESPERA_S")
    def exposed_shutdown(self) -> bool:
        """`mt5.shutdown()`. Fecha a sessão do MT5 DENTRO do Wine.

        Chamado no `parar()` do coletor. Devolve False se já estava fechado,
        que é estado normal em reassinatura — não é erro.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            return bool(mt5.shutdown())
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------- símbolo --

    @_gated("TETO_ESPERA_S")
    def exposed_symbol_select(self, symbol: str, ativa: bool = True) -> bool:
        """Põe/tira o símbolo do Market Watch. Sem isto `symbol_info_tick`
        devolve None para sempre — defeito observado em 25/11/2026, quando o
        MT5 reiniciou com o Market Watch vazio."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            return bool(mt5.symbol_select(symbol, bool(ativa)))
        except Exception:  # noqa: BLE001
            return False

    @_gated("TETO_ESPERA_S")
    def exposed_market_book_add(self, symbol: str) -> bool:
        """Assina o livro L2. Sem assinatura o `market_book_get` devolve None."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            return bool(mt5.market_book_add(symbol))
        except Exception:  # noqa: BLE001
            return False

    # --------------------------------------------------------------- ordem ---

    @_gated("TETO_TRABALHO_S")
    def exposed_order_send(self, request: dict) -> dict:
        """`mt5.order_send(request)` → dict com o retcode e o que deu.

        O request atravessa como dict puro (não `MqlTradeRequest`), então o
        cliente monta os campos aqui. `retcode == 10009` (DONE) é a única
        resposta que significa ordem executada; o resto é recusa e o texto
        importa para o log de auditoria.

        SEGURANÇA: este método NÃO valida autorização — quem autoriza é o
        domínio (`dois_cadeados`). Ele é o braço, não o cérebro; e é por isso
        que a exposição aqui é aceitável onde `execute` não era.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            r = mt5.order_send(request)
        except Exception as e:  # noqa: BLE001
            return _plano({"retcode": -1,
                           "comment": f"order_send levantou: {e}"})
        if r is None:
            codigo, msg = mt5.last_error()
            return _plano({"retcode": int(codigo or -1),
                           "comment": f"None: {msg}"})
        return _plano({"retcode": int(getattr(r, "retcode", -1)),
                       "deal": int(getattr(r, "deal", 0) or 0),
                       "order": int(getattr(r, "order", 0) or 0),
                       "volume": float(getattr(r, "volume", 0.0) or 0.0),
                       "price": float(getattr(r, "price", 0.0) or 0.0),
                       "comment": str(getattr(r, "comment", "") or "")})

    @_gated("TETO_ESPERA_S")
    def exposed_positions_get(self, symbol: str | None = None):
        """Posições ABERTAS na corretora, como dicts planos.

        POR QUE ISTO EXISTE (02/12/2026 — reconciliação real)
            `order_send` devolve `retcode`; mas quando a conexão cai DEPOIS de
            o servidor aceitar a ordem, o cliente recebe exceção e não tem como
            saber se a ordem entrou. Sem consulta posterior, a única saída
            segura era presumir o pior dos dois mundos — e presumir "não
            executou" quando a corretora executou deixa posição fantasma.

            Com `positions_get` o cliente pergunta em vez de adivinhar.

        `symbol` None lista todas; com símbolo, filtra. Devolve lista (vazia
        quando não há posição — que é diferente de erro, e o cliente precisa
        distinguir os dois).
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        try:
            if symbol:
                pos = mt5.positions_get(symbol=symbol)
            else:
                pos = mt5.positions_get()
        except Exception as e:  # noqa: BLE001
            return _plano({"erro": f"positions_get levantou: {e}"})
        if pos is None:
            codigo, msg = mt5.last_error()
            return _plano({"erro": f"{codigo}: {msg}"})
        return _plano([{
            "ticket": int(getattr(p, "ticket", 0) or 0),
            "symbol": str(getattr(p, "symbol", "") or ""),
            "type": int(getattr(p, "type", -1)),
            "volume": float(getattr(p, "volume", 0.0) or 0.0),
            "price_open": float(getattr(p, "price_open", 0.0) or 0.0),
            "price_current": float(getattr(p, "price_current", 0.0) or 0.0),
            "sl": float(getattr(p, "sl", 0.0) or 0.0),
            "tp": float(getattr(p, "tp", 0.0) or 0.0),
            "profit": float(getattr(p, "profit", 0.0) or 0.0),
            "time": int(getattr(p, "time", 0) or 0),
            "magic": int(getattr(p, "magic", 0) or 0),
            "comment": str(getattr(p, "comment", "") or ""),
        } for p in pos])

    @_gated("TETO_TRABALHO_S")
    def exposed_history_deals_get(self, de_epoch_s: int, ate_epoch_s: int,
                                  symbol: str | None = None):
        """Negócios FECHADOS no intervalo, como dicts planos.

        Complementa `positions_get`: posição que fechou entre o envio e a
        consulta não aparece mais como aberta, e só o histórico a encontra.

        `de_epoch_s`/`ate_epoch_s` em SEGUNDOS epoch (o MT5 quer datetime, e
        a conversão acontece aqui para o cliente não precisar de timezone).
        """
        import datetime as dt

        import MetaTrader5 as mt5  # noqa: PLC0415

        depois = dt.datetime.fromtimestamp(int(de_epoch_s))
        antes = dt.datetime.fromtimestamp(int(ate_epoch_s))
        try:
            if symbol:
                ds = mt5.history_deals_get(depois, antes, group=f"*{symbol}*")
            else:
                ds = mt5.history_deals_get(depois, antes)
        except Exception as e:  # noqa: BLE001
            return _plano({"erro": f"history_deals_get levantou: {e}"})
        if ds is None:
            codigo, msg = mt5.last_error()
            return _plano({"erro": f"{codigo}: {msg}"})
        return _plano([{
            "ticket": int(getattr(d, "ticket", 0) or 0),
            "order": int(getattr(d, "order", 0) or 0),
            "position_id": int(getattr(d, "position_id", 0) or 0),
            "symbol": str(getattr(d, "symbol", "") or ""),
            "type": int(getattr(d, "type", -1)),
            "entry": int(getattr(d, "entry", -1)),
            "volume": float(getattr(d, "volume", 0.0) or 0.0),
            "price": float(getattr(d, "price", 0.0) or 0.0),
            "profit": float(getattr(d, "profit", 0.0) or 0.0),
            "time": int(getattr(d, "time", 0) or 0),
            "magic": int(getattr(d, "magic", 0) or 0),
            "comment": str(getattr(d, "comment", "") or ""),
        } for d in ds])

    @_gated("TETO_ESPERA_S")
    def exposed_copy_ticks_from(self, symbol: str, from_epoch_s: int,
                                count: int, flags: int):
        """Negócios a partir de `from_epoch_s`, JA convertidos para tuplas.

        `from_epoch_s` em SEGUNDOS epoch (o MT5 quer segundos aqui, nao ms).
        `flags`: COPY_TICKS_TRADE (2) so negocios, ALL (-1) inclui bid/ask.

        Devolve lista de (time, bid, ask, last, volume, time_msc, flags,
        volume_real). Ver `_converte_ticks` para o porque de nao devolver o
        ndarray do numpy.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415 — so existe dentro do Wine

        ticks = mt5.copy_ticks_from(symbol, int(from_epoch_s), int(count),
                                    int(flags))
        # JSON, nao lista crua: lista devolvida pelo RPyC chega como
        # `netref.builtins.list` — tipo REMOTO, nao lista local. Iterar por
        # item vira round-trip e o custo volta a ser o de antes, que e
        # exatamente o que esta ponte existe para matar.
        # MEDIDO 01/12/2026: 200 ticks voltavam como `<netref ... list>` e o
        # coletor ficava com n_tick=0.
        return _plano(_converte_ticks(ticks))

    @_gated("TETO_TRABALHO_S")
    def exposed_copy_ticks_range(self, symbol: str, de_epoch_s: int,
                                 ate_epoch_s: int, flags: int,
                                 permitir_ao_vivo: bool = False):
        """Negocios numa JANELA, sem teto de contagem (07/12/2026).

        POR QUE ESTA FUNCAO EXISTE
            `copy_ticks_from` recebe `count` e TRUNCA nele. Na auditoria do M1
            de 07/12 ficou medido:

                copy_ticks_from(09:43) -> 1000 registros (TETO)
                banco em 09:43         -> 2659 registros

            O banco tinha 2,6x mais que a consulta conseguia ler. Todo minuto
            de RAJADA ficava inauditavel — justamente quando o dado importa.
            E o pior: ler os 1000 truncados como se fossem o total produziu um
            "vies de -7.753 pts" que era artefato da leitura, nao do sistema.

        POR QUE NAO PAGINAR O `copy_ticks_from`
            O cursor e `from_epoch_s`, com resolucao de SEGUNDO — e um segundo
            tem centenas de ticks. Paginar rebobina: a tentativa devolveu
            9.932 registros num minuto que tem ~8.700. Duplica em vez de
            completar.

        GUARDA CONTRA MIM MESMO — `permitir_ao_vivo` (07/12/2026)
            Esta funcao DERRUBOU A CAPTURA no dia em que nasceu. Medido: rodar
            uma varredura de 30 min durante o pregao travou a ponte, o coletor
            entrou em reconexao em loop (454 conexoes em 1 min, 62 presas) e
            **16 minutos de pregao foram perdidos (10:13-10:29)**.

            Causa: `copy_ticks_range` VARRE o intervalo e e ordens de grandeza
            mais lento que `copy_ticks_from`; o `ThreadedServer` serializa por
            conexao, entao o coletor ficou esperando atras da auditoria.

            Guarda: recusa se houver cliente conectado na porta do core (8765),
            que e o sinal de captura ao vivo. Rodar em horario morto nao muda
            nada; rodar no pregao custa dado. `permitir_ao_vivo=True` existe
            para quem SOUBER o que esta fazendo — e o nome e o aviso.

        `flags`: COPY_TICKS_INFO(1), COPY_TICKS_TRADE(2), COPY_TICKS_ALL(-1).
        Devolve JSON plano, nunca ndarray — ver `_converte_ticks`.
        """
        import socket  # noqa: PLC0415

        if not permitir_ao_vivo:
            # Cliente conectado ao WebSocket do core = captura rodando.
            # Porta configurável só para o teste poder usar uma livre (a 8765
            # está ocupada pelo core real enquanto o pregão roda).
            #
            # O GUARDA VEM ANTES DO IMPORT DO MT5: ele precisa poder recusar
            # sem tocar o Wine. Se o import viesse primeiro, a guarda nunca
            # rodaria fora do Windows e o defeito voltaria pela porta dos
            # fundos.
            import os  # noqa: PLC0415
            porta = int(os.environ.get("WBL_PORTA_CORE", "8765"))
            # SOCKET CRU, NÃO `create_connection` (07/12/2026)
            #   `socket.create_connection` conecta e o `with` fecha — mas cada
            #   abertura aparece no core como "cliente conectado" e cada
            #   fechamento como "cliente saiu". Medido: o log do core ganhou
            #   75 pares conectado/saiu em 5 min durante a auditoria, e eu
            #   confundi isso com o app reconectando em loop.
            #   Aqui só precisamos saber se ALGUÉM escuta. `connect_ex` devolve
            #   erro sem manter nada aberto além do fd, que fechamos na hora.
            ativo = False
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.settimeout(0.5)
                ativo = s.connect_ex(("127.0.0.1", porta)) == 0
            except OSError:
                ativo = False
            finally:
                s.close()
            if ativo:
                return _plano({"erro": "captura ao vivo: copy_ticks_range "
                                      "trava a ponte e custa dado. Rode fora "
                                      "do pregao ou passe permitir_ao_vivo=1."})

        import MetaTrader5 as mt5  # noqa: PLC0415 — so existe dentro do Wine

        ticks = mt5.copy_ticks_range(symbol, int(de_epoch_s),
                                     int(ate_epoch_s), int(flags))
        return _plano(_converte_ticks(ticks))

    @_gated("TETO_TRABALHO_S")
    def exposed_copy_rates_range(self, symbol: str, timeframe: int,
                                 de_epoch_s: int, ate_epoch_s: int):
        """Barras OHLC NATIVAS do MT5 — a fonte que o grafico dele desenha.

        POR QUE ESTA FUNCAO EXISTE (05/12/2026)
            A auditoria de 04/12 comparou nosso candle com o do MT5 usando os
            TICKS que gravamos. Divergiu 1.265 pts no fechamento, e nao havia
            como saber se era filtro do terminal, tick orfao da ponte ou
            timezone — porque nunca pedimos ao MT5 o que ELE acha que o candle
            e. Reconstruir do tick e a nossa conta; `copy_rates_range` e a dele.

            Sem isso, todo diagnostico de divergencia OHLC termina em hipotese.

        `timeframe` usa as constantes do MT5: TIMEFRAME_M1 = 1, M5 = 5,
        M15 = 15, H1 = 16385, D1 = 16408. Aceita o inteiro direto.
        Datas em SEGUNDOS epoch (o MT5 converte internamente).

        Devolve lista de dicts (nao ndarray): mesmo motivo de
        `_converte_ticks` — ndarray pelo RPyC vira tipo remoto e cada acesso
        a campo e um round-trip.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415 — so existe dentro do Wine

        rates = mt5.copy_rates_range(symbol, int(timeframe),
                                     int(de_epoch_s), int(ate_epoch_s))
        if rates is None:
            return _plano([])
        # `real_volume` e `tick_volume` sao campos DIFERENTES: o WIN manda
        # volume real, mas simbolos com apenas tick_volume devolvem 0 no
        # primeiro. Mandar os dois evita a comparacao trocada que gerou a
        # razao 354x em 05/12.
        #
        # `dtype` mora no ARRAY, nao na linha: `r.dtype.names` estourava com
        # `AttributeError: 'dict' object has no attribute 'dtype'` (o teste
        # com MT5 falso pegou — o numpy strucarray nao tem esse problema, mas
        # ler do array e o que vale para os dois casos).
        tem_real = False
        dtype = getattr(rates, "dtype", None)
        if dtype is not None and getattr(dtype, "names", None):
            tem_real = "real_volume" in dtype.names
        return _plano([{
            "time": int(r["time"]),
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
            "tick_volume": int(r["tick_volume"]),
            "real_volume": int(r["real_volume"]) if tem_real else 0,
            "spread": int(r["spread"]),
        } for r in rates])

    @_gated("TETO_ESPERA_S")
    def exposed_symbol_info(self, symbol: str) -> str | None:
        """Especificacao do simbolo, como JSON (a ponte serializa tudo).

        O tipo de retorno e `str` porque `_plano` serializa: um dict
        atravessaria o RPyC como `netref` e `.get()` seria RECUSADO pela
        ponte restrita. Quem chama tem de fazer `json.loads`.

        POR QUE (05/12/2026)
            A divergencia de OHLC levantou "e outro vencimento?". Sem
            `symbol_info` nao da para distinguir WINZ26 de WINF27 — e os dois
            tem precos diferentes no mesmo dia. Presumir pelo nome do .env e
            chute. None quando o simbolo nao existe (tipicamente: fora da
            janela de rolagem de contrato).
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        si = mt5.symbol_info(symbol)
        if si is None:
            return None
        return _plano({
            "name": str(si.name),
            "description": str(getattr(si, "description", "") or ""),
            "path": str(getattr(si, "path", "") or ""),
            "digits": int(si.digits),
            "point": float(si.point),
            "spread": int(si.spread),
            "trade_tick_size": float(getattr(si, "trade_tick_size", 0.0) or 0.0),
            "trade_tick_value": float(getattr(si, "trade_tick_value", 0.0) or 0.0),
            "volume_min": float(getattr(si, "volume_min", 0.0) or 0.0),
            "trade_contract_size": float(getattr(si, "trade_contract_size", 0.0) or 0.0),
            "session_deals": int(getattr(si, "session_deals", 0) or 0),
            "session_buy_orders": int(getattr(si, "session_buy_orders", 0) or 0),
            "session_sell_orders": int(getattr(si, "session_sell_orders", 0) or 0),
            # ─── ÂNCORAS D-1 (08/12/2026) ─────────────────────────────────
            #   Os campos abaixo existem em `symbol_info()` (confirmado na
            #   documentação do pacote MetaTrader5 Python) e faltavam aqui.
            #   Sem eles o banco não tem Ajuste nem Fechamento do dia anterior,
            #   e nenhuma referência percentual (±0,5%, ±1,0%) pode ser medida.
            #
            #   E é PERECÍVEL: o MT5 só serve histórico dos últimos ~20 min
            #   (medido: 20 min → 5.370 ticks; 25 min → 0). Um pregão que passa
            #   sem gravar isso não tem como ser reconstruído depois.
            #
            #   `0.0` é resposta legítima (contrato novo, sem sessão anterior)
            #   e é diferente de ausência do campo — por isso `getattr` com
            #   default 0.0 e não None: quem consome precisa distinguir
            #   "não coletado" (campo ausente) de "zero" (coletado).
            "session_open": float(getattr(si, "session_open", 0.0) or 0.0),
            "session_close": float(getattr(si, "session_close", 0.0) or 0.0),
            "session_price_settlement": float(
                getattr(si, "session_price_settlement", 0.0) or 0.0),
            "session_price_limit_min": float(
                getattr(si, "session_price_limit_min", 0.0) or 0.0),
            "session_price_limit_max": float(
                getattr(si, "session_price_limit_max", 0.0) or 0.0),
            "session_volume": float(getattr(si, "session_volume", 0.0) or 0.0),
            "expiration_time": int(getattr(si, "expiration_time", 0) or 0),
        })

    @_gated("TETO_ESPERA_S")
    def exposed_market_book_get(self, symbol: str):
        """Livro L2: lista de (tipo, preco, volume). tipo 1=ASK, 2=BID.

        BUG QUE ISSO CORRIGE (01/12/2026)
            O código fazia `x["type"]`, `x["price"]`, `x["volume"]` — sintaxe
            de dict. Mas `market_book_get` devolve uma TUPLA de objetos
            `BookInfo` (namedtuple), não de dicts. O `TypeError` caía no
            `except (ValueError, KeyError, TypeError)` e devolvia `[]`:
            o book ficava vazio para sempre, SEM erro no log e com
            `market_book_add` respondendo True.

            Foi o que fez o core relatar "ponta sem dado: book e tick parados"
            com o MT5 servindo 10 níveis normalmente. O `except` largo
            transformou um bug de tipo em "não há dado", que é a pior forma
            de falhar: silenciosa e plausível.

            Agora aceita `BookInfo` (atributo) e dict (compatibilidade com
            ponte de teste), e NÃO engole erro de forma que vire vazio.
        """
        import MetaTrader5 as mt5  # noqa: PLC0415

        livro = mt5.market_book_get(symbol)
        if livro is None:
            return _plano([])
        saida = []
        for x in livro:
            if isinstance(x, dict):
                tipo, preco, vol = x["type"], x["price"], x["volume"]
            else:
                # BookInfo (namedtuple) do MT5.
                tipo, preco, vol = x.type, x.price, x.volume
            saida.append((int(tipo), float(preco), float(vol)))
        return _plano(saida)

    @_gated("TETO_ESPERA_S")
    def exposed_symbol_info_tick(self, symbol: str) -> dict | None:
        """Último tick conhecido, como dict simples (ou None)."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        t = mt5.symbol_info_tick(symbol)
        if t is None:
            return None
        return _plano({
            "time": int(t.time), "bid": float(t.bid), "ask": float(t.ask),
            "last": float(t.last), "volume": float(t.volume),
            "time_msc": int(t.time_msc), "flags": int(t.flags),
            "volume_real": float(getattr(t, "volume_real", 0.0) or 0.0)})

    @_gated("TETO_ESPERA_S")
    def exposed_terminal_info(self) -> dict | None:
        """Estado do terminal (None = MT5 fechado/não logado)."""
        import MetaTrader5 as mt5  # noqa: PLC0415

        info = mt5.terminal_info()
        if info is None:
            return None
        return _plano({"connected": bool(info.connected), "path": info.path,
                       "company": info.company, "build": int(info.build or 0)})

    @_gated("TETO_ESPERA_S")
    def exposed_agora_servidor(self, symbol: str | None = None) -> int:
        """Segundo epoch NO ESPAÇO DE NÚMEROS DO MT5 — a base de `copy_ticks_from`.

        O PROBLEMA, EM UMA LINHA
            O MT5 numera o tempo num espaço deslocado −10.800 s (−3 h) do
            epoch local. `copy_ticks_from` compara com ESSE espaço. Passar
            `time.time()` faz a janela começar 3 h depois de onde há negócio,
            e a resposta é vazia — sem erro.

        POR QUE NÃO SE PODE MEDIR O OFFSET A CADA CHAMADA
            `offset = tick.time - time.time()` são DUAS incógnitas (offset e
            idade do tick) com UMA equação. Com o tick fresco dá o valor
            certo; com o mercado parado há 5 min, devolve um offset 300 s
            errado e a âncora recua junto. E `time.time() + offset` degenera
            algebricamente em `tick.time` — volta o bug da âncora velha.

            Testei essa forma e ela é um no-op com comentário bonito.

        A SAÍDA: MEDIR QUANDO O TICK ESTÁ COMPROVADAMENTE FRESCO
            Frescura é verificável: se dois ticks consecutivos, lidos com
            ~1 s de intervalo, avançaram ~1 s no relógio DO MT5, então o
            último é recente e o offset medido nele é o de verdade.

            O offset é cacheado porque é propriedade da INSTALAÇÃO (fuso do
            broker), não do instante. Re-mede quando:
              - ainda não há cache;
              - o tick parou de avançar (aí o cache é a melhor informação);
              - passaram mais de `_RECALIBRA_S`.

        IMPORTANTE — a ponte roda no MESMO relógio do cliente
            Medido: `time.time()` dentro do Wine = 1796300089; fora =
            1796300089. Os dois relógios concordam. O deslocamento é só entre
            o MT5 e o sistema — não entre Wine e Linux. Por isso o offset
            cacheado continua válido até o broker mudar de fuso.
        """
        import time  # noqa: PLC0415

        agora = int(time.time())

        # --- tenta manter o offset calibrado -----------------------------
        # O símbolo vem POR PARÂMETRO (03/12/2026). A versão anterior lia
        # `self._simbolo`, que NUNCA existiu neste serviço — e o `return agora`
        # logo abaixo disparava antes de calibrar. Resultado: a âncora ficava
        # 3 h errada para sempre, com tick fresco e `last_error=Success`.
        #
        # Verificado: `grep "_simbolo =" bridge/server.py` -> nenhuma
        # atribuição; o serviço RPyC não guarda estado entre chamadas.
        if not symbol:
            return agora

        import MetaTrader5 as mt5  # noqa: PLC0415

        t = mt5.symbol_info_tick(symbol)
        tick_ts = int(getattr(t, "time", 0) or 0) if t is not None else 0

        # ESTADO NO MÓDULO, NÃO NO `self` (medido 03/12/2026)
        #   O RPyC instancia o serviço por chamada: `self._offset_mt5` era
        #   escrito e perdido imediatamente. `exposed_offset_mt5` devolvia
        #   `None` para sempre e a âncora nunca calibrava — mesmo com tick
        #   fresco chegando e `last_error=Success`.
        #
        #   Verificado: 4 chamadas seguidas, offset sempre None, com o tick
        #   avançando normalmente entre elas.
        cache = _OFFSET_MT5[0]
        ultimo_tick = _OFFSET_MT5[1]

        # Tick FRESCO = avançou desde a última leitura. É o único momento em
        # que `tick - time.time()` mede o OFFSET e não o offset mais atraso.
        if tick_ts and tick_ts != ultimo_tick:
            cache = tick_ts - agora
            _OFFSET_MT5[0] = cache      # offset calibrado
            _OFFSET_MT5[1] = tick_ts    # último tick visto
            _OFFSET_MT5[2] = agora      # quando calibrou

        if cache is None:
            # Nunca mediu (sem tick desde o boot). Devolver o local é o menos
            # errado: quem chama trata lote vazio como "sem dado".
            return agora
        return agora + cache

    def exposed_offset_mt5(self) -> int | None:
        """Diagnóstico: o offset em segundos, ou None se nunca calibrado."""
        return _OFFSET_MT5[0]


# Constantes do MT5 para `copy_ticks_from`. Redefinidas aqui porque o servico
# roda DENTRO do Wine e nao deve importar MetaTrader5 so para isto.
COPY_TICKS_ALL = -1
COPY_TICKS_INFO = 1
COPY_TICKS_TRADE = 2


#: Colunas devolvidas, na ordem em que a tupla sai. Sao as que o coletor usa.
_CAMPOS_TICK = ("time", "bid", "ask", "last", "volume", "time_msc",
                "flags", "volume_real")


def _converte_ticks(ticks) -> list:
    """numpy.ndarray estruturado -> lista de tuplas Python puras.

    POR QUE ISTO EXISTE (invariante de performance RPyC)
        `mt5.copy_ticks_from` devolve um `numpy.ndarray` DENTRO do Wine. Se o
        array atravessasse o RPyC, CADA acesso a `t['last']` no lado Linux
        seria uma chamada de rede — iterar 2000 trades custaria 2000×8
        round-trips (~16 mil idas e voltas) em vez de uma.

        Convertendo AQUI, dentro da ponte, o array nunca cruza a rede: o
        cliente recebe uma lista de tuplas prontas. Custo: uma serializacao
        de ~2000 tuplas, que o pickle faz de uma vez.

    Devolve [] quando nao ha tick (MT5 devolve None ou array vazio).
    """
    # `if ticks:` estoura com ndarray ("truth value of an array is ambiguous").
    # É preciso testar `is None` PRIMEIRO e usar `len()`, nunca o `if` direto.
    if ticks is None:
        return []
    try:
        n = len(ticks)
    except TypeError:
        return []
    if n == 0:
        return []
    saida = []
    for t in ticks:
        try:
            saida.append((
                int(t["time"]),
                float(t["bid"]),
                float(t["ask"]),
                float(t["last"]),
                float(t["volume"]),
                int(t["time_msc"]),
                int(t["flags"]),
                float(t["volume_real"]),
            ))
        except (ValueError, KeyError, TypeError):
            # Tick malformado não pode derrubar o lote: um registro perdido é
            # melhor que 2000 perdidos.
            continue
    return saida


# ══════════════════════════════════════════════════════════════════════════
# Classes do rpyc — patch do DRENO (ver `_ServicoComDreno`)
#   Importadas AQUI, não no topo: `import server` tem de funcionar fora do
#   Wine (os testes importam o módulo no Linux). O `try/except ImportError`
#   do topo já sai com mensagem clara quando o rpyc falta.
# ══════════════════════════════════════════════════════════════════════════
try:
    from rpyc.core.protocol import Connection as _Conn, Connection
    from rpyc.lib import Timeout as _Timeout
except ImportError:  # pragma: no cover
    Connection = None  # mantém o módulo importável; o main falha antes
else:
    class _ConnectionComDreno(Connection):
        """`Connection` que encerra o loop quando o handler respondeu "ocupado".

        POR QUE (07/12/2026 — medido, causa raiz do CLOSE-WAIT)
            O gate (`_GATE`) impede o empilhamento: a 2ª chamada recebe JSON
            `servidor_ocupado` na hora. Mas o socket só fecha no
            `finally: sock.shutdown(...)` de `Server._authenticate_and_serve_client`,
            que depende de `conn.serve_all()` RETORNAR — e `serve_all` é
            `while not closed: serve(None)`. Devolver "ocupado" sem matar o
            loop deixa o servidor segurando a conexão que já foi respondida;
            o cliente desiste, o próximo pedido chega, e o socket do servidor
            fica em CLOSE-WAIT com `Recv-Q > 0`. Impacto: 7 terminal64, 86
            CLOSE-WAIT, captura parada 16+4+3 min.

        COMO
            `_gated._envolve` marca `self._servidor_ocupado = True` no ramo de
            timeout. `serve` (cópia fiel do rpyc 6.0.2, `protocol.py:434-476`)
            checa a marca logo depois do `_dispatch` e levanta `EOFError`, que
            `serve_all` já trata como fim de conexão (`except EOFError: pass`,
            `finally: self.close()`). O `finally` do servidor roda, o socket
            sai do CLOSE-WAIT.

        COPIA FIEL, NÃO REIMPLEMENTAÇÃO
            O laço é o mesmo do 6.0.2 porque ele lida com `_recvlock`,
            `_recv_event` e `_bind_threads` (rpyc #449/#527). A única linha
            diferente é o `raise EOFError()`. Se um dia o rpyc mudar essa
            função, o teste `test_dreno_*` avisa — ele exercita o laço real.
        """

        def serve(self, timeout=1, wait_for_lock=True, waiting=lambda: True):
            timeout = _Timeout(timeout)
            if self._bind_threads:
                return self._serve_bound(timeout, wait_for_lock)
            with self._recv_event:
                if not self._recvlock.acquire(False):
                    if wait_for_lock:
                        if not waiting():
                            return False
                        return self._recv_event.wait(timeout.timeleft())
                    return False
            if not waiting():
                self._recvlock.release()
                with self._recv_event:
                    self._recv_event.notify_all()
                return False
            try:
                data = None
                data = self._channel.poll(timeout) and self._channel.recv()
            except Exception as exc:
                self._recvlock.release()
                if isinstance(exc, EOFError):
                    self.close()
                raise
            else:
                if data:
                    self._dispatch(data)
                    # ── ÚNICO DESVIO DO ORIGINAL ──────────────────────────
                    #   Resposta "ocupado" JÁ foi posta na fila de envio
                    #   (`_serve` faz o `_send` antes de voltar). Encerrar
                    #   aqui faz `serve_all` sair, o `finally` do servidor
                    #   fechar o socket, e o cliente receber o JSON de
                    #   recusa em vez de um timeout de 30 s.
                    if getattr(self, "_servidor_ocupado", False):
                        self._servidor_ocupado = False
                        raise EOFError()
                    return True
            return False


def main() -> int:
    ap = argparse.ArgumentParser(description="Ponte RPyC MT5 (roda no Wine).")
    ap.add_argument("-p", "--port", type=int, default=18812, help="porta TCP (default 18812)")
    ap.add_argument("--host", default="localhost", help="interface de bind (default localhost)")
    args = ap.parse_args()

    print(f">>> mt5server escutando em {args.host}:{args.port}", flush=True)
    # UM `initialize()` NO PROCESSO PRINCIPAL, antes de qualquer thread.
    #
    #   O `MetaTrader5` do Windows mantém a sessão em estado de MÓDULO. Quando
    #   cada `exposed_*` faz `import MetaTrader5` dentro de uma thread do
    #   ThreadedServer, a primeira importação pode acontecer já numa thread
    #   e a sessão que ela abre não é a mesma que atende `market_book_get`:
    #   MEDIDO 01/12/2026 — `market_book_add` retornava True, `book_get`
    #   devolvia [] para sempre, enquanto o MESMO python.exe rodando o mesmo
    #   código fora do RPyC devolvia 10 níveis no primeiro poll.
    #
    #   Inicializar aqui garante que a sessão nasce no thread principal e os
    #   handlers só a REUSAM. `exposed_initialize` continua existindo (o
    #   cliente chama no `conectar()`), mas agora é idempotente barato.
    try:
        import MetaTrader5 as _mt5_boot  # noqa: PLC0415

        ok_boot = bool(_mt5_boot.initialize())
        print(f">>> MetaTrader5.initialize() no boot: {ok_boot} "
              f"{_mt5_boot.last_error()}", flush=True)
    except Exception as _e:  # noqa: BLE001 — sem MT5 o servidor ainda sobe
        print(f">>> MetaTrader5 indisponivel no boot: {_e}", flush=True)

    server = ThreadedServer(
        MT5Service,
        hostname=args.host,
        port=args.port,
        # `allow_exposed_attrs`: o cliente pode tocar APENAS nomes `exposed_*`.
        #   Sem isto, devolver um DICT já quebra: o RPyC tenta `d.get(...)` no
        #   cliente e `_check_attr` recusa (`cannot access 'get'`), porque a
        #   config padrão só libera `exposed_*` se `allow_exposed_attrs` está
        #   ligado. O comentário anterior ("devolvem só tipos primitivos, então
        #   não precisa") estava errado — exposed_initialize devolve dict.
        #
        # O QUE CONTINUA FECHADO (era o ponto de `allow_public_attrs False`):
        #   atributo PÚBLICO não-exposto continua negado, então `__class__`,
        #   `__reduce__` e `_simbolo` seguem inalcançáveis — que é o vetor de
        #   escape que importa. `allow_pickle` fica False: pickle arbitrário do
        #   cliente é execução no `__reduce__`.
        protocol_config={
            "allow_exposed_attrs": True,
            "allow_public_attrs": False,
            "allow_pickle": False,
        },
    )
    # GATE LIGADO ANTES DE ESCUTAR (07/12/2026)
    #   A instrumentação fica DESLIGADA por padrão e é ligada aqui: o módulo é
    #   importado por testes que exercitam os handlers direto (sem rpyc) e
    #   precisam que eles não disputem um lock global de teste.
    #
    #   Ligar DEPOIS de criar o servidor e ANTES de `start()` garante que
    #   nenhuma conexão chegue sem serialização.
    #
    #   A conexão usa `_ConnectionComDreno` (ver o patch): o gate responde
    #   "ocupado" e o dreno fecha o socket na hora, em vez de deixá-lo em
    #   CLOSE-WAIT esperando o cliente desistir.
    global _Conn
    _Conn = _ConnectionComDreno
    _GATE_ATIVO[0] = True
    print(f">>> serializacao explicita do MT5: ON "
          f"(espera={TETO_ESPERA_S:.0f}s, trabalho={TETO_TRABALHO_S:.0f}s)",
          flush=True)
    try:
        server.start()
    except KeyboardInterrupt:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
