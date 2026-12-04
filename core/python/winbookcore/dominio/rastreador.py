"""Rastreador de microestrutura: junta perfil + book + fluxo num objeto só.

POR QUE UM OBJETO E NÃO TRÊS
    `SessionProfile`, `RollingProfile`, `OfiRolante` e os detectores precisam
    dos MESMOS dados no MESMO instante. Manter cada um no `EstadoDeMercado`
    faria o caso de uso chamar quatro APIs e sincronizar janelas de tempo à
    mão — exatamente o tipo de coisa que diverge entre replay e ao vivo.

    Aqui há um `empurra_tick()` e um `empurra_snapshot()`, e o objeto cuida da
    ordem. O custo é O(1) por tick no caso comum.

JANELA DE FLUXO CURTO
    Absorção e exaustão olham uma janela de 1-3 s de agressão. Guarda-se
    (ts, lado, volume) numa `deque` pequena e expira o que sai — mesmo padrão
    da janela de agressão do A9.

SEM I/O
    Nada aqui abre socket, lê relógio ou escreve em banco.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .mercado import Snapshot, Tick
from .microestrutura import (
    LeituraFluxo, OfiRolante, absorcao, book_skew, distancia_zonas, exaustao,
    microprice, ofi_normalizado,
)
from .perfil_volume import RollingProfile, SessionProfile

#: Janela de agressão usada nos detectores (segundos).
JANELA_FLUXO_S = 3.0
#: Janela curta do OFI para exaustão.
JANELA_OFI_CURTA_S = 1.0


@dataclass
class Microestrutura:
    """Estado corrente de microestrutura — é isto que vai para o WebSocket."""

    poc: float | None = None
    vah: float | None = None
    val: float | None = None
    delta_total: float = 0.0
    poc_d1: float | None = None
    vah_d1: float | None = None
    val_d1: float | None = None
    poc_d1_virgem: bool = False
    microprice: float | None = None
    book_skew: float | None = None
    ofi_1s: float = 0.0
    ofi_5s: float = 0.0
    #: OFI da janela de 1 s dividido pela profundidade média do topo.
    #: 0.0 quando não há profundidade (livro vazio/leilão) — não é infinito.
    ofi_norm_1s: float = 0.0
    #: Volume reposto no melhor bid/ask SEM deslocamento de preço, na janela
    #: de 1 s. Distingue absorção real (recarga) de simples consumo de fila.
    taxa_recomposicao_l1: float = 0.0
    absorcao: str | None = None
    exaustao: str | None = None
    dist_zona: float | None = None

    def como_dict(self) -> dict:
        """Payload do WS. Nomes curtos, tipos simples, sem NaN.

        `None` em JSON é `null`, que o app já trata como "sem dado" — nunca
        se inventa 0,0 para um valor que não foi medido.
        """
        return {
            "poc": self.poc,
            "vah": self.vah,
            "val": self.val,
            "delta_total": self.delta_total,
            "poc_d1": self.poc_d1,
            "vah_d1": self.vah_d1,
            "val_d1": self.val_d1,
            "poc_d1_virgem": self.poc_d1_virgem,
            "microprice": self.microprice,
            "book_skew": self.book_skew,
            "ofi_1s": self.ofi_1s,
            "ofi_5s": self.ofi_5s,
            "ofi_norm_1s": self.ofi_norm_1s,
            "taxa_recomposicao_l1": self.taxa_recomposicao_l1,
            "absorcao": self.absorcao,
            "exaustao": self.exaustao,
            "dist_zona": self.dist_zona,
        }


def _ts_do(snap) -> float | None:
    """Carimbo do snapshot em epoch, ou None.

    Isolado numa função porque `ts` pode vir de fontes diferentes (replay,
    live, teste) e o rastreador não deve assumir um tipo. `None` = não sei,
    e `ofi.soma` já trata isso.

    POR QUE NÃO `_ts_ultimo` (04/12/2026 — achado E5)
        `_ts_ultimo` é a marca do último TICK. Usá-la como âncora do OFI faz
        a janela de 1 s medir a partir do último NEGÓCIO, não do instante do
        livro. Com fluxo parado, os dois divergem sem limite — e é nesse
        regime que a exaustão precisa acertar.
    """
    ts = getattr(snap, "ts", None)
    if ts is None:
        return None
    try:
        return float(ts.timestamp())
    except AttributeError:
        try:
            return float(ts)          # replay/teste pode entregar epoch
        except (TypeError, ValueError):
            return None


class RastreadorMicroestrutura:
    """Acumula tudo em O(1) por evento e responde `leitura()`."""

    def __init__(self, bin_pontos: int = 5, janela_rolling_s: float = 1800.0,
                 janela_fluxo_s: float = JANELA_FLUXO_S) -> None:
        self.sessao = SessionProfile(bin_pontos=bin_pontos)
        self.rolling = RollingProfile(janela_s=janela_rolling_s,
                                      bin_pontos=bin_pontos)
        self.ofi = OfiRolante()
        self.janela_fluxo_s = float(janela_fluxo_s)

        self._fluxo: deque[tuple[float, int, float, float]] = deque()
        # Soma de volume da janela mantida INCREMENTAL. Antes `_agressao_atual()`
        # percorria a deque inteira a cada tick que expirava: O(n²) e 79 µs por
        # tick (medido com cProfile). Agora é O(1).
        self._vol_janela = 0.0
        # Volume por lado na janela, também incremental. `_atualiza_detectores`
        # varria a deque duas vezes por snapshot: era o segundo O(n).
        self._vol_compra_janela = 0.0
        self._vol_venda_janela = 0.0
        self._ts_ultimo = 0.0
        self._preco_ini_janela: float | None = None
        self._agressao_janela_anterior = 0.0
        self._ultimo_q_bid = 0.0
        self._ultimo_q_ask = 0.0
        self._ultimo_snap: Snapshot | None = None
        self.absorcao_atual: str | None = None
        self.exaustao_atual: str | None = None

    # ------------------------------------------------------------ entrada
    def empurra_tick(self, tick: Tick) -> None:
        """Acumula um negócio nos dois perfis e na janela de fluxo.

        O perfil usa o PREÇO DO NEGÓCIO (`last`), não o mid: Volume Profile é
        volume NEGOCIADO em cada preço. Usar mid inventaria volume em preços
        onde ninguém tradou.
        """
        preco = float(tick.last or 0.0)
        if preco <= 0:
            return
        ts = tick.ts.timestamp()
        self._ts_ultimo = max(self._ts_ultimo, ts)
        lado = int(tick.lado or 0)
        vol = float(tick.volume or 0.0)
        if vol <= 0:
            return

        self.sessao.soma(preco, vol, lado)
        self.sessao.toca(preco)
        self.rolling.soma_em(ts, preco, vol, lado)

        self._fluxo.append((ts, lado, vol, preco))
        self._vol_janela += vol
        if lado > 0:
            self._vol_compra_janela += vol
        elif lado < 0:
            self._vol_venda_janela += vol
        self._expira_fluxo()

    def empurra_snapshot(self, snap: Snapshot) -> float:
        """Processa um snapshot: OFI e guarda filas para a absorção.

        Devolve o OFI do passo (para quem quiser plotar).
        """
        if snap is None:
            return 0.0
        passo = self.ofi.empurra(snap)
        self._ultimo_snap = snap
        self._atualiza_detectores()
        return passo

    # ------------------------------------------------------------- saída
    def _expira_fluxo(self) -> None:
        corte = self._ts_ultimo - self.janela_fluxo_s
        # A base de comparação da exaustão é o volume que ocupava a janela
        # imediatamente antes do corte — capturado ANTES de qualquer remoção.
        #
        # DEFEITO QUE ISSO CORRIGE (auditoria 01/12/2026)
        #   Antes, `_agressao_janela_anterior` recebia a soma do que expirou
        #   NO LOTE. Depois de um buraco de fita (gap, reload lento), o
        #   primeiro tick seguinte expirava 3 s + o gap inteiro de uma vez,
        #   e a base virava aquele volume inflado. `exaustao()` então exigia
        #   `agora <= agressao_antes * QUEDA`, que nunca era satisfeito:
        #   a exaustão deixava de disparar pelo resto da sessão, em silêncio.
        #
        #   Também falhava no sentido oposto quando expirava um tick por vez:
        #   a base virava aquele único tick (subestima) e a exaustão disparava
        #   contra qualquer coisa.
        if self._fluxo and self._fluxo[0][0] < corte:
            self._agressao_janela_anterior = self._vol_janela
        while self._fluxo and self._fluxo[0][0] < corte:
            _, lado_s, vol, _ = self._fluxo.popleft()
            self._vol_janela -= vol
            if lado_s > 0:
                self._vol_compra_janela -= vol
            elif lado_s < 0:
                self._vol_venda_janela -= vol

    def _agressao_atual(self) -> float:
        """Volume agressivo na janela. O(1): mantido em `_vol_janela`."""
        return max(0.0, self._vol_janela)

    def _zonas(self) -> list[float]:
        r = self.sessao.resumo()
        d1 = self.sessao.perfil_d1
        return [z for z in (
            r.poc, r.vah, r.val,
            d1.poc if d1 else None,
            d1.vah if d1 else None,
            d1.val if d1 else None,
            *(r.hvn or ()),
        ) if z]

    def _atualiza_detectores(self) -> None:
        snap = self._ultimo_snap
        if snap is None or not self._fluxo:
            return
        preco = snap.mid
        zonas = self._zonas()
        d = distancia_zonas(preco, zonas)
        if d == float("inf"):
            self.absorcao_atual = self.exaustao_atual = None
            return
        vc = max(0.0, self._vol_compra_janela)
        vv = max(0.0, self._vol_venda_janela)
        p_ini = self._fluxo[0][3]
        q_bid = q_ask = 0.0
        for lado, _, vol in snap.ladder:
            if int(lado) == 2:
                q_bid += float(vol)
            elif int(lado) == 1:
                q_ask += float(vol)
        leitura = LeituraFluxo(
            vol_compra=vc, vol_venda=vv,
            preco_ini=p_ini, preco_fim=preco,
            q_bid=q_bid, q_bid_antes=self._ultimo_q_bid,
            q_ask=q_ask, q_ask_antes=self._ultimo_q_ask,
            # ÂNCORA NO RELÓGIO DO SNAPSHOT (04/12/2026 — achado E5)
            #   Era `self._ts_ultimo`, que é o carimbo do último TICK. Quando
            #   o tick para (fluxo morto, rajada, queda de fita), ele congela
            #   no passado enquanto o snapshot continua chegando — e o "último
            #   segundo" do OFI passa a ser o último segundo COM NEGÓCIO, que
            #   pode ser minutos atrás.
            #
            #   O erro aparece justamente no regime que a exaustão precisa
            #   detectar. `Snapshot.ts` é o instante de captura do livro
            #   (ver `dominio/mercado.py`), que é o que a janela quer medir.
            ofi_1s=self.ofi.soma(JANELA_OFI_CURTA_S, _ts_do(snap)),
        )
        self.absorcao_atual = absorcao(leitura, d)
        self.exaustao_atual = exaustao(leitura, d, self._agressao_janela_anterior)
        self._ultimo_q_bid, self._ultimo_q_ask = q_bid, q_ask

    def leitura(self) -> Microestrutura:
        """Retrato para o WS. Não recalcula nada caro além de `resumo()`."""
        r = self.sessao.resumo()
        d1 = self.sessao.perfil_d1
        snap = self._ultimo_snap
        zonas = self._zonas()
        preco = snap.mid if snap is not None else None
        d = distancia_zonas(preco, zonas) if preco is not None else None
        return Microestrutura(
            poc=r.poc, vah=r.vah, val=r.val, delta_total=r.delta,
            poc_d1=d1.poc if d1 else None,
            vah_d1=d1.vah if d1 else None,
            val_d1=d1.val if d1 else None,
            poc_d1_virgem=self.sessao.poc_d1_virgem,
            microprice=microprice(snap),
            book_skew=book_skew(snap),
            # Mesma âncora do snapshot (E5); ver a explicação acima.
            ofi_1s=self.ofi.soma(1.0, _ts_do(snap)),
            # TODAS as janelas do OFI ancoradas no SNAPSHOT (04/12/2026 —
            # achado E5). Só trocar a `ofi_1s` deixava 5s, norm e recomposição
            # presas no relógio do tick — meio conserto, que é pior que
            # nenhum porque o painel mistura janelas de âncoras diferentes.
            ofi_5s=self.ofi.soma(5.0, _ts_do(snap)),
            ofi_norm_1s=ofi_normalizado(
                self.ofi.soma(1.0, _ts_do(snap)),
                self.ofi.profundidade_media(1.0, _ts_do(snap))),
            taxa_recomposicao_l1=self.ofi.recomposicao(
                1.0, _ts_do(snap)),
            absorcao=self.absorcao_atual,
            exaustao=self.exaustao_atual,
            dist_zona=d if d != float("inf") else None,
        )

    # ------------------------------------------------------------- ciclo
    def zera_dia(self) -> None:
        """Virada de pregão: arquiva o perfil em D-1 e zera o resto.

        O `RollingProfile` também zera: janela móvel atravessando a noite
        misturaria pregões que não têm relação de preço entre si.
        """
        self.sessao.zera_dia()
        self.rolling.zera()
        self.ofi.zera()
        self._fluxo.clear()
        self._vol_janela = 0.0
        self._vol_compra_janela = 0.0
        self._vol_venda_janela = 0.0
        self._ts_ultimo = 0.0
        self._agressao_janela_anterior = 0.0
        self._ultimo_q_bid = self._ultimo_q_ask = 0.0
        self._ultimo_snap = None
        self.absorcao_atual = self.exaustao_atual = None
