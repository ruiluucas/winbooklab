"""Guardião de risco: consulta a corretora e aplica os limites no ciclo.

POR QUE EM `aplicacao/` E NÃO NO DOMÍNIO
    Ele fala com a ponte (I/O) e escreve no estado. `test_arquitetura.py`
    proíbe isso no domínio — e com razão. A DECISÃO de bloquear/zerar é pura
    (`dominio/risco.py`); a leitura da corretora e o acionamento do
    zeramento são orquestração (`aplicacao/emergencia.py` + este arquivo).

POR QUE NÃO É POR TICK
    `positions_get` custa ida e volta à ponte. A cada tick (20 Hz) seria
    carga inútil e concorrência com a coleta. O P&L muda por preço, não por
    ordem: 1 vez por segundo é suficiente para um limite DIÁRIO, e é o mesmo
    orçamento que o health usa.

CUSTO MEDIDO (02/12/2026)
    A ponte responde `ping` em ~0,9 ms e `positions_get` com poucas posições
    fica na mesma ordem. Em 1 Hz isso é 0,09% de um núcleo.

O QUE ELE NÃO FAZ
    Não envia ordem de entrada. Não altera a estratégia. Não "corrige" o
    estado virtual — se a corretora diz que há posição e o modelo diz que
    não, ele BLOQUEIA e avisa; quem reconcilia é o operador.
"""
from __future__ import annotations

import logging
import time

from ..dominio.realizado import perdas_consecutivas as conta_perdas_seguidas
from ..dominio.realizado import soma_realizado
from ..dominio.risco import (
    FONTE_CORRETORA,
    FONTE_INDISPONIVEL,
    LimitesRisco,
    RetratoRisco,
    deve_fechar_posicao,
    pode_operar,
)
from .emergencia import zerar

log = logging.getLogger("core.guardiao")

#: `magic` do winbooklab — o selo que separa as nossas ordens das alheias.
#: Era fixo e sem função em `mt5_cliente.envia_ordem`; aqui ele vira filtro de
#: escopo, para o zeramento não fechar posição de outro robô.
MAGIC_WINBOOKLAB = 20261118


class GuardiaoDeRisco:
    """Avalia limites a cada `intervalo_s` e publica o veredito no estado."""

    def __init__(self, executor, limites: LimitesRisco | None = None,
                 symbol: str = "WINZ26",
                 magic: int = MAGIC_WINBOOKLAB,
                 escopo: str = "nosso",
                 intervalo_s: float = 1.0,
                 relogio=None) -> None:
        self.executor = executor
        self.limites = limites or LimitesRisco()
        self.symbol = symbol
        self.magic = magic
        self.escopo = escopo          # `nosso` | `simbolo` | `conta`
        self.intervalo_s = intervalo_s
        self._relogio = relogio or time.monotonic
        self._proxima = 0.0

        #: Último veredito. `None` até a primeira avaliação — publicado como
        #: "ainda não avaliado", NUNCA como "permitido".
        self.decisao: dict | None = None
        #: Resultado da última tentativa de zeramento (para a tela).
        self.zeragem: dict | None = None
        #: Posições que a corretora reportou, já filtradas.
        self._posicoes_cache: list[dict] = []

    # ------------------------------------------------------------- ciclo
    def talvez_avaliar(self, agora_s: float | None = None,
                       idade_dado_s: float | None = None,
                       perdas_consecutivas: int | None = None,
                       tem_indeterminada: bool = False) -> bool:
        """Roda a avaliação se o intervalo venceu. Devolve True se rodou.

        Fora do intervalo é no-op de propósito: não consulta a ponte.

        `perdas_consecutivas=None` (K4, 04/12/2026) = "derive dos deals".
        O default era `0` e era repassado SEMPRE, o que anulava a derivação
        dentro de `avaliar` — o limite nunca disparava no caminho real.
        """
        agora = self._relogio() if agora_s is None else agora_s
        if agora < self._proxima:
            return False
        self._proxima = agora + self.intervalo_s
        self.avaliar(idade_dado_s=idade_dado_s,
                     perdas_consecutivas=perdas_consecutivas,
                     tem_indeterminada=tem_indeterminada)
        return True

    def avaliar(self, *, idade_dado_s: float | None = None,
                perdas_consecutivas: int | None = None,
                tem_indeterminada: bool = False) -> dict:
        """Consulta a corretora, monta o retrato, decide e (se preciso) zera.

        `perdas_consecutivas` (04/12/2026 — achado K4)
            Antes: recebido como `int = 0` e repassado ao retrato. Como
            NINGUÉM passava nada, o valor era sempre 0 e o limite
            `perdas_consecutivas_max` nunca disparava.

            Agora: `None` significa "derive dos deals" (o normal). Um `int`
            explícito continua aceito — é o que os testes de regra usam para
            medir `pode_operar` sem montar histórico.
        """
        consulta = getattr(self.executor, "posicoes", None)
        posicoes = None
        if callable(consulta):
            try:
                posicoes = consulta()
            except Exception as e:  # noqa: BLE001
                log.error("[risco] positions_get levantou: %s", e)
                posicoes = None

        # DERIVAÇÃO (K4): `None` = "conte dos deals". Feita UMA vez, antes de
        # qualquer retorno, para que os dois ramos (com e sem posições)
        # usem o mesmo número.
        if perdas_consecutivas is None:
            perdas_consecutivas = self._conta_perdas_do_dia()

        if posicoes is None:
            retrato = RetratoRisco(
                fonte=FONTE_INDISPONIVEL,
                idade_dado_s=idade_dado_s,
                perdas_consecutivas=perdas_consecutivas,
                tem_indeterminada=tem_indeterminada,
            )
            self._posicoes_cache = []
        else:
            self._posicoes_cache = [p for p in posicoes
                                    if isinstance(p, dict)]
            retrato = self._retrato_da_corretora(
                self._posicoes_cache, idade_dado_s=idade_dado_s,
                perdas_consecutivas=perdas_consecutivas,
                tem_indeterminada=tem_indeterminada)

        d = pode_operar(retrato, self.limites)
        self.decisao = {
            "permitido": d.permitido,
            "motivo": d.motivo,
            "regras": d.regras,
            "zerar": d.zerar,
            "fonte": retrato.fonte,
            "resultado_dia_pts": retrato.resultado_dia_pts,
            "exposicao": retrato.exposicao_contratos,
            "em": time.time(),
            # Aviso explícito na tela: com P&L indisponível o número exibido
            # não é zero, é desconhecido.
            "pnl_confiavel": retrato.fonte == FONTE_CORRETORA,
        }

        # Perda DA POSIÇÃO dispara fechamento mesmo com entrada permitida.
        f = deve_fechar_posicao(retrato, self.limites)
        if d.zerar or (not f.permitido and f.zerar):
            self._emergencia(d.motivo if d.zerar else f.motivo)
        return self.decisao

    # ------------------------------------------------- interno
    def _conta_perdas_do_dia(self) -> int:
        """Perdas seguidas do dia, lidas dos deals da corretora (K4).

        POR QUE AQUI E NÃO NO ENVIO DA ORDEM
            Contar no envio anda a sequência antes da resposta do broker: um
            fechamento REJEITADO viraria perda que não existiu. O deal é o
            registro do que aconteceu — a decisão do dono é "só operação
            encerrada e confirmada conta".

        FALHA DA PONTE -> 0
            Diferente do realizado do dia, aqui `0` é o valor certo: sem
            deals conhecidos não há evidência de sequência de perdas, e
            inventar um número bloquearia entrada por motivo falso. O
            realizado usa `None` porque lá `0` significaria "não perdeu",
            que é uma afirmação — e essa não podemos fazer sem dado.
        """
        consulta = getattr(self.executor, "negocios", None)
        if not callable(consulta):
            return 0
        agora = time.time()
        try:
            deals = consulta(agora - 48 * 3600, agora + 3600)
        except Exception as e:  # noqa: BLE001
            log.error("[risco] deals para perdas seguidas falharam: %s", e)
            return 0
        if deals is None:
            return 0
        return conta_perdas_seguidas(deals, self.symbol, self.magic, agora)

    def _retrato_da_corretora(self, posicoes: list[dict], *,
                              idade_dado_s, perdas_consecutivas,
                              tem_indeterminada) -> RetratoRisco:
        """Deriva o retrato do que a CORRETORA disse.

        P&L da conta = soma de `profit` das posições abertas. Isso é P&L
        ABERTO (flutuante) reportado pelo servidor — não é o modelo.

        LIMITAÇÃO CONHECIDA E DECLARADA: o realizado do dia não entra aqui
        ainda. O MT5 fecha o dia no fuso do servidor e `history_deals_get`
        precisa da janela certa; somar errado daria um número mais perigoso
        que "desconhecido". Enquanto não estiver implementado, `resultado_dia`
        considera apenas o aberto — e o campo `realizado_em_dia` no estado diz
        que o realizado NÃO está contado.
        """
        nosso = [p for p in posicoes
                 if int(p.get("magic") or 0) == int(self.magic)
                 and str(p.get("symbol") or "") == self.symbol]
        volume = sum(float(p.get("volume") or 0.0) for p in nosso)
        aberto = sum(float(p.get("profit") or 0.0) for p in nosso)

        # ─── REALIZADO DO DIA (02/12/2026) ────────────────────────────────
        #   Antes só o ABERTO entrava: um dia que fechou -400 e reabriu +50
        #   aparecia como +50, e o kill switch desligava tarde.
        #
        #   `negocios()` pode devolver None (ponte fora). Nesse caso o
        #   realizado fica DESCONHECIDO, e desconhecido no limite diário
        #   significa bloqueio — não zero.
        realizado = None
        dia_confiavel = False
        motivo_dia = ""
        consulta_neg = getattr(self.executor, "negocios", None)
        if callable(consulta_neg):
            agora = time.time()
            # Janela larga na PONTE (48 h) e filtro fino no domínio: assim o
            # recorte do dia é feito por uma função testável, e não por um
            # `de +-` espalhado aqui. 48 h cobre fuso do servidor defasado.
            try:
                deals = consulta_neg(agora - 48 * 3600, agora + 3600)
            except Exception as e:  # noqa: BLE001
                log.error("[risco] history_deals_get falhou: %s", e)
                deals = None
            if deals is not None:
                r = soma_realizado(deals, self.symbol, self.magic, agora)
                realizado = r.total
                dia_confiavel = r.dia_confiavel
                motivo_dia = r.motivo
                # ─── PERDAS SEGUIDAS (04/12/2026 — achado K4) ────────────
                #   O limite `perdas_consecutivas_max` era LIDO aqui e
                #   comparado com `RetratoRisco.perdas_consecutivas` — campo
                #   que ninguém escrevia. O limite existia no papel e não
                #   podia disparar.
                #
                #   Derivamos dos MESMOS deals do realizado, e não do envio
                #   da ordem: fechamento rejeitado pelo broker não é perda, e
                #   só o deal prova o que aconteceu.
                # SÓ quando o chamador não forneceu (K4): um valor explícito
                # é o que os testes de regra passam para medir `pode_operar`
                # sem montar histórico, e sobrescrevê-lo apagava o limite.
                if perdas_consecutivas is None:
                    perdas_consecutivas = conta_perdas_seguidas(
                        deals, self.symbol, self.magic, agora)

        if realizado is None:
            # Sem os deals não há como aplicar o limite diário com honestidade.
            # Devolver só o aberto faria o limite ver um número menor que o
            # real — o erro perigoso. `fonte` indisponível bloqueia entrada.
            return RetratoRisco(
                fonte=FONTE_INDISPONIVEL,
                resultado_dia_pts=None,
                resultado_posicao_pts=aberto if nosso else None,
                exposicao_contratos=volume,
                perdas_consecutivas=perdas_consecutivas,
                idade_dado_s=idade_dado_s,
                tem_indeterminada=tem_indeterminada,
                extras={"motivo": "deals indisponiveis: limite diario "
                                  "nao pode ser avaliado"},
            )

        return RetratoRisco(
            # Pontos: o WIN tem valor 1,0 por ponto no contrato cheio; o mini,
            # 0,20. Como o sistema opera 1 contrato, `profit` em R$ e pontos
            # coincidem aqui. Se o volume mudar, a conversão precisa do valor
            # do ponto — hoje não é o caso e inventá-la seria pior.
            resultado_dia_pts=realizado + aberto,
            resultado_posicao_pts=aberto if nosso else None,
            exposicao_contratos=volume,
            perdas_consecutivas=perdas_consecutivas,
            idade_dado_s=idade_dado_s,
            fonte=FONTE_CORRETORA,
            tem_indeterminada=tem_indeterminada,
            extras={
                "realizado_dia": realizado,
                "aberto": aberto,
                # A tela precisa saber que a JANELA é aproximada quando o
                # fuso do servidor não foi fornecido.
                "dia_confiavel": dia_confiavel,
                "motivo_janela": motivo_dia,
            },
        )

    def _emergencia(self, motivo: str) -> None:
        """Aciona o zeramento e guarda o resultado. Nunca declara antes."""
        consulta = getattr(self.executor, "posicoes", None)

        def enviar(req):
            # Reaproveita o `order_send` já exposto: o zeramento não inventa
            # caminho novo para mandar ordem.
            return self.executor.enviar_dict(req)

        def consultar():
            if not callable(consulta):
                return None
            try:
                return consulta()
            except Exception:  # noqa: BLE001
                return None

        log.error("[risco] EMERGENCIA: %s", motivo)
        res = zerar(self._posicoes_cache, enviar, consultar,
                    magic=self.magic, symbol=self.symbol, escopo=self.escopo)
        self.zeragem = {**res.como_dict(), "motivo_acionamento": motivo}
        if not res.seguro:
            log.error("[risco] zeragem NAO confirmada — emergencia segue ativa")
