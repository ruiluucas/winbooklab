from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .mercado import Snapshot, Tick
from .microestrutura import (
    LeituraFluxo, OfiRolante, absorcao, book_skew, distancia_zonas, exaustao,
    microprice, ofi_normalizado,
)
from .perfil_volume import RollingProfile, SessionProfile

JANELA_FLUXO_S = 3.0
JANELA_OFI_CURTA_S = 1.0
COOLDOWN_GATILHO_S = 3.0

@dataclass
class Microestrutura:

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
    ofi_norm_1s: float = 0.0
    taxa_recomposicao_l1: float = 0.0
    absorcao: str | None = None
    exaustao: str | None = None
    dist_zona: float | None = None

    def como_dict(self) -> dict:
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
    ts = getattr(snap, "ts", None)
    if ts is None:
        return None
    try:
        return float(ts.timestamp())
    except AttributeError:
        try:
            return float(ts)
        except (TypeError, ValueError):
            return None

class RastreadorMicroestrutura:

    def __init__(self, bin_pontos: int = 5, janela_rolling_s: float = 1800.0,
                 janela_fluxo_s: float = JANELA_FLUXO_S,
                 cooldown_s: float = COOLDOWN_GATILHO_S) -> None:
        self.sessao = SessionProfile(bin_pontos=bin_pontos)
        self.rolling = RollingProfile(janela_s=janela_rolling_s,
                                      bin_pontos=bin_pontos)
        self.ofi = OfiRolante()
        self.janela_fluxo_s = float(janela_fluxo_s)
        self.cooldown_s = float(cooldown_s)

        self._fluxo: deque[tuple[float, int, float, float]] = deque()
        self._mids: deque[tuple[float, float]] = deque()
        self._vol_janela = 0.0
        self._vol_compra_janela = 0.0
        self._vol_venda_janela = 0.0
        self._ts_ultimo = 0.0
        self._preco_ini_janela: float | None = None
        self._mid_ini_janela: float | None = None
        self._agressao_janela_anterior = 0.0
        self._compra_janela_anterior = 0.0
        self._venda_janela_anterior = 0.0
        self._ultimo_q_bid = 0.0
        self._ultimo_q_ask = 0.0
        self._ultimo_p_bid = 0.0
        self._ultimo_p_ask = 0.0
        self._ultimo_snap: Snapshot | None = None
        self._last_fire: dict[str, float] = {}
        self.absorcao_atual: str | None = None
        self.exaustao_atual: str | None = None

    def empurra_tick(self, tick: Tick) -> None:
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
        self._expira_fluxo()

    def empurra_snapshot(self, snap: Snapshot) -> float:
        if snap is None:
            return 0.0
        passo = self.ofi.empurra(snap)
        self._ultimo_snap = snap
        if self._mid_ini_janela is None:
            self._mid_ini_janela = snap.mid
        ts_snap = _ts_do(snap)
        if ts_snap is not None:
            self._mids.append((ts_snap, snap.mid))
            self._expira_fluxo()
        self._atualiza_detectores()
        return passo

    def _expira_fluxo(self) -> None:
        """Guarda 2 janelas: a base anterior sai da faixa [t-2W, t-W).

        Manter só W obrigava a base a ser capturada no instante em que
        algo expirava — um snapshot arbitrário de dentro da janela.
        """
        corte = self._ts_ultimo - 2.0 * self.janela_fluxo_s
        while self._fluxo and self._fluxo[0][0] < corte:
            self._fluxo.popleft()
        while self._mids and self._mids[0][0] < corte:
            self._mids.popleft()

    def _volumes(self) -> tuple[float, float, float, float]:
        """Volumes da janela atual [t-W, t] e da anterior [t-2W, t-W)."""
        ts = self._ts_ultimo
        ini_atual = ts - self.janela_fluxo_s
        ini_ant = ts - 2.0 * self.janela_fluxo_s
        vc = vv = vc_ant = vv_ant = 0.0
        for t, lado, vol, _ in self._fluxo:
            if t < ini_ant:
                continue
            if t < ini_atual:
                if lado > 0:
                    vc_ant += vol
                elif lado < 0:
                    vv_ant += vol
            else:
                if lado > 0:
                    vc += vol
                elif lado < 0:
                    vv += vol
        return vc, vv, vc_ant, vv_ant

    def _varredura_mid_anterior(self) -> float:
        """Variação do mid na faixa [t-2W, t-W): o impulso prévio.

        Sem uma amostra de mid dentro da faixa, devolve 0: ausência de
        evidência de impulso não é impulso.
        """
        ts = self._ts_ultimo
        ini_ant = ts - 2.0 * self.janela_fluxo_s
        ini_atual = ts - self.janela_fluxo_s
        amostras = [(t, m) for t, m in self._mids if ini_ant <= t < ini_atual]
        if len(amostras) < 2:
            return 0.0
        return amostras[-1][1] - amostras[0][1]

    def _agressao_atual(self) -> float:
        vc, vv, _, _ = self._volumes()
        return vc + vv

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
        ts_snap = _ts_do(snap)
        if ts_snap is not None and self._ts_ultimo:
            self._ts_ultimo = max(self._ts_ultimo, ts_snap)
        vc, vv, vc_ant, vv_ant = self._volumes()
        p_ini, p_fim = self._preco_ini_e_fim(snap)
        q_bid, q_ask, p_bid, p_ask = self._topo_livro(snap)
        leitura = LeituraFluxo(
            vol_compra=vc, vol_venda=vv,
            preco_ini=p_ini, preco_fim=p_fim,
            q_bid=q_bid, q_bid_antes=self._ultimo_q_bid,
            q_ask=q_ask, q_ask_antes=self._ultimo_q_ask,
            ofi_1s=self.ofi.soma(JANELA_OFI_CURTA_S, ts_snap),
            p_bid=p_bid, p_bid_antes=self._ultimo_p_bid,
            p_ask=p_ask, p_ask_antes=self._ultimo_p_ask,
            recomposicao_bid=self._recomposicao_bid(snap, q_bid, p_bid),
            recomposicao_ask=self._recomposicao_ask(snap, q_ask, p_ask),
            delta_mid_ant=self._varredura_mid_anterior(),
        )
        self._aplica_gatilhos(leitura, d, vc, vv, vc_ant, vv_ant, snap)
        self._ultimo_q_bid, self._ultimo_q_ask = q_bid, q_ask
        self._ultimo_p_bid, self._ultimo_p_ask = p_bid, p_ask

    def _preco_ini_e_fim(self, snap: Snapshot) -> tuple[float, float]:
        """Mid no início e no fim da janela — não preço de trade.

        `_fluxo[0][3]` é o `last` do tick mais antigo: carrega bid-ask
        bounce de ±2,5 pts e não reflete o livro que os gatilhos leem.
        """
        mid_fim = snap.mid
        mid_ini = self._mid_ini_janela
        if mid_ini is None:
            mid_ini = mid_fim
        return mid_ini, mid_fim

    @staticmethod
    def _topo_livro(snap: Snapshot) -> tuple[float, float, float, float]:
        """Melhor nível apenas: fila e preço do topo do bid e do ask.

        Somar os 10 níveis do ladder devolvia a profundidade inteira do
        livro, incompatível com p_bid/p_ask (que são do topo).
        """
        q_bid = q_ask = p_bid = p_ask = 0.0
        for lado, preco, vol in snap.ladder:
            ilado = int(lado)
            if ilado == 2:
                if float(preco) > p_bid:
                    p_bid, q_bid = float(preco), float(vol)
            elif ilado == 1:
                if p_ask == 0.0 or float(preco) < p_ask:
                    p_ask, q_ask = float(preco), float(vol)
        return q_bid, q_ask, p_bid, p_ask

    def _recomposicao_bid(self, snap: Snapshot, q_bid: float,
                          p_bid: float) -> float:
        if self._ultimo_p_bid <= 0.0 or p_bid != self._ultimo_p_bid:
            return 0.0
        return max(0.0, q_bid - self._ultimo_q_bid)

    def _recomposicao_ask(self, snap: Snapshot, q_ask: float,
                          p_ask: float) -> float:
        if self._ultimo_p_ask <= 0.0 or p_ask != self._ultimo_p_ask:
            return 0.0
        return max(0.0, q_ask - self._ultimo_q_ask)

    def _aplica_gatilhos(self, leitura: LeituraFluxo, d: float,
                         vc: float, vv: float, vc_ant: float, vv_ant: float,
                         snap: Snapshot) -> None:
        agora = _ts_do(snap) or self._ts_ultimo
        abs_sinal = absorcao(leitura, d)
        if abs_sinal is not None and self._em_cooldown("absorcao", agora):
            abs_sinal = None
        if abs_sinal is not None:
            self._last_fire["absorcao"] = agora
        base = vc_ant if vc >= vv else vv_ant
        exa_sinal = exaustao(leitura, d, base)
        if exa_sinal is not None and self._em_cooldown("exaustao", agora):
            exa_sinal = None
        if exa_sinal is not None:
            self._last_fire["exaustao"] = agora
        self.absorcao_atual = abs_sinal
        self.exaustao_atual = exa_sinal

    def _em_cooldown(self, tipo: str, agora: float) -> bool:
        ultimo = self._last_fire.get(tipo)
        if ultimo is None:
            return False
        return (agora - ultimo) < self.cooldown_s

    def leitura(self) -> Microestrutura:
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
            ofi_1s=self.ofi.soma(1.0, _ts_do(snap)),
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

    def zera_dia(self) -> None:
        self.sessao.zera_dia()
        self.rolling.zera()
        self.ofi.zera()
        self._fluxo.clear()
        self._mids.clear()
        self._vol_janela = 0.0
        self._vol_compra_janela = 0.0
        self._vol_venda_janela = 0.0
        self._ts_ultimo = 0.0
        self._mid_ini_janela = None
        self._agressao_janela_anterior = 0.0
        self._compra_janela_anterior = 0.0
        self._venda_janela_anterior = 0.0
        self._ultimo_q_bid = self._ultimo_q_ask = 0.0
        self._ultimo_p_bid = self._ultimo_p_ask = 0.0
        self._last_fire.clear()
        self._ultimo_snap = None
        self.absorcao_atual = self.exaustao_atual = None
