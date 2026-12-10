from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

VAL_PCT = 0.70
HVN_FATOR = 2.0
LVN_FATOR = 0.4

def arredonda_bin(preco: float, bin_pontos: int = 5) -> float:
    if bin_pontos <= 0:
        raise ValueError("bin_pontos tem de ser > 0")
    return math.floor(preco / bin_pontos + 0.5) * bin_pontos

@dataclass
class NivelVolume:

    preco: float
    vol_total: float = 0.0
    vol_compra: float = 0.0
    vol_venda: float = 0.0
    n_ticks: int = 0

    @property
    def delta(self) -> float:
        return self.vol_compra - self.vol_venda

    def soma(self, volume: float, lado: int) -> None:
        v = float(volume or 0.0)
        if v <= 0:
            return
        self.vol_total += v
        self.n_ticks += 1
        if lado > 0:
            self.vol_compra += v
        elif lado < 0:
            self.vol_venda += v

@dataclass
class Resumo:

    poc: float | None = None
    vah: float | None = None
    val: float | None = None
    hvn: list[float] = field(default_factory=list)
    lvn: list[float] = field(default_factory=list)
    vol_total: float = 0.0
    delta: float = 0.0
    n_bins: int = 0

    def vazio(self) -> bool:
        return self.poc is None

class _Acumulador:

    def __init__(self, bin_pontos: int = 5) -> None:
        self.bin_pontos = int(bin_pontos)
        self.bins: dict[float, NivelVolume] = {}
        self.vol_total = 0.0
        self.delta = 0.0
        self._sujo = True
        self._cache: Resumo | None = None

    def soma(self, preco: float, volume: float, lado: int = 0) -> None:
        if preco is None or preco <= 0:
            return
        b = arredonda_bin(preco, self.bin_pontos)
        nv = self.bins.get(b)
        if nv is None:
            nv = NivelVolume(preco=b)
            self.bins[b] = nv
        antes_total = nv.vol_total
        antes_delta = nv.delta
        nv.soma(volume, lado)
        self.vol_total += nv.vol_total - antes_total
        self.delta += nv.delta - antes_delta
        if nv.vol_total != antes_total:
            self._sujo = True

    def _subtrai(self, preco: float, volume: float, lado: int) -> None:
        b = arredonda_bin(preco, self.bin_pontos)
        nv = self.bins.get(b)
        if nv is None:
            return
        v = float(volume or 0.0)
        if v <= 0:
            return
        antes_total, antes_delta = nv.vol_total, nv.delta
        nv.vol_total = max(0.0, nv.vol_total - v)
        nv.n_ticks = max(0, nv.n_ticks - 1)
        if lado > 0:
            nv.vol_compra = max(0.0, nv.vol_compra - v)
        elif lado < 0:
            nv.vol_venda = max(0.0, nv.vol_venda - v)
        self.vol_total = max(0.0, self.vol_total - (antes_total - nv.vol_total))
        self.delta -= (antes_delta - nv.delta)
        if nv.vol_total <= 0:
            self.bins.pop(b, None)
        self._sujo = True

    def resumo(self) -> Resumo:
        if self._cache is not None and not self._sujo:
            return self._cache

        if not self.bins:
            self._cache = Resumo()
            self._sujo = False
            return self._cache

        precos = sorted(self.bins)
        vol = {p: self.bins[p].vol_total for p in precos}
        total = sum(vol.values())
        if total <= 0:
            self._cache = Resumo()
            self._sujo = False
            return self._cache

        maior = max(vol.values())
        candidatos = [p for p in precos if vol[p] == maior]
        meio = (precos[0] + precos[-1]) / 2.0
        poc = min(candidatos, key=lambda p: abs(p - meio))

        i_poc = precos.index(poc)
        lo = hi = i_poc
        acumulado = vol[poc]
        alvo = total * VAL_PCT
        while acumulado < alvo and (lo > 0 or hi < len(precos) - 1):
            acima = vol[precos[hi + 1]] if hi + 1 < len(precos) else -1.0
            abaixo = vol[precos[lo - 1]] if lo - 1 >= 0 else -1.0
            if acima >= abaixo:
                hi += 1
                acumulado += acima if acima > 0 else 0.0
            else:
                lo -= 1
                acumulado += abaixo if abaixo > 0 else 0.0
        val = precos[lo]
        vah = precos[hi]

        media = total / len(precos)
        hvn = [p for p in precos if vol[p] >= HVN_FATOR * media]
        lvn = [p for p in precos if vol[p] <= LVN_FATOR * media]

        self._cache = Resumo(poc=poc, vah=vah, val=val, hvn=hvn, lvn=lvn,
                             vol_total=total, delta=self.delta,
                             n_bins=len(precos))
        self._sujo = False
        return self._cache

    def zera(self) -> None:
        self.bins.clear()
        self.vol_total = 0.0
        self.delta = 0.0
        self._sujo = True
        self._cache = None

class SessionProfile(_Acumulador):

    def __init__(self, bin_pontos: int = 5) -> None:
        super().__init__(bin_pontos)
        self.perfil_d1: Resumo | None = None
        self.poc_d1_virgem = False
        self._tocou_poc_d1 = False

    def zera_dia(self) -> Resumo | None:
        atual = self.resumo() if self.bins else None
        if atual is not None and not atual.vazio():
            self.perfil_d1 = atual
            self.poc_d1_virgem = False
            self._tocou_poc_d1 = False
        arquivado = self.perfil_d1
        self.zera()
        return arquivado

    def toca(self, preco: float, tolerancia: float = 5.0) -> bool:
        if self.perfil_d1 is None or self.perfil_d1.poc is None:
            return False
        if self._tocou_poc_d1:
            return False
        if abs(preco - self.perfil_d1.poc) <= tolerancia:
            self._tocou_poc_d1 = True
            self.poc_d1_virgem = False
            return True
        return False

    def resumo(self) -> Resumo:  # type: ignore[override]
        r = super().resumo()
        if self.perfil_d1 is not None:
            pass
        return r

class RollingProfile(_Acumulador):

    def __init__(self, janela_s: float = 1800.0, bin_pontos: int = 5) -> None:
        super().__init__(bin_pontos)
        self.janela_s = float(janela_s)
        self._fila: deque[tuple[float, float, float, int]] = deque()
        self._ultimo_ts = 0.0

    def soma_em(self, ts: float, preco: float, volume: float,
                lado: int = 0) -> None:
        ts = float(ts)
        self._ultimo_ts = max(self._ultimo_ts, ts)
        self.soma(preco, volume, lado)
        self._fila.append((ts, preco, float(volume or 0.0), lado))
        self._expira()

    def _expira(self) -> None:
        corte = self._ultimo_ts - self.janela_s
        while self._fila and self._fila[0][0] < corte:
            _, preco, vol, lado = self._fila.popleft()
            self._subtrai(preco, vol, lado)

    def zera(self) -> None:
        super().zera()
        self._fila.clear()
        self._ultimo_ts = 0.0
