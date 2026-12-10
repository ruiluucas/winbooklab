from __future__ import annotations

from dataclasses import dataclass, field, replace

from winbookcore.dominio.parametros import (
    CORRETAGEM_PTS,
    EMOL_PTS,
    SLIPPAGE_PTS,
    SPREAD_PTS,
)

@dataclass(frozen=True)
class PerfilDeExecucao:

    latencia_ms: int = 50
    fracao_disponivel: float = 0.25
    custo_lado_pts: float = field(
        default_factory=lambda: (EMOL_PTS + CORRETAGEM_PTS) / 2)
    slippage_pts: float = field(
        default_factory=lambda: SLIPPAGE_PTS / 2)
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
    motivo: str

    @property
    def cheia(self) -> bool:
        return self.qtd_executada == self.qtd_pedida

class LivroParaExecucao:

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
    if direcao == 0 or qtd <= 0:
        return Execucao(qtd, 0, None, "sem_liquidez")

    niveis = livro.niveis(1 if direcao > 0 else 2)
    if not niveis:
        return Execucao(qtd, 0, None, "sem_liquidez")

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
    preco_medio += direcao * perfil.slippage_pts * perfil.estresse

    motivo = "cheia" if executado >= qtd else "parcial"
    return Execucao(qtd, executado, preco_medio, motivo)

def custo_por_contrato(perfil: PerfilDeExecucao) -> float:
    return 2.0 * perfil.custo_lado_pts * perfil.estresse

__all__ = ["PerfilDeExecucao", "Execucao", "LivroParaExecucao",
           "executa_mercado", "custo_por_contrato"]
