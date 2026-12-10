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
                 janela_fluxo_s: float = JANELA_FLUXO_S) -> None:
        self.sessao = SessionProfile(bin_pontos=bin_pontos)
        self.rolling = RollingProfile(janela_s=janela_rolling_s,
                                      bin_pontos=bin_pontos)
        self.ofi = OfiRolante()
        self.janela_fluxo_s = float(janela_fluxo_s)

        self._fluxo: deque[tuple[float, int, float, float]] = deque()
        self._vol_janela = 0.0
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
        self._vol_janela += vol
        if lado > 0:
            self._vol_compra_janela += vol
        elif lado < 0:
            self._vol_venda_janela += vol
        self._expira_fluxo()

    def empurra_snapshot(self, snap: Snapshot) -> float:
        if snap is None:
            return 0.0
        passo = self.ofi.empurra(snap)
        self._ultimo_snap = snap
        self._atualiza_detectores()
        return passo

    def _expira_fluxo(self) -> None:
        corte = self._ts_ultimo - self.janela_fluxo_s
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
            ofi_1s=self.ofi.soma(JANELA_OFI_CURTA_S, _ts_do(snap)),
        )
        self.absorcao_atual = absorcao(leitura, d)
        self.exaustao_atual = exaustao(leitura, d, self._agressao_janela_anterior)
        self._ultimo_q_bid, self._ultimo_q_ask = q_bid, q_ask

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
        self._vol_janela = 0.0
        self._vol_compra_janela = 0.0
        self._vol_venda_janela = 0.0
        self._ts_ultimo = 0.0
        self._agressao_janela_anterior = 0.0
        self._ultimo_q_bid = self._ultimo_q_ask = 0.0
        self._ultimo_snap = None
        self.absorcao_atual = self.exaustao_atual = None
