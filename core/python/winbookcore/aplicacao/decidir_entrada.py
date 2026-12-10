from __future__ import annotations

import logging
import secrets
import time

from ..dominio.execucao import (DESCONHECIDO, EXCESSO, NADA, PARCIAL, TUDO,
                                classifica)
from ..dominio.intencao import Intencao, novo_id, novo_id_sequencial
from ..dominio.porta_diario import PortaDiarioIntencoes
from ..dominio.parametros import VOLUME_POR_TRADE
from ..portas.saidas import ExecutorDeOrdem
from .sessao import SessaoA9

log = logging.getLogger("core.decidir_entrada")

def _id_padrao(etapa: str) -> str:
    return novo_id(etapa, int(time.time() * 1000), secrets.token_hex(3))

def _id_do_diario(diario, etapa: str) -> str:
    seq = diario.proximo_seq()
    return novo_id_sequencial(etapa, int(time.time() * 1000), seq)

class DecidirEntrada:

    def __init__(self, sessao: SessaoA9, executor: ExecutorDeOrdem | None = None,
                 diario: PortaDiarioIntencoes | None = None,
                 risco=None):
        self.sessao = sessao
        self.executor = executor
        self.risco = risco
        self.diario = diario
        self._fabricar_id = _id_padrao
        self._ultima_intencao: Intencao | None = None

    def _checa_risco(self, etapa: str) -> str | None:
        if etapa != "entrada" or self.risco is None:
            return None
        decisao = getattr(self.risco, "decisao", None)
        if decisao is None:
            return ("risco ainda nao avaliado — sem isso nao ha como saber "
                    "se o limite foi estourado")
        if decisao.get("permitido"):
            return None
        return str(decisao.get("motivo") or "bloqueado pelo risco")

    def _nova_intencao(self, etapa: str, direcao: int,
                       preco: float) -> Intencao | None:
        if self.diario is None:
            return None
        ident = (_id_do_diario(self.diario, etapa)
                 if hasattr(self.diario, "proximo_seq")
                 else self._fabricar_id(etapa))
        it = Intencao(
            id=ident,
            etapa=etapa,
            symbol=self.sessao.simbolo,
            direcao=int(direcao),
            volume=float(VOLUME_POR_TRADE),
            preco_planejado=float(preco),
            criada_em=time.time(),
            estado="criada",
        )
        self._ultima_intencao = it
        return it

    def _fecha_intencao(self, it: Intencao | None, estado: str,
                        **campos) -> None:
        if it is None or self.diario is None:
            return
        try:
            it.transita(estado, agora=time.time(), **campos)
            self.diario.atualizar(it)
        except OSError as e:  # noqa: BLE001
            log.error("[ordem] nao consegui gravar desfecho da intencao %s: %s",
                      it.id, e)

    def executar(self) -> dict | None:
        evento = self.sessao.passo()
        if evento is None:
            return None
        if self.sessao.modo == "real" and self.executor is not None:
            self._aplica_ordem(evento)
        return evento

    def _aplica_ordem(self, evento: dict) -> None:
        executor = self.executor
        if executor is None:
            return
        etapa = evento["evento"]
        direcao_posicao = int(evento["direcao"])
        direcao = -direcao_posicao if etapa == "saida" else direcao_posicao
        preco = evento["entrada"] if etapa == "entrada" else evento["saida"]

        bloqueio = self._checa_risco(etapa)
        if bloqueio is not None:
            self.sessao.ultimo_erro = (
                f"entrada BLOQUEADA pelo risco: {bloqueio}")
            log.warning("[ordem] %s", self.sessao.ultimo_erro)
            return

        intencao = self._nova_intencao(etapa, direcao, preco)
        if intencao is not None:
            try:
                self.diario.registrar(intencao)
            except OSError as e:  # noqa: BLE001 — disco cheio/readonly
                self.sessao.ultimo_erro = (
                    f"ordem {etapa}: NAO ENVIADA, diario indisponivel "
                    f"({str(e)[:80]}). Sem registro nao ha como reconciliar.")
                self.sessao.estado_indeterminado = {
                    "etapa": etapa,
                    "erro": "diario de intencoes indisponivel",
                    "motivo": "nao enviou: sem persistencia previa",
                    "desde": time.time(),
                }
                log.error("[ordem] %s", self.sessao.ultimo_erro)
                return

        ident = intencao.id if intencao is not None else None
        try:
            r = executor.enviar(etapa, direcao, VOLUME_POR_TRADE,
                                preco, self.sessao.simbolo, ident=ident)
        except TypeError as e:
            if "ident" not in str(e):
                self._fecha_intencao(intencao, "indeterminada",
                                     erro=str(e)[:120])
                self._reconcilia(etapa, evento, None, str(e)[:120])
                return
            try:
                r = executor.enviar(etapa, direcao, VOLUME_POR_TRADE,
                                    preco, self.sessao.simbolo)
            except Exception as e2:  # noqa: BLE001
                self._fecha_intencao(intencao, "indeterminada",
                                     erro=str(e2)[:120])
                self._reconcilia(etapa, evento, None, str(e2)[:120])
                return
        except Exception as e:  # noqa: BLE001 — ordem nunca derruba o sinal
            self._fecha_intencao(intencao, "indeterminada", erro=str(e)[:120])
            self._reconcilia(etapa, evento, None, str(e)[:120])
            return

        if getattr(r, "ok", False) and getattr(r, "confirmada", False):
            self._fecha_intencao(intencao, "confirmada",
                                 retcode=getattr(r, "retcode", None),
                                 preco_exec=getattr(r, "preco_exec", None),
                                 volume_exec=getattr(r, "volume_exec", None))
        elif getattr(r, "ok", False):
            self._fecha_intencao(intencao, "indeterminada",
                                 erro="executada sem preenchimento confirmado")
        else:
            self._fecha_intencao(intencao, "falhou",
                                 retcode=getattr(r, "retcode", None),
                                 erro=getattr(r, "detalhe", None))

        self._reconcilia(etapa, evento, r, None)

    def _reconcilia(self, etapa: str, evento: dict, r, erro: str | None) -> None:
        sessao = self.sessao

        if r is None:
            self._resolve_indeterminado(etapa, evento, erro)
            return

        if not r.ok:
            sessao.ultimo_erro = f"ordem {etapa}: {r.detalhe or 'falhou'}"
            self._desfaz(etapa, evento)
            return

        if not r.confirmada:
            sessao.ultimo_erro = (
                f"ordem {etapa}: execucao sem preenchimento confirmado "
                f"(preco_exec={r.preco_exec})")
            self._desfaz(etapa, evento)
            return

        exec_ = classifica(VOLUME_POR_TRADE,
                           getattr(r, "volume_exec", None),
                           getattr(r, "preco_exec", None))

        if exec_.tipo == NADA:
            sessao.ultimo_erro = (
                f"ordem {etapa}: corretora NAO executou volume "
                f"(volume_exec={r.volume_exec}) — {exec_.motivo}")
            self._desfaz(etapa, evento)
            return

        if exec_.tipo == DESCONHECIDO:
            sessao.estado_indeterminado = {
                "etapa": etapa, "erro": exec_.motivo,
                "motivo": "volume executado desconhecido",
                "desde": time.time(),
            }
            sessao.ultimo_erro = (
                f"ordem {etapa}: INDETERMINADA — {exec_.motivo}. "
                f"Estado NAO foi alterado.")
            log.error("[ordem] %s", sessao.ultimo_erro)
            return

        if exec_.tipo == EXCESSO:
            sessao.estado_indeterminado = {
                "etapa": etapa, "erro": exec_.motivo,
                "motivo": "volume executado acima do pedido",
                "desde": time.time(),
            }
            sessao.ultimo_erro = (
                f"ordem {etapa}: INDETERMINADA — {exec_.motivo}. "
                f"Conferir a mao antes de operar.")
            log.error("[ordem] %s", sessao.ultimo_erro)
            return

        sessao.ultimo_erro = (None if exec_.tipo == TUDO else
                              f"ordem {etapa}: {exec_.motivo}")
        p = getattr(sessao, "posicao", None)
        if p is not None and etapa == "entrada":
            self._adota_preenchimento(p, float(r.preco_exec),
                                      volume_real=exec_.adotar_volume,
                                      volume_pedido=VOLUME_POR_TRADE)
        elif etapa == "saida":
            ultimo = getattr(sessao, "ultimo_trade", None)
            if isinstance(ultimo, dict):
                ultimo["saida"] = float(r.preco_exec)
                if exec_.tipo == PARCIAL:
                    ultimo["volume_saida"] = exec_.adotar_volume

        if exec_.tipo == PARCIAL:
            log.warning("[ordem] execucao parcial: %s", exec_.motivo)

    @staticmethod
    def _adota_preenchimento(posicao: dict, preco_real: float,
                             volume_real: float | None = None,
                             volume_pedido: float | None = None) -> None:
        direcao = posicao["direcao"]
        alvo, stop = posicao["alvo"], posicao["stop"]
        posicao["entrada"] = preco_real
        posicao["alvoPreco"] = preco_real + direcao * alvo
        posicao["stopPreco"] = preco_real - direcao * stop
        if volume_real is not None:
            if volume_pedido is not None:
                posicao["volume_planejado"] = float(volume_pedido)
            posicao["volume"] = float(volume_real)

    def _resolve_indeterminado(self, etapa: str, evento: dict,
                               erro: str | None) -> None:
        sessao = self.sessao
        consulta = getattr(self.executor, "posicoes", None)
        negocios = getattr(self.executor, "negocios", None)

        if not callable(consulta):
            sessao.estado_indeterminado = {
                "etapa": etapa,
                "erro": erro or "excecao",
                "motivo": "executor sem consulta de posicoes",
                "desde": time.time(),
            }
            sessao.ultimo_erro = (
                f"ordem {etapa}: INDETERMINADA (sem consulta) — "
                f"{erro or 'excecao'}. Estado NAO foi alterado.")
            log.error("[ordem] INDETERMINADO sem consulta: %s", sessao.ultimo_erro)
            return

        try:
            abertas = consulta()
        except Exception:  # noqa: BLE001 — a consulta pode não existir/não responder
            abertas = None
        if abertas is None:
            sessao.estado_indeterminado = {
                "etapa": etapa,
                "erro": erro or "excecao",
                "motivo": "positions_get indisponivel",
                "desde": time.time(),
            }
            sessao.ultimo_erro = (
                f"ordem {etapa}: INDETERMINADA (corretora inacessivel) — "
                f"{erro or 'excecao'}. Estado NAO foi alterado.")
            log.error("[ordem] INDETERMINADO sem resposta da corretora: %s",
                      sessao.ultimo_erro)
            return

        tem_posicao = bool(abertas)

        if tem_posicao:
            p = abertas[0]
            if etapa == "entrada" and getattr(sessao, "posicao", None) is not None:
                self._adota_preenchimento(sessao.posicao,
                                          float(p.get("price_open") or 0.0))
            sessao.ultimo_erro = (
                f"ordem {etapa}: resposta perdida, mas a corretora EXECUTOU "
                f"(ticket={p.get('ticket')}, preco={p.get('price_open')}). "
                f"Estado adotado, nao desfeito.")
            sessao.estado_indeterminado = None
            log.warning("[ordem] reconciliado por consulta: %s",
                        sessao.ultimo_erro)
            return

        fechou = None
        if callable(negocios):
            agora = int(time.time())
            deals = negocios(agora - 600, agora)
            if deals:
                fechou = deals[-1]

        if fechou is not None and etapa == "entrada":
            sessao.ultimo_erro = (
                f"ordem {etapa}: executada e ja fechada "
                f"(deal={fechou.get('ticket')}, preco={fechou.get('price')}). "
                f"Estado virtual desfeito — a posicao nao existe mais.")
            sessao.estado_indeterminado = None
            self._desfaz(etapa, evento)
            log.warning("[ordem] executou e fechou: %s", sessao.ultimo_erro)
            return

        sessao.ultimo_erro = (
            f"ordem {etapa}: falhou e a corretora CONFIRMA que nao ha "
            f"posicao — {erro or 'excecao'}")
        sessao.estado_indeterminado = None
        self._desfaz(etapa, evento)

    def _desfaz(self, etapa: str, evento: dict) -> None:
        sessao = self.sessao
        if etapa == "entrada":
            sessao.posicao = None
            return
        if getattr(sessao, "posicao", None) is None:
            entrada = evento.get("entrada")
            direcao = int(evento["direcao"])
            alvo = evento.get("alvo")
            stop = evento.get("stop")
            if entrada is None or alvo is None or stop is None:
                sessao.ultimo_erro = (
                    "ordem saida: recusada e SEM dados para restaurar a posicao "
                    "— reconciliar manualmente contra a corretora")
                return
            sessao.posicao = {
                "abre": evento.get("ts"),
                "entrada": entrada,
                "direcao": direcao,
                "borda": evento.get("borda"),
                "alvo": alvo,
                "stop": stop,
                "alvoPreco": entrada + direcao * alvo,
                "stopPreco": entrada - direcao * stop,
                "restaurada": True,
            }

__all__ = ["DecidirEntrada"]
