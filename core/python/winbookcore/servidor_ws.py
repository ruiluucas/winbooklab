"""WebSocket para o app Electron — o único canal de saída do core.

MIGRADO PARA PICOWS (02/12/2026)
    Antes: `websockets` (17.4), que aloca um objeto Python por frame e
    passa pelo protocolo do asyncio. Agora: `picows` (2.3.2), que trabalha
    sobre buffer e entrega `WSFrame` direto do socket.

    O QUE A MEDIÇÃO DISSE ANTES (e por que a migração é por robustez, não
    por latência)
        - Entrega entre frames: p50 100,69 ms — exatamente `INTERVALO_PUSH`.
          O ritmo é o timer, não a biblioteca: trocar de lib não muda isso.
        - `json.dumps` do frame: 10,3 µs. A 10 Hz, 0,10 ms/s de CPU.
        - Com 1 ou 5 clientes o custo de serializar é o MESMO, porque o
          frame é montado UMA vez e transmitido a todos.

        Ou seja: picows não resolve gargalo nenhum aqui. O ganho é
        throughput por conexão e menos objetos por frame — importa quando
        houver dezenas de clientes ou frames grandes, e é o caminho que a
        biblioteca mantém.

CONTRATO (espelha app/renderer/nucleo/contrato.js)
    push a cada 100 ms:
        {"tipo":"estado","dados":{ts,mid,ladder,zonas,pernadas,alvo,stop,
                                  posicao,trades,stats,sigma,ponte,...}}
      - `ts` em SEGUNDOS (contrato.js descarta a mensagem sem ts);
      - `ponte` = "desligada"|"ligando"|"ligada": estado da leitura do MT5.
      - `pernadas` e CONTAGEM (contrato.js faz num(d.pernadas, 0));
      - `ladder` = [[lado, preco, volume], ...] com lado 1=ask, 2=bid;
      - `zonas` = [[lo, hi], ...];
      - `posicao` = {entrada, direcao, alvoPreco, stopPreco} ou null;
      - `sigma` >= 0 ou null — `num(d.sigma)` precisa existir.
    recebe:
        {"cmd":"ligar","modo":"paper"|"real","confirmacao":"..."}
            abre a ponte MT5 e autoriza a estrategia (o ack vem DEPOIS);
        {"cmd":"parar"}
            fecha as conexoes e as threads de leitura.
        {"cmd":"ping"} -> {"tipo":"pong"}

AUTORIZACAO DE ORDEM E AQUI, NO SERVIDOR
    `modo: "real"` exige `confirmacao == "CONFIRMO"`. O app nao decide isso:
    o campo vem do operador, a validacao acontece neste processo. Alem disso o
    envio real ainda depende de MT5_ALLOW_TRADING=1 na capacidade (mt5_cliente).
    Dois cadeados para a operacao irreversivel.

ESCUTA EM 127.0.0.1 POR PADRÃO (auditoria 02/12/2026, achado #2)
    Antes o default era `0.0.0.0`, com o argumento de que "no compose o WS é
    publicado pelo mapeamento de porta". Esse argumento caducou: o serviço
    `core` roda com `network_mode: host`, onde NÃO existe mapeamento — o bind
    do processo é o bind real da máquina. Com `0.0.0.0` o WebSocket ficava
    acessível de qualquer aparelho da LAN (medido: `ss -lnt` -> 0.0.0.0:8765),
    e ele aceita comandos `ligar`/`parar` sem autenticação.

    Agora o default falha FECHADO: sem `WBL_WS_HOST` no ambiente, escuta só em
    loopback. Para expor de propósito, defina a variável de forma explícita.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time

from picows import (
    WSCloseCode,
    WSFrame,
    WSListener,
    WSMsgType,
    ws_create_server,
)

# Vem do domínio, não mais de `estrategia.py` (removido em 01/12/2026).
from .dominio.parametros import CONFIRMACAO_REAL
from .politica_ws import avalia_handshake

log = logging.getLogger("core.ws")
# O loop asyncio congelado é o sintoma MAIS confuso possível: o app mostra
# tela parada e não há erro no log. Com o debug do asyncio, uma tarefa que
# passa de 1 s aparece com o traceback inteiro (WBL_DEBUG_LENTO=1).
logging.getLogger("asyncio").setLevel(logging.WARNING)
# O picows loga cada conexão em INFO com recvbuf/sendbuf/mask_impl — ruído a
# 1 linha por reconexão do app. O que importa (conectou/saiu) já é logado
# pelo `_Cliente`, com o peer.
logging.getLogger("picows").setLevel(logging.WARNING)

HOST = os.getenv("WBL_WS_HOST", "127.0.0.1")
PORTA = int(os.getenv("WBL_WS_PORT_CONTAINER", "8765"))
INTERVALO_PUSH = 0.1
MAX_CLIENTE_MB = int(os.getenv("WBL_WS_MAX_MSG", "4"))


def envelope_estado(dados):
    return json.dumps({"tipo": "estado", "dados": dados},
                      separators=(",", ":"), default=_json_default)


def _json_default(o):
    # datetime/Decimal nunca deveriam chegar aqui, mas se chegarem a mensagem
    # nao pode morrer no meio do push (o app perde o frame inteiro).
    if hasattr(o, "isoformat"):
        return o.isoformat()
    return float(o)


def _para_bytes(obj) -> bytes:
    """picows envia BYTES; o contrato é JSON UTF-8.

    `json.dumps().encode()` mediu 10,2 µs contra 10,3 µs do `dumps` puro —
    o encode é ruído. Serializar direto para bytes só quando o produtor já
    entrega str evita uma camada de conversão no caminho quente.
    """
    if isinstance(obj, bytes):
        return obj
    if isinstance(obj, str):
        return obj.encode("utf-8")
    return json.dumps(obj, separators=(",", ":"),
                      default=_json_default).encode("utf-8")


class _Cliente(WSListener):
    """Um cliente conectado. O picows entrega frame a frame, sem async for."""

    def __init__(self, servidor: "ServidorWS"):
        self.servidor = servidor
        #: Preenchido no `on_ws_connected` — o `WSUpgradeRequest` do picows
        #: só carrega headers/method/path/version, NÃO o endereço remoto
        #: (checado com `dir()` na 2.3.2). Tentar ler `request.remote_address`
        #: dava sempre None, e o log de auditoria ficava sem saber quem entrou.
        self.peer = None

    def on_ws_connected(self, transport):
        # `underlying_transport` é o asyncio.Transport; `get_extra_info`
        # devolve o peer real.
        try:
            self.peer = transport.underlying_transport.get_extra_info("peername")
        except Exception:  # noqa: BLE001 — log nunca derruba conexão
            self.peer = None
        self.servidor.clientes.add(transport)
        log.info("cliente conectado %s (%d total)",
                 self.peer, len(self.servidor.clientes))
        # Estado imediato: o app não deve esperar 100 ms para desenhar.
        # `notify` agenda no loop de I/O do picows — nunca bloqueia.
        self.servidor._manda_estado(transport)

    def on_ws_frame(self, transport, frame: WSFrame):
        if frame.msg_type == WSMsgType.CLOSE:
            transport.disconnect()
            return
        if frame.msg_type == WSMsgType.PING:
            # picows responde PONG sozinho (`enable_auto_pong=True`); nada a
            # fazer aqui. Deixar explícito para não parecer esquecimento.
            return
        if frame.msg_type != WSMsgType.TEXT:
            return
        bruto = frame.get_payload_as_utf8_text()
        # O tratamento de comando é async (abre/fecha a ponte: RPC de
        # segundos). Agenda como task para não segurar o leitor do socket.
        asyncio.create_task(self.servidor._comando(transport, bruto))

    def on_ws_disconnected(self, transport):
        self.servidor.clientes.discard(transport)
        log.info("cliente saiu %s (%d total)",
                 self.peer, len(self.servidor.clientes))


class ServidorWS:
    """Broadcast de estado + comandos. Nao conhece o coletor: recebe callables.

    `provedor()` devolve o dict de estado pronto, `tratar_cmd` aplica cmd.
    """

    def __init__(self, provedor_estado, tratar_cmd, host=HOST, porta=PORTA):
        self.provedor = provedor_estado
        self.tratar_cmd = tratar_cmd
        self.host = host
        self.porta = porta
        #: Transports picows, não objetos de conexão do `websockets`.
        self.clientes: set = set()
        self.enviados = 0
        self.erros_envio = 0
        self.ultimo_frame = 0
        self._servidor = None
        self._tarefa_push = None
        self._parar = asyncio.Event()

    # ----------------------------------------------------------- envio
    def _manda_estado(self, transport) -> None:
        """Empurra o estado corrente para um cliente."""
        try:
            dado = self.provedor()
        except Exception:  # noqa: BLE001
            log.exception("provedor de estado falhou")
            return
        self._manda_raw(transport, {"tipo": "estado", "dados": dado})

    def _manda_raw(self, transport, obj) -> None:
        try:
            transport.send(WSMsgType.TEXT, _para_bytes(obj))
        except Exception:  # noqa: BLE001
            self.erros_envio += 1

    def _manda_frame(self, frame: str) -> None:
        """Broadcast de um frame JÁ serializado para todos os clientes.

        Serializar uma vez e mandar o mesmo buffer é o que mantém o custo
        independente do número de clientes. Medido: 10,3 µs por frame.
        """
        dado = frame.encode("utf-8")
        mortos = []
        for transport in list(self.clientes):
            try:
                transport.send(WSMsgType.TEXT, dado)
                self.enviados += 1
            except Exception:  # noqa: BLE001
                self.erros_envio += 1
                mortos.append(transport)
        for transport in mortos:
            self.clientes.discard(transport)

    # ---------------------------------------------------------- comandos
    async def _comando(self, transport, bruto: str) -> None:
        try:
            msg = json.loads(bruto) if isinstance(bruto, (str, bytes)) else bruto
        except (ValueError, TypeError):
            self._manda_raw(transport, {"tipo": "erro", "msg": "json invalido"})
            return
        if not isinstance(msg, dict):
            self._manda_raw(transport, {"tipo": "erro", "msg": "comando invalido"})
            return
        cmd = str(msg.get("cmd", "")).lower()
        if cmd == "ping":
            self._manda_raw(transport, {"tipo": "pong", "ts": time.time()})
            return
        try:
            # `ligar`/`parar` abrem e fecham a ponte MT5: RPC com prazo de
            # segundos e join de thread. Na thread do loop isso travava o push
            # e o `ping` — o app via a tela congelar justamente no clique.
            r = await asyncio.to_thread(self.tratar_cmd, msg)
        except Exception as e:  # noqa: BLE001
            log.exception("comando falhou: %s", msg)
            r = {"ok": False, "msg": f"erro: {str(e)[:120]}"}
        self._manda_raw(transport, {"tipo": "ack", "cmd": cmd, **(r or {})})

    # -------------------------------------------------------------- push
    async def _push(self):
        """Publica o estado a INTERVALO_PUSH. O provedor roda FORA do loop.

        POR QUE `to_thread`
            `self.provedor()` é síncrono e toma `estado.lock` — o mesmo lock do
            coletor. Chamado direto aqui, ele rodaria NO event loop: se o
            coletor estiver dentro do lock, o loop inteiro para, e param junto
            o envio dos frames E o tratamento de comandos (`ligar`, `parar`).
            Medido: coletor 30 ms no lock -> frame levou 29 ms.

            Levando a montagem para uma thread, o pior caso vira "o frame
            atrasa". O custo de `montar_estado` é 7 µs (p95 10 µs), folgado
            no orçamento de 100 ms.
        """
        while not self._parar.is_set():
            ini = time.monotonic()
            if self.clientes:
                try:
                    # Uma thread só: frames não se atropelam nem invertem ordem.
                    frame = await asyncio.to_thread(
                        lambda: envelope_estado(self.provedor()))
                except Exception:  # noqa: BLE001
                    log.exception("provedor de estado falhou")
                    frame = None
                if frame is not None:
                    self._manda_frame(frame)
                    self.ultimo_frame = time.time()
            gasto = time.monotonic() - ini
            try:
                await asyncio.wait_for(self._parar.wait(),
                                       timeout=max(0.0, INTERVALO_PUSH - gasto))
            except asyncio.TimeoutError:
                pass

    # ------------------------------------------------------------ ciclo
    async def iniciar(self):
        def fabrica(request):
            """Decide se esta conexão entra. `_request` era ignorado.

            O `request` carrega os headers do handshake (`transport.request`
            no picows). É a ÚNICA oportunidade de recusar: depois do upgrade
            aceito a conexão já está de pé.

            Recusar aqui = levantar no factory; o picows fecha o socket sem
            completar o upgrade, e o cliente recebe erro em vez de estado.
            """
            headers = getattr(request, "headers", None)
            caminho = getattr(request, "path", None)
            aceito, motivo = avalia_handshake(
                dict(headers) if headers else {}, caminho)
            if not aceito:
                log.warning("WebSocket recusado: %s", motivo)
                raise PermissionError(motivo)
            return _Cliente(self)

        self._servidor = await ws_create_server(
            fabrica, self.host, self.porta,
            max_frame_size=MAX_CLIENTE_MB * 1024 * 1024,
            enable_auto_ping=True,
            auto_ping_idle_timeout=20,
            auto_ping_reply_timeout=20,
        )
        self._tarefa_push = asyncio.create_task(self._push(), name="ws-push")
        log.info("WebSocket (picows) em ws://%s:%d", self.host, self.porta)
        return self

    async def parar(self):
        self._parar.set()
        if self._tarefa_push is not None:
            self._tarefa_push.cancel()
            try:
                await self._tarefa_push
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._tarefa_push = None
        for transport in list(self.clientes):
            try:
                transport.disconnect(graceful=False)
            except Exception:  # noqa: BLE001
                pass
        self.clientes.clear()
        if self._servidor is not None:
            self._servidor.close()
            try:
                await self._servidor.wait_closed()
            except Exception:  # noqa: BLE001
                pass
            self._servidor = None
        log.info("WebSocket parado (enviados=%d erros=%d)",
                 self.enviados, self.erros_envio)

    def stats(self):
        return {"clientes": len(self.clientes), "enviados": self.enviados,
                "erros_envio": self.erros_envio, "ultimo_frame": self.ultimo_frame}


def valida_modo(msg):
    """(ok, modo, motivo). Fronteira de autorizacao — testavel sem socket."""
    modo = str(msg.get("modo", "paper")).lower()
    if modo not in ("paper", "real"):
        return False, None, f"modo desconhecido: {modo}"
    if modo == "real" and msg.get("confirmacao") != CONFIRMACAO_REAL:
        return False, None, "modo real exige confirmacao == CONFIRMO"
    return True, modo, None
