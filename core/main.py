"""Orquestrador do core — PID 1 quando roda no container.

    MT5 --RPyC--> coletor (threads) --> Estado em memoria --> MotorA9 (mesmo processo)
                                                  |                    |
                                                  +--> Gravador (lote, 1 s)   +--> WS :8765

ORDEM DO DESENHO, que e o ponto todo: estrategia le a MEMORIA, nunca o banco.
O banco e escrito depois, em lote, e se ele cair o sinal continua.

SHUTDOWN
    SIGTERM/SIGINT -> para o WS, para o coletor (join), faz drain do gravador e
    sai com 0. Nao usa `sys.exit` sem flush: imprime o resumo e deixa o
    interpretador fechar. PID 1 ignorando SIGTERM faz `docker stop` esperar
    ate matar na marra, e a ultima sessao fica sem drain no banco.
"""
from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import time

# O pacote vive em `core/python/winbookcore`. No container o PYTHONPATH ja
# aponta para /app/python, mas rodar da raiz (`python main.py`) sem essa
# variavel precisa funcionar tambem — sem isso e ModuleNotFoundError.
_AQUI = os.path.dirname(os.path.abspath(__file__))
_PY = os.path.join(_AQUI, "python")
if _PY not in sys.path:
    sys.path.insert(0, _PY)

from winbookcore import banco
from winbookcore.coletor import Estado, Coletor
from winbookcore.estrategia import MotorA9
from winbookcore.servidor_ws import ServidorWS, valida_modo

log = logging.getLogger("core")

SIMBOLO = os.getenv("WBL_SIMBOLO", "WINZ26")
PASSO_S = float(os.getenv("WBL_PASSO_S", "0.1"))


def configura_log():
    nivel = getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO)
    logging.basicConfig(
        level=nivel,
        format="%(asctime)s %(levelname)-7s %(name)-16s %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,   # flush garantido no shutdown
        force=True)


class Core:
    def __init__(self, simbolo=SIMBOLO):
        self.simbolo = simbolo
        # O Estado pertence ao Coletor: e ELE que escreve. Criar um segundo
        # aqui fazia o main ler um objeto vazio (n_snap=0 com 104 snaps lidos).
        self.coletor = Coletor(simbolo)
        self.motor = MotorA9(simbolo, modo="paper", envia_ordem=self._envia_ordem)
        self.gravador = banco.Gravador(simbolo)
        self.ws: ServidorWS | None = None
        self.parando = False
        self.t_ciclo_ms = 0.0
        self.n_ciclos = 0
        self.n_eventos = 0
        self.ultimo_evento = None

    @property
    def estado(self) -> Estado:
        return self.coletor.estado

    # -------------------------------------------------------------- comandos
    def _envia_ordem(self, etapa, direcao, volume, preco):
        if self.coletor is None or self.coletor.cli_tick is None:
            raise RuntimeError("sem conexao com a ponte para enviar ordem")
        return self.coletor.cli_tick.envia_ordem(etapa, direcao, volume, preco,
                                                 simbolo=self.simbolo)

    def tratar_cmd(self, msg):
        """Ponto unico de autorizacao dos comandos do app."""
        cmd = str(msg.get("cmd", "")).lower()
        if cmd == "ligar":
            ok, modo, motivo = valida_modo(msg)
            if not ok:
                log.warning("ligar recusado: %s", motivo)
                return {"ok": False, "msg": motivo}
            r = self.motor.ligar(modo, msg.get("confirmacao"))
            log.info("comando ligar modo=%s -> %s", modo, r)
            return r
        if cmd == "parar":
            r = self.motor.parar()
            log.info("comando parar -> %s", r)
            return r
        return {"ok": False, "msg": f"comando desconhecido: {cmd}"}

    # --------------------------------------------------------- estado pro WS
    def snapshot_ws(self):
        """Dict do contrato. Le a memoria; nunca toca banco nem ponte."""
        with self.estado.lock:
            snap = self.estado.snapshot
        e = self.motor.estado()
        agora = time.time()
        ladder = []
        ts = agora
        mid = None
        bid = ask = None
        if snap is not None:
            ts = snap.ts.timestamp()
            mid = snap.mid
            bid, ask = snap.bid, snap.ask
            # bid primeiro (melhor para o pior), depois ask (melhor para o pior):
            # a mesma leitura de cima para baixo que o bookmap desenha
            bids = sorted([(p, v) for (l, p), v in self.estado.ladder.items() if l == 2],
                          key=lambda t: -t[0])
            asks = sorted([(p, v) for (l, p), v in self.estado.ladder.items() if l == 1],
                          key=lambda t: t[0])
            ladder = [[2, p, v] for p, v in bids] + [[1, p, v] for p, v in asks]
        dados = {
            "ts": ts,
            "mid": mid,
            "bid": bid,
            "ask": ask,
            "spread": None if bid is None else ask - bid,
            "ladder": ladder,
            "zonas": e["zonas"],
            "pernadas": e["pernadas"],
            "pernada_mediana": e["pernada_mediana"],
            "alvo": e["alvo"],
            "stop": e["stop"],
            "posicao": e["posicao"],
            "trades": e["trades"],
            "stats": e["stats"],
            "sigma": e["sigma"],
            "ativo": e["ativo"],
            "modo": e["modo"],
            "agressao": self.motor.agressao(),
            "coleta": self.estado.stats(),
            "arquivo": self.gravador.stats(),
            "motor": {"ciclo_ms": round(self.t_ciclo_ms, 2), "ciclos": self.n_ciclos},
            "erro": e["erro"],
        }
        return dados

    # ----------------------------------------------------------------- ciclo
    def ciclo_estrategia(self):
        """Le memoria -> motor. Roda no loop asyncio, mas o trabalho e CPU curto."""
        ini = time.perf_counter()
        snap = self.estado.snapshot
        if snap is not None:
            ts = snap.ts.timestamp()
            # mid entra pelo motor (janelas curtas e do dia); a agressao vem da
            # deque de ticks do coletor, filtrada na mesma janela de 30 s
            self.motor.empurra(snap.mid, ts)
            with self.estado.lock:
                ticks = [t for t in self.estado.ticks if t.ts.timestamp() >= ts - 30]
            self.motor._ticks.clear()
            for t in ticks:
                if t.lado:
                    self.motor._ticks.append((t.ts.timestamp(), t.lado))
        ev = self.motor.passo()
        if ev is not None:
            self.n_eventos += 1
            self.ultimo_evento = ev
            self.gravador.empurra_decisao(ev)
            log.info("EVENTO %s %s pnl=%s motivo=%s", ev.get("evento"),
                     ev.get("direcao"), ev.get("pnl"), ev.get("motivo"))
        self.t_ciclo_ms = (time.perf_counter() - ini) * 1000
        self.n_ciclos += 1

    def arquiva(self):
        """Empurra o que acabou de ser lido para o gravador. Ultimo passo."""
        snap = self.estado.snapshot
        if snap is not None and snap.t_recv_ns != getattr(self, "_arquivado", None):
            self._arquivado = snap.t_recv_ns
            self.gravador.empurra_book(snap)
        with self.estado.lock:
            ticks = list(self.estado.ticks)
            ult = self.estado.ultimo_tick_ts
            limite = int(time.time()) - 2
            ags = [a for s, a in self.estado.agregado.items() if s < limite]
        for tk in ticks:
            key = (tk.time_msc, tk.t_recv_ns)
            if key <= getattr(self, "_ultimo_tick_arq", (-1, -1)):
                continue
            self._ultimo_tick_arq = key
            self.gravador.empurra_tick(tk)
        for a in ags:
            self.gravador.empurra_agregado(a)
            self.estado.agregado.pop(a["ts"], None)

    async def rodar(self):
        self.gravador.iniciar()

        # aquecimento: SELECT unico, fora do loop de decisao
        mids = await asyncio.to_thread(banco.ler_mids_do_dia, None, self.simbolo)
        if mids:
            n = self.motor.aquece(mids)
            log.info("aquecido com %d mids do dia", n)

        self.coletor = Coletor(self.simbolo)
        await asyncio.to_thread(self.coletor.prepara)
        self.coletor.iniciar()

        self.ws = ServidorWS(self.snapshot_ws, self.tratar_cmd)
        await self.ws.iniciar()

        log.info("core ativo: %s | estrategia em paper (ligar pelo app)",
                 self.simbolo)
        ult_arquivo = ult_log = 0.0
        while not self.parando:
            await asyncio.sleep(PASSO_S)
            if self.coletor.estado.n_snap == 0:
                continue
            self.ciclo_estrategia()
            agora = time.time()
            if agora - ult_arquivo >= 0.2:
                self.arquiva()
                ult_arquivo = agora
            if agora - ult_log >= 30:
                ult_log = agora
                st = self.estado.stats()
                log.info("snap=%d tick=%d mid=%.1f lat=%sms p95=%sms ciclo=%.2fms "
                         "buffer=%s",
                         st["n_snap"], st["n_tick"],
                         self.estado.snapshot.mid if self.estado.snapshot else 0,
                         st["lat_med"], st["lat_p95"], self.t_ciclo_ms,
                         self.gravador.stats()["buffer"])

    async def encerrar(self):
        if self.parando:
            return
        self.parando = True
        log.info("encerrando...")
        if self.ws is not None:
            await self.ws.parar()
        if self.coletor is not None:
            await asyncio.to_thread(self.coletor.parar)
        self.arquiva()
        await asyncio.to_thread(self.gravador.parar)
        log.info("resumo: snap=%d tick=%d eventos=%d gravados=%s descartados=%d",
                 self.estado.n_snap, self.estado.n_tick, self.n_eventos,
                 self.gravador.stats()["gravados"], self.gravador.descartados)


async def amain():
    core = Core()
    loop = asyncio.get_running_loop()
    parada = asyncio.Event()

    def pede_parada(sig):
        log.info("sinal %s recebido", signal.Signals(sig).name if hasattr(signal, 'Signals') else sig)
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
    if tarefa in feito:
        exc = tarefa.exception()
        if exc:
            log.error("core caiu: %s", exc, exc_info=exc)
    await core.encerrar()
    if tarefa in feito and not tarefa.cancelled() and tarefa.exception():
        return 1
    return 0


def main():
    configura_log()
    log.info("core iniciando: simb=%s MT5_HOST=%s MT5_PORT=%s pid=%d",
             SIMBOLO, os.getenv("MT5_HOST", "mt5"), os.getenv("MT5_PORT", "8001"),
             os.getpid())
    codigo = 0
    try:
        codigo = asyncio.run(amain())
    except KeyboardInterrupt:
        log.info("interrompido pelo teclado")
    finally:
        logging.shutdown()
    return codigo


if __name__ == "__main__":
    sys.exit(main())
