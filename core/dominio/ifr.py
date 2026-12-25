from __future__ import annotations

from dataclasses import dataclass

PERIODO_PADRAO = 14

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

    __slots__ = ("minuto", "abre", "fecha")

    def __init__(self, minuto: int, abre: float, fecha: float) -> None:
        self.minuto = minuto
        self.abre = abre
        self.fecha = fecha

    def __repr__(self) -> str:
        return (f"_Fechado(minuto={self.minuto}, abre={self.abre!r}, "
                f"fecha={self.fecha!r})")

class AgregadorIFR:

    __slots__ = ("_periodo", "_abre", "_max", "_min",
                 "_fecha", "_vol",
                 "_fechados", "_minuto", "_ultimo_ts", "_media_g", "_media_p",
                 "_ifr")

    def __init__(self, periodo: int = PERIODO_PADRAO) -> None:
        if periodo < 1:
            raise ValueError(f"periodo do IFR tem de ser >= 1, veio {periodo!r}")
        self._periodo = int(periodo)
        self.zera()

    def zera(self) -> None:
        """Novo pregão: nenhum candle atravessa a sessão."""
        self._minuto: int | None = None
        self._abre = 0.0
        self._max = 0.0
        self._min = 0.0
        self._fecha = 0.0
        self._vol = 0.0
        self._ultimo_ts = 0.0
        self._fechados: list[_Fechado] = []
        self._media_g: float | None = None
        self._media_p: float | None = None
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
        ""
        serie = [c.fecha for c in self._fechados]
        return serie if n is None else serie[-n:]

    def empurra(self, ts: float, last: float, volume: float = 0.0) -> bool:
        try:
            preco = float(last)
            t = float(ts)
        except (TypeError, ValueError):
            return False
        if not (preco > 0) or not (t > 0):
            return False
        if t < self._ultimo_ts:
            return False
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
            return False
        if minuto > self._minuto:
            abre_anterior = self._abre
            fecha_anterior = self._fecha
            self._fecha_candle(abre_anterior, fecha_anterior)
            self._minuto = minuto
            self._abre = self._fecha = preco
            self._max = self._min = preco
            self._vol = vol
            return True
        if preco > self._max:
            self._max = preco
        elif preco < self._min:
            self._min = preco
        self._fecha = preco
        self._vol += vol
        return True

    def _fecha_candle(self, abre: float, fecha: float) -> None:
        if self._minuto is None:
            return
        self._fechados.append(_Fechado(self._minuto, abre, fecha))
        if len(self._fechados) > JANELA_FECHADOS:
            del self._fechados[0]
        self._atualiza_wilder()

    def _atualiza_wilder(self) -> None:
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

    def ifr_fechado(self) -> float | None:
        ""
        return self._ifr

    def ifr_atual(self) -> float | None:
        if self._media_g is None or self._media_p is None \
                or self._minuto is None or not self._fechados:
            return self._ifr
        n = float(self._periodo)
        delta = self._fecha - self._fechados[-1].fecha
        media_g = (self._media_g * (n - 1) + (delta if delta > 0 else 0.0)) / n
        media_p = (self._media_p * (n - 1) + (-delta if delta < 0 else 0.0)) / n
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
    if fecha > abre:
        return 1
    if fecha < abre:
        return -1
    return 0

def _ganho_perda(fechados: list[_Fechado], i: int) -> tuple[float, float]:
    c = fechados[i]
    delta = c.fecha - fechados[i - 1].fecha
    if delta > 0:
        return delta, 0.0
    if delta < 0:
        return 0.0, -delta
    return 0.0, 0.0

def _ifr_de(media_g: float, media_p: float) -> float | None:
    if media_g <= 0.0 and media_p <= 0.0:
        return 50.0
    if media_p <= 0.0:
        return 100.0
    if media_g <= 0.0:
        return 0.0
    rs = media_g / media_p
    return 100.0 - 100.0 / (1.0 + rs)

def bloqueia_por_ifr(direcao: int, ifr: float | None,
                     sobrecompra: float = 70.0,
                     sobrevenda: float = 30.0) -> bool:
    if not direcao:
        return False
    if ifr is None:
        return True
    if direcao > 0:
        return ifr > sobrecompra
    return ifr < sobrevenda

__all__ = [
    "AgregadorIFR", "Candle", "PERIODO_PADRAO", "JANELA_FECHADOS",
    "bloqueia_por_ifr",
]
