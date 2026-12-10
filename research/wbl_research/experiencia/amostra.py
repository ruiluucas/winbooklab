from __future__ import annotations

from dataclasses import dataclass, field

@dataclass(slots=True)
class ResumoTick:

    n: int = 0
    compra: int = 0
    venda: int = 0
    indefinido: int = 0
    volume: float = 0.0

    def soma(self, lado: int, volume: float) -> None:
        self.n += 1
        if lado > 0:
            self.compra += 1
        elif lado < 0:
            self.venda += 1
        else:
            self.indefinido += 1
        self.volume += float(volume or 0.0)

    @property
    def razao(self) -> float | None:
        tot = self.compra + self.venda
        return (self.compra / tot) if tot else None

@dataclass(slots=True)
class CaminhoDoTrade:

    passo_ms: int
    ts: list[int] = field(default_factory=list)
    pontos: list[float] = field(default_factory=list)

    def regista(self, ms_desde_entrada: int, deslocamento: float) -> None:
        t = int(ms_desde_entrada)
        v = round(float(deslocamento), 1)
        if not self.ts:
            self.ts.append(t)
            self.pontos.append(v)
            return
        if (t - self.ts[-1]) >= self.passo_ms:
            self.ts.append(t)
            self.pontos.append(v)
        else:
            self.pontos[-1] = v

    def como_dict(self) -> dict:
        return {"passo_ms": self.passo_ms, "ts": self.ts, "pts": self.pontos}

@dataclass(slots=True)
class AmostraDeTrade:

    sessao_id: str
    ordem_na_sessao: int
    direcao: int
    entrada: float

    mae_pts: float = 0.0
    mfe_pts: float = 0.0

    ms_ate_mae: int | None = None
    ms_ate_mfe: int | None = None

    pts_final_mid: float = 0.0
    pontos_liquidos: float = 0.0
    motivo: str = ""

    mfe_antes_da_mae: bool | None = None
    n_snapshots: int = 0
    tem_caminho: bool = False

    agressao: dict | None = None
    estado_a9: dict | None = None

    truncado: bool = False

    def como_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}  # type: ignore[attr-defined]

class CapturaDeTrade:

    __slots__ = ("_dir", "_mid_entrada", "_ts_entrada_ms", "_mae", "_mfe",
                 "_ms_mae", "_ms_mfe", "_i_mae", "_i_mfe", "_i", "_mid",
                 "_caminho", "_fita", "_sessao_id", "_ordem", "_entrada",
                 "_truncado")

    def __init__(self, *, sessao_id: str, ordem: int, direcao: int,
                 entrada: float, mid_entrada: float, ts_entrada_ms: int,
                 passo_ms: int = 0):
        self._sessao_id = sessao_id
        self._ordem = ordem
        self._dir = direcao
        self._entrada = entrada
        self._mid_entrada = mid_entrada
        self._ts_entrada_ms = ts_entrada_ms

        self._mae = 0.0
        self._mfe = 0.0
        self._ms_mae = None
        self._ms_mfe = None
        self._i_mae = -1
        self._i_mfe = -1
        self._i = 0

        self._mid = mid_entrada
        self._caminho = CaminhoDoTrade(passo_ms=passo_ms) if passo_ms else None
        self._fita = ResumoTick()
        self._truncado = False

        self._anota(0, mid_entrada)

    def observa(self, mid: float, ts_ms: int) -> None:
        self._anota(ts_ms, mid)
        self._i += 1

    def _anota(self, ts_ms: int, mid: float) -> None:
        self._mid = float(mid)
        d = (self._mid - self._mid_entrada) * self._dir
        ms = max(0, int(ts_ms - self._ts_entrada_ms))
        if d < -self._mae:
            self._mae = -d
            self._ms_mae = ms
            self._i_mae = self._i
        if d > self._mfe:
            self._mfe = d
            self._ms_mfe = ms
            self._i_mfe = self._i
        if self._caminho is not None:
            self._caminho.regista(ms, d)

    def fecha(self, *, motivo: str, pontos_liquidos: float,
              preco_saida: float | None = None,
              estado_a9: dict | None = None,
              agressao: dict | None = None) -> AmostraDeTrade:
        antes = None
        if self._mfe > 0 and self._mae > 0:
            antes = self._i_mfe <= self._i_mae

        pts_final = (self._mid - self._mid_entrada) * self._dir
        if preco_saida is not None:
            pts_final = (preco_saida - self._mid_entrada) * self._dir

        return AmostraDeTrade(
            sessao_id=self._sessao_id, ordem_na_sessao=self._ordem,
            direcao=self._dir, entrada=self._mid_entrada,
            mae_pts=round(self._mae, 1), mfe_pts=round(self._mfe, 1),
            ms_ate_mae=self._ms_mae, ms_ate_mfe=self._ms_mfe,
            pts_final_mid=round(pts_final, 1),
            pontos_liquidos=round(pontos_liquidos, 1), motivo=motivo,
            mfe_antes_da_mae=antes, n_snapshots=self._i + 1,
            tem_caminho=self._caminho is not None,
            agressao=agressao, estado_a9=estado_a9,
            truncado=self._truncado,
        )

    @property
    def caminho(self) -> CaminhoDoTrade | None:
        return self._caminho

    @property
    def fita(self) -> ResumoTick:
        return self._fita

__all__ = ["ResumoTick", "CaminhoDoTrade", "AmostraDeTrade", "CapturaDeTrade"]
