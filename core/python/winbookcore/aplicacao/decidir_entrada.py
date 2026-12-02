"""Caso de uso: decidir entrada/saída e aplicar o efeito pela porta.

AQUI É ONDE A ANTIGA VIOLAÇÃO V1 FOI CORRIGIDA
    Antes o `MotorA9` (domínio) chamava um `callable` de envio de ordem. Agora:

        SessaoA9.passo()  ->  devolve o EVENTO (domínio/aplicação)
        DecidirEntrada.executar()  ->  lê o evento e, se `real`, chama a PORTA

    O domínio não conhece `ExecutorDeOrdem`. A aplicação conhece a porta.
    O adaptador sabe que é MT5. Um teste passa um executor falso e prova que
    `paper` não manda nada e `real` manda — sem rede.

DUAS TRAVAS (ADR-0004)
    1. autorização: só em `real` E com CONFIRMO validado na fronteira;
    2. capacidade: o adaptador recusa se `MT5_ALLOW_TRADING != 1`.
    Este caso de uso aplica (1); o adaptador aplica (2). Erro de ordem é
    registrado e NÃO derruba o loop de sinal.
"""
from __future__ import annotations

import logging
import time

from ..dominio.parametros import VOLUME_POR_TRADE
from ..portas.saidas import ExecutorDeOrdem

log = logging.getLogger("core.decidir_entrada")
from .sessao import SessaoA9


class DecidirEntrada:
    """Avalia a sessão e aplica o efeito de ordem quando cabível."""

    def __init__(self, sessao: SessaoA9, executor: ExecutorDeOrdem | None = None):
        self.sessao = sessao
        self.executor = executor

    def executar(self) -> dict | None:
        """Avança um passo. Devolve o evento (para gravar/publicar) ou None."""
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
        # DIREÇÃO DA SAÍDA É INVERTIDA (auditoria 02/12/2026, achado #1)
        #   O evento de saída carrega `direcao` da POSIÇÃO — é o que a sessão
        #   grava em `trade`, e serve para calcular P&L. Mas ordem de FECHAR
        #   vai ao contrário: para zerar +1 é preciso VENDER (-1).
        #
        #   Antes este campo ia direto ao executor, e `envia_ordem` traduzia
        #   `+1 -> BUY`. Fechar comprado enviava OUTRA COMPRA: a exposição
        #   dobrava em vez de zerar, com retcode 10009 (sucesso) e nenhum log
        #   de erro. Só não causou prejuízo porque MT5_ALLOW_TRADING=0.
        #
        #   Teste que crava: tests/test_direcao_saida.py.
        direcao_posicao = int(evento["direcao"])
        direcao = -direcao_posicao if etapa == "saida" else direcao_posicao
        # Entrada e saída usam o preço corrente da sessão: no modelo do A9 a
        # saída fecha a mercado no mid em que a condição disparou.
        preco = evento["entrada"] if etapa == "entrada" else evento["saida"]
        try:
            r = executor.enviar(etapa, direcao, VOLUME_POR_TRADE,
                                preco, self.sessao.simbolo)
        except Exception as e:  # noqa: BLE001 — ordem nunca derruba o sinal
            self._reconcilia(etapa, evento, None, str(e)[:120])
            return

        # RECONCILIAÇÃO (auditoria 02/12/2026, achado #3)
        #   Antes: ordem falhava, o código só escrevia `ultimo_erro` e a sessão
        #   seguia com a posição virtual aberta (ou zerada) como se a corretora
        #   tivesse executado. O motor administrava uma posição que não existia
        #   — e na saída dava a posição por encerrada quando ela continuava
        #   aberta, acumulando exposição real invisível para o sistema.
        #
        #   Agora o estado virtual segue o FATO da corretora: sem execução
        #   confirmada, o estado volta ao que era antes do evento.
        self._reconcilia(etapa, evento, r, None)

    def _reconcilia(self, etapa: str, evento: dict, r, erro: str | None) -> None:
        """Alinha o estado da sessão ao que a corretora realmente fez.

        `r` é o `ResultadoOrdem`, ou None quando o envio levantou exceção.

        ─── INDETERMINADO NÃO É "NÃO EXECUTOU" (02/12/2026) ─────────────────

            O cenário perigoso: o core manda a ordem, a CORRETORA EXECUTA, a
            resposta se perde no caminho e o cliente recebe exceção.

            Antes: `r is None` -> `_desfaz()` direto. O estado virtual voltava
            a "zerado" enquanto a corretora estava posicionada. A partir dali
            o sistema podia abrir OUTRA posição, dobrar sem saber, ou nunca
            fechar a primeira — com dinheiro real.

            Agora a exceção é tratada como o que ela é: INDETERMINADO. Antes
            de tocar no estado, o sistema PERGUNTA à corretora
            (`positions_get`, e `history_deals_get` para o caso de ter aberto
            e fechado rápido). Três desfechos:

              - corretora diz "tem posição"    -> ADOTA (não desfaz)
              - corretora diz "não tem"        -> DESFAZ (era mesmo falha)
              - não consegui perguntar         -> NÃO MEXE e marca o estado
                como INDETERMINADO, para um humano decidir

            O terceiro caso é o mais importante: com a ponte fora não há como
            saber, e escolher qualquer lado é inventar. Ficar indeterminado e
            gritar é melhor que ficar silenciosamente errado.
        """
        sessao = self.sessao

        if r is None:
            # INDETERMINADO: o envio levantou, mas pode ter executado.
            self._resolve_indeterminado(etapa, evento, erro)
            return

        if not r.ok:
            sessao.ultimo_erro = f"ordem {etapa}: {r.detalhe or 'falhou'}"
            self._desfaz(etapa, evento)
            return

        if not r.confirmada:
            # ok=True mas sem preenchimento: a corretora aceitou a ordem e não
            # devolveu o preço. Isso é DIVERGÊNCIA, não sucesso — o que temos
            # na mão não permite saber a que preço entramos. Reverter o estado
            # é a leitura conservadora: o pior caso é sinal perdido, não
            # posição fantasma.
            sessao.ultimo_erro = (
                f"ordem {etapa}: execucao sem preenchimento confirmado "
                f"(preco_exec={r.preco_exec})")
            self._desfaz(etapa, evento)
            return

        # Executada e confirmada: adota o preço REAL, não o planejado.
        sessao.ultimo_erro = None
        p = getattr(sessao, "posicao", None)
        if p is not None and etapa == "entrada":
            self._adota_preenchimento(p, float(r.preco_exec))
        elif etapa == "saida":
            # O trade na fita fica com o preço efetivamente fechado.
            ultimo = getattr(sessao, "ultimo_trade", None)
            if isinstance(ultimo, dict):
                ultimo["saida"] = float(r.preco_exec)

    @staticmethod
    def _adota_preenchimento(posicao: dict, preco_real: float) -> None:
        """Substitui o preço planejado pelo preenchido e reancora alvo/stop.

        A sessão abriu a posição no `mid`/`ask` do instante do sinal. Se a
        corretora preencheu em outro preço, alvo e stop têm que ser reancorados
        — senão o alvo vira um deslocamento do preço planejado, não da entrada
        real, e o P&L sai errado por exatamente esse desvio.
        """
        direcao = posicao["direcao"]
        alvo, stop = posicao["alvo"], posicao["stop"]
        posicao["entrada"] = preco_real
        posicao["alvoPreco"] = preco_real + direcao * alvo
        posicao["stopPreco"] = preco_real - direcao * stop

    def _resolve_indeterminado(self, etapa: str, evento: dict,
                               erro: str | None) -> None:
        """Consulta a corretora antes de decidir o que fazer com o estado.

        Ver o docstring de `_reconcilia` para o porquê. Aqui está o COMO:

          1. `positions_get` — há posição aberta neste símbolo?
          2. Se não há, `history_deals_get` na janela recente — abriu e fechou
             entre o envio e a consulta? (posição que fechou não aparece mais
             como aberta, e sem o histórico ela pareceria "nunca executou".)

        O executor pode não saber consultar (duble de teste, fonte sem
        `posicoes`): nesse caso `indisponivel` e o estado NÃO é tocado.
        """
        sessao = self.sessao
        consulta = getattr(self.executor, "posicoes", None)
        negocios = getattr(self.executor, "negocios", None)

        if not callable(consulta):
            # Sem como perguntar: NÃO desfaz. Indeterminado fica visível.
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
            # `getattr` achou o atributo mas ele levantou (duble sem consulta,
            # ponte caída). Mesmo desfecho de `None`: não sei.
            abertas = None
        if abertas is None:
            # A consulta falhou: também não sabemos. Não mexe.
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

        # --- A corretora respondeu. Agora sim dá para decidir. ---
        tem_posicao = bool(abertas)

        if tem_posicao:
            # EXECUTOU. Adota o que está lá em vez de desfazer.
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

        # Sem posição aberta. Pode ter aberto e fechado: olha o histórico.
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

        # Corretora diz: não há posição. Era falha mesmo.
        sessao.ultimo_erro = (
            f"ordem {etapa}: falhou e a corretora CONFIRMA que nao ha "
            f"posicao — {erro or 'excecao'}")
        sessao.estado_indeterminado = None
        self._desfaz(etapa, evento)

    def _desfaz(self, etapa: str, evento: dict) -> None:
        """Volta o estado virtual ao que era antes do evento.

        Entrada recusada -> não há posição (a sessão criou uma que não existe).
        Saída recusada   -> a posição CONTINUA aberta (a sessão a removeu).
        """
        sessao = self.sessao
        if etapa == "entrada":
            sessao.posicao = None
            return
        # Saída recusada: restaura a posição a partir do evento de saída, que
        # carrega o que foi usado para fechar.
        if getattr(sessao, "posicao", None) is None:
            entrada = evento.get("entrada")
            direcao = int(evento["direcao"])
            alvo = evento.get("alvo")
            stop = evento.get("stop")
            if entrada is None or alvo is None or stop is None:
                # Sem dados para reconstruir: registra a divergência em vez de
                # inventar uma posição.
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
