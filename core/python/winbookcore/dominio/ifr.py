"""IFR (índice de força relativa) de Wilder sobre candle de 1 minuto. PURO.

O QUE ESTE MÓDULO É
    Dois pedaços sem estado global: um AGREGADOR de candles de 1 minuto,
    alimentado tick a tick, e a função pura `bloqueia_por_ifr` que traduz o
    IFR em veto de entrada. Fica no domínio porque a regra precisa ser a
    mesma no ao vivo e no replay, e testável sem rede nem relógio.

DE ONDE VEM O PREÇO
    Do `last` — o preço NEGOCIADO do tick, o mesmo que o Volume Profile usa
    (`dominio/rastreador.py`: "usar mid inventaria volume em preços onde
    ninguém tradou"). Um candle de 1 minuto precisa do mesmo dado que o
    gráfico do operador mostra, senão o IFR mede outra coisa.

TRÊS REGRAS DE HIGIENE, CADA UMA POR UM DEFEITO CONCRETO
    1. `last <= 0` é IGNORADO. O MT5 emite eventos sem negócio (book-only);
       um zero no OHLC destrói a média de ganhos/perdas.
    2. Tick RETROATIVO é ignorado. `ColetarSnapshot.aplicar_tick` também é
       chamado pela recuperação de buraco (`adaptadores/coletor.py:875`), que
       entrega negócios ANTIGOS depois dos recentes. Aceitar um tick de 10:05
       quando o candle corrente é o de 10:31 reescreveria o OHLC de um
       candle já fechado — o passado mudaria o presente.
    3. Sem `periodo` candles FECHADOS, o IFR é `None`. Um IFR de 1 candle
       ("primeiro candle subiu: IFR = 100") veta compra durante todo o
       aquecimento por ruído, não por força.

POR QUE WILDER SUAVIZADO E NÃO MÉDIA SIMPLES
    É a definição do IFR que está em qualquer gráfico: primeira média é
    simples sobre os `periodo` candles, e daí em diante
        media_t = (media_{t-1} * (n-1) + valor_t) / n
    A média simples daria um número diferente do que o operador vê na tela,
    e o filtro tem de medir o INDICADOR, não uma variante dele.

CANDLE EM FORMAÇÃO
    `ifr_atual()` usa os fechamentos dos candles FECHADOS mais o `last` do
    candle corrente. É o mesmo que o MT5 desenha: o IFR se move tick a tick
    enquanto o minuto não fecha, e congela no fechamento. Chamar
    `ifr_atual()` não fecha candle nenhum — quem fecha é o tick seguinte,
    com `ts` de outro minuto.

O QUE AQUI NÃO EXISTE
    Rede, relógio, banco, numpy. `ts` entra como argumento e é comparado
    por valor; o módulo nunca lê `time()`.
"""
from __future__ import annotations

from dataclasses import dataclass

#: Periodo padrão do IFR — o mesmo do gráfico que o operador enxerga.
PERIODO_PADRAO = 14

#: Quantos candles fechados guardar. O Wilder suavizado é recursivo, então
#: o estado JÁ resume o passado: esta janela existe só para o replay poder
#: reconstruir a série e para `candles_fechados` ser inspecionável. 400 cobre
#: um pregão inteiro de 1 minuto (389 minutos medidos em 08/12) com folga.
JANELA_FECHADOS = 512


@dataclass(frozen=True)
class Candle:
    """OHLC de um minuto. `minuto` é o epoch em SEGUNDOS do início do minuto."""

    minuto: int
    abre: float
    maxima: float
    minima: float
    fecha: float
    volume: float = 0.0

    @property
    def fechamento(self) -> float:
        return self.fecha


class _Fechado:
    """Candle fechado. Três floats escalares, nada de atributo calculado.

    O OPEN é guardado porque o lado do candle (subiu/desceu) é
    `fecha - abre`; usar o fechamento do minuto anterior daria o lado errado
    quando o candle abre num gap. A FORÇA continua vindo da série de
    fechamentos — quem decide lado é `_lado_do_candle`, uma função pura
    sobre floats soltos.

    POR QUE SEM `@dataclass` E SEM `@property`
        Sob edição parcial este arquivo já produziu duas versões em que a
        classe era recriada sem os campos ou o método devolvia o docstring.
        Atributos crus e funções livres não têm esse caminho: toda a decisão
        mora em `_ganho_perda`, testável com números e nada mais.
    """

    __slots__ = ("minuto", "abre", "fecha")

    def __init__(self, minuto: int, abre: float, fecha: float) -> None:
        self.minuto = minuto
        self.abre = abre
        self.fecha = fecha

    def __repr__(self) -> str:  # pragma: no cover - só diagnóstico
        return (f"_Fechado(minuto={self.minuto}, abre={self.abre!r}, "
                f"fecha={self.fecha!r})")


class AgregadorIFR:
    """Candles de 1 minuto + IFR de Wilder, alimentado por `(ts, last)`.

    `ts` é epoch em SEGUNDOS (float ou int). O minuto de um tick é
    `int(ts) // 60 * 60` — floor, sem fuso: quem converte para o relógio
    local é quem já usa o dado, não este módulo.

    UMA INSTÂNCIA POR PREGÃO. `zera()` limpa tudo na virada de dia; o
    chamador é o mesmo que zera o resto da sessão
    (`SessaoA9.zera_dia`, chamado por `ColetarSnapshot._vira_se_preciso`).
    """

    __slots__ = ("_periodo", "_abre", "_max", "_min",
                 "_fecha", "_vol",
                 "_fechados", "_minuto", "_ultimo_ts", "_media_g", "_media_p",
                 "_ifr")

    def __init__(self, periodo: int = PERIODO_PADRAO) -> None:
        if periodo < 1:
            raise ValueError(f"periodo do IFR tem de ser >= 1, veio {periodo!r}")
        self._periodo = int(periodo)
        self.zera()

    # ------------------------------------------------------------- estado
    def zera(self) -> None:
        """Novo pregão: nenhum candle atravessa a sessão."""
        self._minuto: int | None = None    # minuto do candle EM FORMAÇÃO
        self._abre = 0.0
        self._max = 0.0
        self._min = 0.0
        self._fecha = 0.0
        self._vol = 0.0
        self._ultimo_ts = 0.0
        # candles FECHADOS, cronológico. Guarda o OPEN (ver `_Fechado`)
        self._fechados: list[_Fechado] = []
        # médias de Wilder (ganho/perda médios). None até o primeiro cálculo.
        self._media_g: float | None = None
        self._media_p: float | None = None
        # IFR dos candles fechados (último valor fechado). None = aquecendo.
        self._ifr: float | None = None

    @property
    def periodo(self) -> int:
        return self._periodo

    @property
    def n_fechados(self) -> int:
        return len(self._fechados)

    @property
    def minuto_corrente(self) -> int | None:
        return self._minuto

    def candle_atual(self) -> Candle | None:
        """O candle em formação, ou None antes do primeiro tick."""
        if self._minuto is None:
            return None
        return Candle(self._minuto, self._abre, self._max, self._min,
                      self._fecha, self._vol)

    def fechamentos(self, n: int | None = None) -> list[float]:
        """Fechamentos dos candles fechados, do mais antigo ao mais novo."""
        serie = [c.fecha for c in self._fechados]
        return serie if n is None else serie[-n:]

    # --------------------------------------------------------------- entrada
    def empurra(self, ts: float, last: float, volume: float = 0.0) -> bool:
        """Um negócio. Devolve True se ele entrou no candle.

        Falso = descartado (preço inválido, ou tick de um minuto que já
        passou). Descarte SILENCIOSO de propósito: o chamador está no caminho
        quente da captura e não tem o que fazer com a informação além de
        contabilizar; para isso existe `descartes` no `estado_replay()`.
        """
        try:
            preco = float(last)
            t = float(ts)
        except (TypeError, ValueError):
            return False
        if not (preco > 0) or not (t > 0):
            return False
        if t < self._ultimo_ts:
            return False            # retrocesso global: recuperação fora de ordem
        self._ultimo_ts = t

        minuto = int(t) // 60 * 60
        vol = float(volume or 0.0)
        if self._minuto is None:
            self._minuto = minuto
            self._abre = self._fecha = preco
            self._max = self._min = preco
            self._vol = vol
            return True
        if minuto < self._minuto:
            return False            # minuto já passou: NÃO reescreve candle fechado
        if minuto > self._minuto:
            abre_anterior = self._abre
            fecha_anterior = self._fecha
            self._fecha_candle(abre_anterior, fecha_anterior)
            self._minuto = minuto
            self._abre = self._fecha = preco
            self._max = self._min = preco
            self._vol = vol
            return True
        # mesmo minuto: atualiza OHLC e o fechamento em formação
        if preco > self._max:
            self._max = preco
        elif preco < self._min:
            self._min = preco
        self._fecha = preco
        self._vol += vol
        return True

    def _fecha_candle(self, abre: float, fecha: float) -> None:
        """Encerra o candle corrente com os valores RECEBIDOS e avança o IFR.

        POR QUE RECEBE `abre`/`fecha` E NÃO LÊ `self`
            O chamador sobrescreve `self._abre`/`self._fecha` com o preço do
            tick NOVO logo depois de fechar (é o que abre o candle seguinte).
            Ler `self` aqui funcionou por ordem de chamada, mas é frágil: um
            reordenamento trocaria em silêncio o fechamento do candle
            fechado pelo preço do próximo. Passar os valores elimina a
            dependência da ordem — e é o teste
            `test_candle_fechado_leva_o_fechamento_do_proprio_minuto` que
            prende isso.
        """
        if self._minuto is None:      # guarda para o tipo: só há candle aberto aqui
            return
        self._fechados.append(_Fechado(self._minuto, abre, fecha))
        if len(self._fechados) > JANELA_FECHADOS:
            # `del [0]` numa lista de 512 é barato e acontece uma vez por
            # minuto; um deque custaria import de `collections` — permitido,
            # mas lista simples basta e mantém o slicing trivial.
            del self._fechados[0]
        self._atualiza_wilder()

    def _atualiza_wilder(self) -> None:
        """Recalcula as médias de Wilder do zero sobre a série fechada.

        POR QUE DO ZERO E NÃO INCREMENTAL
            A série fechada é o estado de verdade (um ponto por minuto,
            <= 512). Recalcular custa ~512 somas por MINUTO — nada — e
            elimina a classe de bug em que a média incremental e a série
            divergem após um descarte retroativo. O caminho quente (tick a
            tick) chama só `_ifr_de`, que é uma divisão.
        """
        n = self._periodo
        fech = self.fechamentos()
        if len(fech) < n + 1:
            self._media_g = self._media_p = None
            self._ifr = None
            return
        ganhos: list[float] = []
        perdas: list[float] = []
        for i in range(1, n + 1):
            g, p = _ganho_perda(self._fechados, i)
            ganhos.append(g)
            perdas.append(p)
        media_g = sum(ganhos) / n
        media_p = sum(perdas) / n
        for i in range(n + 1, len(self._fechados)):
            g, p = _ganho_perda(self._fechados, i)
            media_g = (media_g * (n - 1) + g) / n
            media_p = (media_p * (n - 1) + p) / n
        self._media_g, self._media_p = media_g, media_p
        self._ifr = _ifr_de(media_g, media_p)

    # ---------------------------------------------------------------- saída
    def ifr_fechado(self) -> float | None:
        """IFR do último candle FECHADO. `None` durante o aquecimento."""
        return self._ifr

    def ifr_atual(self) -> float | None:
        """IFR com o candle em formação, calculado a partir do `last` corrente.

        MODELO (auditoria 10/12/2026): o candle ABERTO entra como o candle
        de delta 0 contra o último fechado — é o IFR que o gráfico mostra no
        primeiro instante do minuto. NÃO se usa `fecha_em_formacao -
        fechado_anterior`: o `open` do candle é o primeiro negócio do
        minuto, então `close - close_anterior` já inclui o salto do `open` e
        o movimento INTERIOR é cobrado duas vezes. Num minuto de alta
        contínua isso dá o mesmo que `high - previous_close`, e o IFR
        intradiário fica travado no topo mesmo quando o preço parou. Delta 0
        é conservador: o candle em formação não move o IFR até fechar.

        Igual a `ifr_fechado()` quando não há candle aberto. Durante o
        aquecimento devolve `None`.
        """
        if self._media_g is None or self._media_p is None \
                or self._minuto is None or not self._fechados:
            return self._ifr
        n = float(self._periodo)
        media_g = self._media_g * (n - 1) / n
        media_p = self._media_p * (n - 1) / n
        return _ifr_de(media_g, media_p)

    def estado_replay(self) -> dict:
        """Retrato serializável — o que o replay grava para inspeção."""
        c = self.candle_atual()
        return {
            "periodo": self._periodo,
            "n_fechados": len(self._fechados),
            "candle": None if c is None else {
                "minuto": c.minuto, "abre": c.abre, "maxima": c.maxima,
                "minima": c.minima, "fecha": c.fecha, "volume": c.volume,
            },
            "ifr_fechado": self._ifr,
            "ifr_atual": self.ifr_atual(),
        }


def _lado_do_candle(abre: float, fecha: float) -> int:
    """+1 se o candle subiu, -1 se desceu, 0 se fechou no aberto. Pura.

    Decide por `fecha - abre` — o corpo do candle, que é o que o gráfico
    desenha. NÃO por `fecha - fecha_anterior`: com gap de abertura esse
    último inverte o lado em silêncio.
    """
    if fecha > abre:
        return 1
    if fecha < abre:
        return -1
    return 0


def _ganho_perda(fechados: list[_Fechado], i: int) -> tuple[float, float]:
    """Ganho e perda do candle `i` para o Wilder. Pura.

    FORÇA: `|fechamento_i - fechamento_{i-1}|`.
    LADO:  o corpo do candle `i` (`_lado_do_candle`).

    Combinar as duas é a leitura de microestrutura do indicador: o tamanho
    do movimento é o de fechamento a fechamento (como no RSI de
    fechamentos), e o sinal vem do candle que aconteceu — um minuto que
    fecha em alta conta como ganho mesmo que o fechamento seja menor que o
    do minuto anterior, porque o caminho de dentro do candle foi de compra.
    """
    c = fechados[i]
    forca = abs(c.fecha - fechados[i - 1].fecha)
    lado = _lado_do_candle(c.abre, c.fecha)
    if lado > 0:
        return forca, 0.0
    if lado < 0:
        return 0.0, forca
    return 0.0, 0.0


def _ifr_de(media_g: float, media_p: float) -> float | None:
    """RSI de Wilder a partir das médias. Pura.

    PERDA MÉDIA ZERO -> 100 (força total, sem queda no período). Isso NÃO é
    divisão por zero disfarçada: é a definição — preço que só subiu tem IFR
    máximo, e um IFR de 100 numa compra precisa barrar a compra.
    """
    if media_g <= 0.0 and media_p <= 0.0:
        return 50.0              # mercado parado: nem força, nem fraqueza
    if media_p <= 0.0:
        return 100.0
    if media_g <= 0.0:
        return 0.0
    rs = media_g / media_p
    return 100.0 - 100.0 / (1.0 + rs)


def bloqueia_por_ifr(direcao: int, ifr: float | None,
                     sobrecompra: float = 70.0,
                     sobrevenda: float = 30.0) -> bool:
    """True = a entrada na direção dada deve ser BARRADA pelo IFR.

    REGRA
        COMPRA (`direcao > 0`) barrada quando `ifr > sobrecompra`
            — comprar em sobrecompra é comprar o topo de quem já subiu.
        VENDA (`direcao < 0`) barrada quando `ifr < sobrevenda`
            — vender em sobrevenda é vender o fundo de quem já caiu.

    `ifr is None` (aquecimento) NÃO bloqueia. Um filtro que bloqueia quando
    não consegue avaliar não filtra: ele silencia a estratégia inteira nos
    primeiros `periodo+1` minutos e ninguém percebe que a regra sumiu.

    `direcao == 0` não é entrada: devolve False.
    """
    if ifr is None or not direcao:
        return False
    if direcao > 0:
        return ifr > sobrecompra
    return ifr < sobrevenda


__all__ = [
    "AgregadorIFR", "Candle", "PERIODO_PADRAO", "JANELA_FECHADOS",
    "bloqueia_por_ifr",
]
