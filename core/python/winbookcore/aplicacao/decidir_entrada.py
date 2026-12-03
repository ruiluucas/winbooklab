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
    """Fallback probabilístico — usado só quando não há diário.

    O CAMINHO DE PRODUÇÃO É OUTRO (02/12/2026, terceira ressalva)
        Com diário disponível, o id vem de `_id_do_diario`: contador
        sequencial PERSISTIDO, com unicidade garantida — não probabilística.

        Esta função é o fallback para quando não há persistência (teste,
        modo paper sem diário). Epoch + hex basta ali, porque sem diário não
        há reconciliação a fazer: o id só precisa ser descritivo.
    """
    return novo_id(etapa, int(time.time() * 1000), secrets.token_hex(3))


def _id_do_diario(diario, etapa: str) -> str:
    """Id com unicidade GARANTIDA: consome o contador persistido.

    `proximo_seq()` grava o contador ANTES de devolver o número — se o
    processo morrer, o número não volta. Fail-closed: se a escrita do
    contador falhar, `OSError` sobe e a ordem NÃO é enviada.

    Não importa `infra`: `proximo_seq` é atributo do protocolo do diário.
    """
    seq = diario.proximo_seq()
    return novo_id_sequencial(etapa, int(time.time() * 1000), seq)


class DecidirEntrada:
    """Lê o evento da sessão e, em `real`, aplica pela porta de execução."""

    def __init__(self, sessao: SessaoA9, executor: ExecutorDeOrdem | None = None,
                 diario: PortaDiarioIntencoes | None = None,
                 risco=None):
        self.sessao = sessao
        self.executor = executor
        #: O guardião de risco (02/12/2026). Qualquer objeto com `decisao`
        #: serve — a aplicação não importa `infra` nem a classe concreta.
        #: `None` = sem camada de risco ligada: entrada liberada.
        self.risco = risco
        # DIÁRIO DE INTENÇÕES (02/12/2026, P0.1)
        #   Persiste a intenção ANTES do envio, para que um crash entre o
        #   envio e a resposta não apague a memória de que a ordem foi tentada.
        #   `None` desliga — testes que não exercitam persistência não
        #   precisam de arquivo em disco.
        self.diario = diario
        #: Fábrica do identificador. Injetável para testar sem aleatório; em
        #: produção a wiring passa `infra.diario_intencoes.id_agora`.
        self._fabricar_id = _id_padrao
        #: Última intenção criada nesta execução (útil para o teste e o log).
        self._ultima_intencao: Intencao | None = None

    def _checa_risco(self, etapa: str) -> str | None:
        """Devolve o motivo do bloqueio, ou `None` se pode operar.

        SÓ BLOQUEIA ENTRADA (02/12/2026)
            Saída nunca é bloqueada. Fechar posição reduz exposição; impedir
            uma saída por "risco" manteria aberto justamente o que se quer
            fechar. Um limite estourado deve acelerar a saída, não travá-la.
        """
        if etapa != "entrada" or self.risco is None:
            return None
        decisao = getattr(self.risco, "decisao", None)
        if decisao is None:
            # AINDA NÃO AVALIADO: não é "liberado", é indeterminado.
            # Antes da primeira avaliação o guardião não sabe se há limite
            # estourado. Entrar às cegas é o que se está tentando evitar.
            return ("risco ainda nao avaliado — sem isso nao ha como saber "
                    "se o limite foi estourado")
        if decisao.get("permitido"):
            return None
        return str(decisao.get("motivo") or "bloqueado pelo risco")

    def _nova_intencao(self, etapa: str, direcao: int,
                       preco: float) -> Intencao | None:
        """Monta a intenção. `None` quando não há diário configurado."""
        if self.diario is None:
            return None
        # ID COM GARANTIA (02/12/2026): com diário, o número vem do contador
        # persistido e não pode repetir nem entre reinícios. Sem diário, cai
        # no probabilístico — que basta, porque sem diário não há
        # reconciliação a fazer. `proximo_seq` pode levantar OSError: a
        # exceção sobe e quem chama (_aplica_ordem) NÃO envia a ordem.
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
        """Grava o desfecho no diário. Falha de disco não derruba o sinal."""
        if it is None or self.diario is None:
            return
        try:
            it.transita(estado, agora=time.time(), **campos)
            self.diario.atualizar(it)
        except OSError as e:  # noqa: BLE001
            log.error("[ordem] nao consegui gravar desfecho da intencao %s: %s",
                      it.id, e)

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

        # ─── INTENÇÃO ÚNICA, PERSISTIDA ANTES DO ENVIO (02/12/2026, P0.1) ──
        #
        #   POR QUE ANTES E NÃO DEPOIS
        #     A janela perigosa é entre "decidi enviar" e "sei o que houve".
        #     Registrar depois do envio não cobre o caso em que o processo
        #     morre durante a chamada — que é justamente quando a corretora
        #     pode ter executado e o sistema não tem memória do fato.
        #
        #   POR QUE ID PRÓPRIO E NÃO `magic`
        #     `magic` identifica a ESTRATÉGIA (todas as ordens do A9 têm o
        #     mesmo). Para reencontrar UMA ordem no histórico da corretora é
        #     preciso algo por ordem, que é o `id` — enviado no `comment`.
        # ─── PORTÃO DE RISCO (02/12/2026) ─────────────────────────────────
        #
        #   Antes de tudo, inclusive de persistir a intenção: se o guardião
        #   bloqueou, não há ordem a criar, a enviar nem a reconciliar.
        #
        #   POR QUE ANTES DE PERSISTIR
        #     Gravar intenção de uma ordem que não vai sair polui o diário
        #     com pendentes falsos — e o boot acabaria "conferindo" uma
        #     ordem que nunca existiu.
        #
        #   SEM GUARDIÃO = PERMITIDO
        #     `self.risco is None` significa "nenhuma camada de risco ligada"
        #     (teste, modo paper). Não inventar bloqueio aí: quem não ligou o
        #     risco está dizendo que não quer limite. Em produção a wiring
        #     sempre liga.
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
                # NÃO envia sem registro: sem ele, um crash deixa ordem
                # órfã. Melhor perder o sinal que perder o rastro.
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
            # Executor sem suporte a `ident` (duble antigo, plugin de
            # terceiro). Não é motivo para não operar: segue sem o campo,
            # e a reconciliação por consulta cobre o caso indeterminado.
            #
            # CUIDADO: `TypeError` pode vir de DENTRO do executor, e não só
            # da assinatura. O retry sem `ident` também pode levantar, e essa
            # exceção NÃO pode escapar daqui — ordem nunca derruba o sinal.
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

        # INTENÇÃO: grava o que a corretora respondeu ANTES de reconciliar.
        #   Assim o diário conta a mesma história que o estado virtual, mesmo
        #   se `_reconcilia` decidir desfazer.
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

        # ─── EXECUÇÃO PARCIAL (02/12/2026, P0.2) ──────────────────────────
        #
        #   `confirmada` só olhava `preco_exec`. Ordem de 5 que executa 2
        #   passava como confirmada e a posição virtual assumia 5 — stop e
        #   alvo passavam a proteger volume que não existe.
        #
        #   Agora o volume é CLASSIFICADO antes de adotar qualquer coisa.
        exec_ = classifica(VOLUME_POR_TRADE,
                           getattr(r, "volume_exec", None),
                           getattr(r, "preco_exec", None))

        if exec_.tipo == NADA:
            # A corretora respondeu e não executou volume: falha confirmada.
            sessao.ultimo_erro = (
                f"ordem {etapa}: corretora NAO executou volume "
                f"(volume_exec={r.volume_exec}) — {exec_.motivo}")
            self._desfaz(etapa, evento)
            return

        if exec_.tipo == DESCONHECIDO:
            # Não sei o que aconteceu com o volume: não adotar é o único
            # caminho honesto. Nem inventar o pedido nem zerar.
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
            # Exposição acima do planejado: não adotar em silêncio.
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

        # TUDO ou PARCIAL: a posição existe. Adotar preço E volume REAIS.
        sessao.ultimo_erro = (None if exec_.tipo == TUDO else
                              f"ordem {etapa}: {exec_.motivo}")
        p = getattr(sessao, "posicao", None)
        if p is not None and etapa == "entrada":
            self._adota_preenchimento(p, float(r.preco_exec),
                                      volume_real=exec_.adotar_volume,
                                      volume_pedido=VOLUME_POR_TRADE)
        elif etapa == "saida":
            # O trade na fita fica com o preço efetivamente fechado.
            ultimo = getattr(sessao, "ultimo_trade", None)
            if isinstance(ultimo, dict):
                ultimo["saida"] = float(r.preco_exec)
                # Volume de saída parcial importa para o P&L: o restante
                # continua posicionado e será fechado depois.
                if exec_.tipo == PARCIAL:
                    ultimo["volume_saida"] = exec_.adotar_volume

        if exec_.tipo == PARCIAL:
            log.warning("[ordem] execucao parcial: %s", exec_.motivo)

    @staticmethod
    def _adota_preenchimento(posicao: dict, preco_real: float,
                             volume_real: float | None = None,
                             volume_pedido: float | None = None) -> None:
        """Substitui o preço planejado pelo preenchido e reancora alvo/stop.

        A sessão abriu a posição no `mid`/`ask` do instante do sinal. Se a
        corretora preencheu em outro preço, alvo e stop têm que ser reancorados
        — senão o alvo vira um deslocamento do preço planejado, não da entrada
        real, e o P&L sai errado por exatamente esse desvio.

        VOLUME REAL (02/12/2026, P0.2)
            `volume_real` é o que a corretora EXECUTOU. A posição passa a
            carregar esse número, e `volume_planejado` guarda o que se pediu
            — a diferença é o que permite a tela mostrar "2 de 5" em vez de
            fingir 5.

            `None` mantém o volume que já estava (não inventar): acontece
            quando a origem não informa volume, e a chamada antiga de duas
            posições continua válida.
        """
        direcao = posicao["direcao"]
        alvo, stop = posicao["alvo"], posicao["stop"]
        posicao["entrada"] = preco_real
        posicao["alvoPreco"] = preco_real + direcao * alvo
        posicao["stopPreco"] = preco_real - direcao * stop
        if volume_real is not None:
            # `volume_pedido` vem de quem PEDIU a ordem. Ler de `posicao`
            # seria errado: a posição da sessão não carrega volume (ela
            # assume 1 contrato), e o fallback gravaria o EXECUTADO como
            # planejado — apagando exatamente a divergência que se quer ver.
            if volume_pedido is not None:
                posicao["volume_planejado"] = float(volume_pedido)
            posicao["volume"] = float(volume_real)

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
