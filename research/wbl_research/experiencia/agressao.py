from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

@dataclass(slots=True)
class AgressaoEntre:

    n: int = 0
    neg_compra: int = 0
    neg_venda: int = 0
    neg_indefinido: int = 0
    vol_compra: float = 0.0
    vol_venda: float = 0.0

    def soma(self, lado: int, volume: float) -> None:
        self.n += 1
        if lado > 0:
            self.neg_compra += 1
            self.vol_compra += volume
        elif lado < 0:
            self.neg_venda += 1
            self.vol_venda += volume
        else:
            self.neg_indefinido += 1

    def como_dict(self) -> dict:
        tot = self.neg_compra + self.neg_venda
        return {
            "n": self.n,
            "neg_compra": self.neg_compra, "neg_venda": self.neg_venda,
            "neg_indefinido": self.neg_indefinido,
            "vol_compra": round(self.vol_compra, 1),
            "vol_venda": round(self.vol_venda, 1),
            "razao_neg": (self.neg_compra / tot) if tot else None,
            "razao_vol": (self.vol_compra / (self.vol_compra + self.vol_venda))
            if (self.vol_compra + self.vol_venda) else None,
        }

class JanelaDeAgressao:

    def __init__(self, janela_s: float = 35.0):
        self.janela_s = janela_s
        self._ticks: deque[tuple[float, int, float]] = deque()
        self._ultimo_ts: float | None = None

    def empurra(self, ts_s: float, lado: int, volume: float = 0.0) -> None:
        if self._ultimo_ts is not None and ts_s < self._ultimo_ts:
            raise RuntimeError(
                f"fita fora de ordem: {ts_s} depois de {self._ultimo_ts}. "
                "Reordenar a fita esconde a sequência que decide a leitura.")
        self._ultimo_ts = ts_s
        self._ticks.append((float(ts_s), int(lado), float(volume or 0.0)))
        corte = ts_s - self.janela_s
        while self._ticks and self._ticks[0][0] < corte:
            self._ticks.popleft()

    def entre(self, segundos: float, *, agora: float | None = None) -> AgressaoEntre:
        ref = self._ultimo_ts if agora is None else float(agora)
        res = AgressaoEntre()
        if ref is None:
            return res
        corte = ref - segundos
        for ts, lado, vol in reversed(self._ticks):
            if ts < corte:
                break
            res.soma(lado, vol)
        return res

    def __len__(self) -> int:
        return len(self._ticks)

def agressao_na_entrada(janela: JanelaDeAgressao, *,
                        segundos_instante: float = 1.0,
                        segundos_curto: float = 5.0,
                        segundos_regra: float = 30.0) -> dict:
    return {
        "toque_1s": janela.entre(segundos_instante).como_dict(),
        "janela_5s": janela.entre(segundos_curto).como_dict(),
        "janela_30s": janela.entre(segundos_regra).como_dict(),
        "n_fita_na_janela": len(janela),
    }

def desequilibrio(a: AgressaoEntre) -> float | None:
    comp = a.neg_compra + a.vol_compra
    vend = a.neg_venda + a.vol_venda
    if comp + vend <= 0:
        return None
    if comp <= 0 or vend <= 0:
        return None
    return math.log2(comp / vend)

__all__ = ["AgressaoEntre", "JanelaDeAgressao", "agressao_na_entrada",
           "desequilibrio"]
