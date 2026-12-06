"""Simulador de execução realista para o WINFUT.

PRINCÍPIO 5: "toda simulação deve considerar as limitações reais de execução".

O QUE ESTE MÓDULO RECUSA FAZER
    Não existe "o preço tocou, então executou". Essa é a premissa que
    fabrica alpha: em tape reading, tocar o nível significa que alguém
    estava lá VENDENDO — a sua compra pode não ter sido preenchida, ou ter
    sido preenchida só em parte, ou depois do movimento.

O MODELO (explicitamente pessimista, ajustável só para PIOR)
    Uma ordem a mercado não existe no WIN; o que existe é ordem limitada
    enviada contra um nível do livro. A execução depende de:

      1. LATÊNCIA  observação -> decisão -> chegada no livro. O livro andou.
      2. FILA       quando a ordem chega, já há tamanho naquele preço. Você
                    só executa na medida em que o volume NEGOCIADO no nível
                    consumir a fila à sua frente.
      3. PARCIAL    se consumiram menos que a sua quantidade, você fica com
                    o resto — e decide entre reenviar ou cancelar.
      4. IMPACTO    preencher N contratos come níveis do livro; o preço médio
                    de execução é pior que o nível pedido.

CONSERVADORISMO COMO CONTRATO
    `PerfilDeExecucao` tem um método `mais_pessimista()` e um teste garante
    que endurecer o perfil **nunca melhora** o resultado líquido. Se melhorar,
    o simulador está com lookahead disfarçado.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

# FONTE ÚNICA DO CUSTO (04/12/2026 — achado E1).
#   O simulador cobrava 1,3 pts por round-trip enquanto o core paga 10,06.
#   Importar do domínio, em vez de repetir números, é o que impede os dois
#   de divergirem de novo em silêncio.
from winbookcore.dominio.parametros import (
    CORRETAGEM_PTS,
    EMOL_PTS,
    SLIPPAGE_PTS,
    SPREAD_PTS,
)


@dataclass(frozen=True)
class PerfilDeExecucao:
    """Premissas de execução. Todos os campos pioram o resultado se crescidos
    (exceto `taxa_preenchimento_minima`, que ajuda quando cresce).

    CUSTO VEM DO DOMÍNIO (04/12/2026 — achado E1 da auditoria, CRÍTICO)
        Antes: `custo_lado_pts=0.15` e `slippage_pts=0.5`, ou seja **1,3 pts**
        por round-trip.

        O core paga `CUSTO = SPREAD_PTS + EMOL_PTS + CORRETAGEM_PTS +
        SLIPPAGE_PTS` = **10,06 pts** (`dominio/parametros.py:49`).

        Delta: 8,76 pts por trade. O relatório que reprovou a A9
        ("expectativa líquida -0.2714 R por operação") foi produzido com 13%
        do custo real — e o erro é A FAVOR da estratégia, porque custo menor
        sempre parece melhor. "Não paga 7,5" nunca foi medido contra 7,5.

    SPREAD NÃO ENTRA EM `slippage_pts` (05/12/2026 — achado E2, CRÍTICO)
        Na primeira correção o campo virou `(SPREAD + SLIPPAGE) / 2`, chamado
        de "spread por lado, cruzar". A identidade
        `(custo_lado_pts + slippage_pts) * 2 == CUSTO` passou a valer — e o
        teste E1 ficou verde — mas o EXECUTADOR já cruza o spread:

            executa_mercado(): compra no ASK, venda no BID,
                               depois + direcao * slippage_pts

        Somar o spread de novo no slippage cobrava os 5 pts duas vezes. Round
        trip medido: **15,06** em vez de 10,06. O E1 não pega porque só confere
        a aritmética dos campos, não como eles são consumidos.

        Agora cada campo é o que o nome diz:

            custo_lado_pts = (EMOL + CORRETAGEM) / 2    taxas, por lado
            slippage_pts   = SLIPPAGE / 2               ADICIONAL ao book

        O spread NÃO aparece aqui: ele está no preço de cruzamento do book. Com
        `SLIPPAGE_PTS = 0.00` no domínio (não medido ainda), o default fica
        `slippage_pts = 0.0` e o round trip volta a custar 10,06. Quando o
        slippage real for calibrado contra execução, ele entra no domínio — e
        `PerfilDeExecucao` o propaga sem alterar esta conta.

        O cenário pessimista continua existindo, EXPLÍCITO:
        `PerfilDeExecucao(slippage_pts=2.5)` custa 15,06, e é isso que
        `mais_pessimista()` produz. Estresse é nomeado, não default.
    """

    latencia_ms: int = 50            # observação -> ordem no livro
    # Fração do volume negociado no nível que de fato está disponível para
    # preencher a SUA ordem. 1.0 = você é o primeiro da fila (otimista).
    fracao_disponivel: float = 0.25
    # Custo transacional por contrato por lado, em pontos: emolumentos B3 +
    # corretagem. Derivado de `dominio/parametros.py`; NÃO hardcode aqui.
    custo_lado_pts: float = field(
        default_factory=lambda: (EMOL_PTS + CORRETAGEM_PTS) / 2)
    # Slippage ADICIONAL por lado, em pontos, aplicado contra você DEPOIS do
    # preço do book. NÃO inclui o spread: cruzar ASK/BID já é o preço médio
    # de `executa_mercado`. Incluir o spread aqui o cobra duas vezes (E2).
    slippage_pts: float = field(
        default_factory=lambda: SLIPPAGE_PTS / 2)
    # Multiplicador do custo de execução (estresse de margem/execução).
    estresse: float = 1.0

    def validar(self) -> None:
        if self.latencia_ms < 0:
            raise ValueError("latencia_ms < 0")
        if not 0 <= self.fracao_disponivel <= 1:
            raise ValueError("fracao_disponivel fora de [0,1]")
        if self.custo_lado_pts < 0 or self.slippage_pts < 0:
            raise ValueError("custo/slippage negativos: gera alpha fantasma")
        if self.estresse < 1.0:
            raise ValueError(
                "estresse < 1.0 afrouxa a premissa. Ajuste para PIOR, nunca "
                "para melhor — senão é overfitting de execução.")

    def __post_init__(self):
        self.validar()

    def mais_pessimista(self, *, latencia: float = 1.5,
                        fila: float = 0.5, custo: float = 1.5,
                        slippage: float = 2.0) -> "PerfilDeExecucao":
        """Versão endurecida. Só anda para o lado do pior."""
        return replace(
            self,
            latencia_ms=int(self.latencia_ms * latencia),
            fracao_disponivel=max(0.0, self.fracao_disponivel * fila),
            custo_lado_pts=self.custo_lado_pts * custo,
            slippage_pts=self.slippage_pts * slippage,
            estresse=self.estresse * custo,
        )


@dataclass(frozen=True)
class Execucao:
    qtd_pedida: int
    qtd_executada: int
    preco_medio: float | None
    motivo: str            # "cheia" | "parcial" | "nao_executada" | "sem_liquidez"

    @property
    def cheia(self) -> bool:
        return self.qtd_executada == self.qtd_pedida


class LivroParaExecucao:
    """Vista do livro que a ordem "vê" quando chega.

    Construída a partir do evento de book DEPOIS da latência — nunca do
    evento no momento da decisão. É a diferença entre executar no preço que
    você viu e no preço que existia quando sua ordem chegou.
    """

    def __init__(self, ladder, bid: float, ask: float):
        self.bid = bid
        self.ask = ask
        self._bids = sorted(((p, v) for lado, p, v in ladder if lado == 2),
                            key=lambda x: -x[0])
        self._asks = sorted(((p, v) for lado, p, v in ladder if lado == 1),
                            key=lambda x: x[0])

    def niveis(self, lado: int):
        return self._bids if lado == 2 else self._asks


def executa_mercado(perfil: PerfilDeExecucao, livro: LivroParaExecucao,
                    direcao: int, qtd: int,
                    volume_negociado: float = 0.0) -> Execucao:
    """Executa `qtd` a mercado no livro disponível.

    `volume_negociado` é o volume que passou pelo nível durante o intervalo
    de latência: é ele (vezes `fracao_disponivel`) que decide quanto da sua
    ordem pode ser atendido antes de o preço se mover.

    A conta é pessimista de propósito: você paga o PREÇO PIOR do consumo e
    sofre slippage adicional. Nenhum caminho aqui melhora por sorte.
    """
    if direcao == 0 or qtd <= 0:
        return Execucao(qtd, 0, None, "sem_liquidez")

    # COMPRA consome o ASK (quem quer comprar paga o offer); VENDA consome o
    # BID. Inverter isso faz a compra executar no melhor preço do vendedor —
    # lucro fantasma de um spread inteiro por operação.
    niveis = livro.niveis(1 if direcao > 0 else 2)
    if not niveis:
        return Execucao(qtd, 0, None, "sem_liquidez")

    # Quanto da sua ordem tem chance de ser atendido no instante de chegada.
    teto_fluxo = max(0.0, volume_negociado * perfil.fracao_disponivel)
    restante_fluxo = teto_fluxo
    falta = float(qtd)
    custo_total = 0.0
    executado = 0

    for preco, volume in niveis:
        if falta <= 0:
            break
        disp = min(float(volume), restante_fluxo)
        if disp <= 0:
            break
        pega = min(falta, disp)
        custo_total += pega * preco
        falta -= pega
        executado += int(pega)
        restante_fluxo -= disp

    if executado == 0:
        return Execucao(qtd, 0, None, "nao_executada")

    preco_medio = custo_total / executado
    # Slippage e estresse SEMPRE contra você.
    preco_medio += direcao * perfil.slippage_pts * perfil.estresse

    motivo = "cheia" if executado >= qtd else "parcial"
    return Execucao(qtd, executado, preco_medio, motivo)


def custo_por_contrato(perfil: PerfilDeExecucao) -> float:
    """Custo total de um round trip (entrada + saída) em pontos, por contrato."""
    return 2.0 * perfil.custo_lado_pts * perfil.estresse


__all__ = ["PerfilDeExecucao", "Execucao", "LivroParaExecucao",
           "executa_mercado", "custo_por_contrato"]
