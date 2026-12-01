"""WebSocket para o app Electron — o unico canal de saida do core.

CONTRATO (espelha app/renderer/nucleo/contrato.js)
    push  a cada 100 ms:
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

import websockets

# Vem do domínio, não mais de `estrategia.py` (removido em 01/12/2026).
from .dominio.parametros import CONFIRMACAO_REAL

log = logging.getLogger("core.ws")
# O loop asyncio congelado é o sintoma MAIS confuso possível: o app mostra
# tela parada e não há erro no log. Com o debug do asyncio, uma tarefa que
# passa de 1 s aparece com o traceback inteiro (WBL_DEBUG_LENTO=1).
logging.getLogger("asyncio").setLevel(logging.WARNING)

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


class ServidorWS:
    """Broadcast de estado + comandos. Nao conhece o coletor: recebe callables.

    `provedor()` devolve o dict de estado pronto (sem ladder), `aplicador`
    aplica cmd, `estado_ladder()` entrega a ladder corrente.
    """

    def __init__(self, provedor_estado, tratar_cmd, host=HOST, porta=PORTA):
        self.provedor = provedor_estado
        self.tratar_cmd = tratar_cmd
        self.host = host
        self.porta = porta
        self.clientes: set = set()
        self.enviados = 0
        self.erros_envio = 0
        self.ultimo_frame = 0
        self._servidor = None
        self._tarefa_push = None
        self._parar = asyncio.Event()

    async def _handler(self, ws):
        peer = getattr(ws, "remote_address", None)
        self.clientes.add(ws)
        log.info("cliente conectado %s (%d total)", peer, len(self.clientes))
        try:
            # estado imediato: o app nao deve esperar 100 ms para desenhar
            await self._manda(ws, self.provedor())
            async for bruto in ws:
                await self._comando(ws, bruto)
        except websockets.ConnectionClosed:
            pass
        except Exception:  # noqa: BLE001
            log.exception("erro no handler do cliente")
        finally:
            self.clientes.discard(ws)
            log.info("cliente saiu %s (%d total)", peer, len(self.clientes))

    async def _comando(self, ws, bruto):
        try:
            msg = json.loads(bruto) if isinstance(bruto, (str, bytes)) else bruto
        except (ValueError, TypeError):
            await self._manda_raw(ws, {"tipo": "erro", "msg": "json invalido"})
            return
        if not isinstance(msg, dict):
            await self._manda_raw(ws, {"tipo": "erro", "msg": "comando invalido"})
            return
        cmd = str(msg.get("cmd", "")).lower()
        if cmd == "ping":
            await self._manda_raw(ws, {"tipo": "pong", "ts": time.time()})
            return
        try:
            # `ligar`/`parar` abrem e fecham a ponte MT5: RPC com prazo de
            # segundos e join de thread. Na thread do loop isso travava o push
            # e o `ping` — o app via a tela congelar justamente no clique.
            r = await asyncio.to_thread(self.tratar_cmd, msg)
        except Exception as e:  # noqa: BLE001
            log.exception("comando falhou: %s", msg)
            r = {"ok": False, "msg": f"erro: {str(e)[:120]}"}
        await self._manda_raw(ws, {"tipo": "ack", "cmd": cmd, **(r or {})})

    async def _manda(self, ws, dados):
        await self._manda_raw(ws, {"tipo": "estado", "dados": dados})

    async def _manda_raw(self, ws, obj):
        try:
            await ws.send(json.dumps(obj, separators=(",", ":"), default=_json_default))
        except websockets.ConnectionClosed:
            pass
        except Exception:  # noqa: BLE001
            self.erros_envio += 1

    async def _push(self):
        """Publica o estado a INTERVALO_PUSH. O provedor roda FORA do loop.

        POR QUE `to_thread` (auditoria 02/12/2026, arquitetura)
            `self.provedor()` é síncrono e toma `estado.lock` — o mesmo lock do
            coletor. Chamado direto aqui, ele roda NO event loop: se o coletor
            estiver dentro do lock, o loop inteiro para, e param junto o
            envio dos frames E o tratamento de comandos do app (`ligar`,
            `parar`). Medido: coletor 30 ms no lock -> frame levou 29 ms, e
            nenhum comando processado nesse intervalo.

            Levando a montagem para uma thread, o pior caso vira "o frame
            atrasa"; o loop continua respondendo. O custo medido de
            `montar_estado` é 7 µs (p95 10 µs), então o overhead do
            `to_thread` é folgado no orçamento de 100 ms.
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
                    mortos = []
                    for ws in list(self.clientes):
                        try:
                            await ws.send(frame)
                            self.enviados += 1
                        except websockets.ConnectionClosed:
                            mortos.append(ws)
                        except Exception:  # noqa: BLE001
                            self.erros_envio += 1
                            mortos.append(ws)
                    for ws in mortos:
                        self.clientes.discard(ws)
                    self.ultimo_frame = time.time()
            gasto = time.monotonic() - ini
            try:
                await asyncio.wait_for(self._parar.wait(),
                                       timeout=max(0.0, INTERVALO_PUSH - gasto))
            except asyncio.TimeoutError:
                pass

    async def iniciar(self):
        self._servidor = await websockets.serve(
            self._handler, self.host, self.porta,
            max_size=MAX_CLIENTE_MB * 1024 * 1024,
            ping_interval=20, ping_timeout=20)
        self._tarefa_push = asyncio.create_task(self._push(), name="ws-push")
        log.info("WebSocket em ws://%s:%d", self.host, self.porta)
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
        for ws in list(self.clientes):
            try:
                await ws.close(code=1001, reason="core encerrando")
            except Exception:  # noqa: BLE001
                pass
        self.clientes.clear()
        if self._servidor is not None:
            self._servidor.close()
            await self._servidor.wait_closed()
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
