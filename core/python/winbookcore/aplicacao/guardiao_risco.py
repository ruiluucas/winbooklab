from __future__ import annotations

import logging
import time

from ..dominio.realizado import perdas_consecutivas as conta_perdas_seguidas
from ..dominio.realizado import soma_realizado
from ..dominio.risco import (
    FONTE_CORRETORA,
    FONTE_INDISPONIVEL,
    LimitesRisco,
    RetratoRisco,
    deve_fechar_posicao,
    pode_operar,
)
from .emergencia import zerar

log = logging.getLogger("core.guardiao")

MAGIC_WINBOOKLAB = 20261118

class GuardiaoDeRisco:

    def __init__(self, executor, limites: LimitesRisco | None = None,
                 symbol: str = "WINZ26",
                 magic: int = MAGIC_WINBOOKLAB,
                 escopo: str = "nosso",
                 intervalo_s: float = 1.0,
                 relogio=None) -> None:
        self.executor = executor
        self.limites = limites or LimitesRisco()
        self.symbol = symbol
        self.magic = magic
        self.escopo = escopo
        self.intervalo_s = intervalo_s
        self._relogio = relogio or time.monotonic
        self._proxima = 0.0

        self.decisao: dict | None = None
        self.zeragem: dict | None = None
        self._posicoes_cache: list[dict] = []

    def talvez_avaliar(self, agora_s: float | None = None,
                       idade_dado_s: float | None = None,
                       perdas_consecutivas: int | None = None,
                       tem_indeterminada: bool = False) -> bool:
        agora = self._relogio() if agora_s is None else agora_s
        if agora < self._proxima:
            return False
        self._proxima = agora + self.intervalo_s
        self.avaliar(idade_dado_s=idade_dado_s,
                     perdas_consecutivas=perdas_consecutivas,
                     tem_indeterminada=tem_indeterminada)
        return True

    def avaliar(self, *, idade_dado_s: float | None = None,
                perdas_consecutivas: int | None = None,
                tem_indeterminada: bool = False) -> dict:
        consulta = getattr(self.executor, "posicoes", None)
        posicoes = None
        if callable(consulta):
            try:
                posicoes = consulta()
            except Exception as e:  # noqa: BLE001
                log.error("[risco] positions_get levantou: %s", e)
                posicoes = None

        if perdas_consecutivas is None:
            perdas_consecutivas = self._conta_perdas_do_dia()

        if posicoes is None:
            retrato = RetratoRisco(
                fonte=FONTE_INDISPONIVEL,
                idade_dado_s=idade_dado_s,
                perdas_consecutivas=perdas_consecutivas,
                tem_indeterminada=tem_indeterminada,
            )
            self._posicoes_cache = []
        else:
            self._posicoes_cache = [p for p in posicoes
                                    if isinstance(p, dict)]
            retrato = self._retrato_da_corretora(
                self._posicoes_cache, idade_dado_s=idade_dado_s,
                perdas_consecutivas=perdas_consecutivas,
                tem_indeterminada=tem_indeterminada)

        d = pode_operar(retrato, self.limites)
        self.decisao = {
            "permitido": d.permitido,
            "motivo": d.motivo,
            "regras": d.regras,
            "zerar": d.zerar,
            "fonte": retrato.fonte,
            "resultado_dia_pts": retrato.resultado_dia_pts,
            "exposicao": retrato.exposicao_contratos,
            "em": time.time(),
            "pnl_confiavel": retrato.fonte == FONTE_CORRETORA,
        }

        f = deve_fechar_posicao(retrato, self.limites)
        if d.zerar or (not f.permitido and f.zerar):
            self._emergencia(d.motivo if d.zerar else f.motivo)
        return self.decisao

    def _conta_perdas_do_dia(self) -> int:
        consulta = getattr(self.executor, "negocios", None)
        if not callable(consulta):
            return 0
        agora = time.time()
        try:
            deals = consulta(agora - 48 * 3600, agora + 3600)
        except Exception as e:  # noqa: BLE001
            log.error("[risco] deals para perdas seguidas falharam: %s", e)
            return 0
        if deals is None:
            return 0
        return conta_perdas_seguidas(deals, self.symbol, self.magic, agora)

    def _retrato_da_corretora(self, posicoes: list[dict], *,
                              idade_dado_s, perdas_consecutivas,
                              tem_indeterminada) -> RetratoRisco:
        nosso = [p for p in posicoes
                 if int(p.get("magic") or 0) == int(self.magic)
                 and str(p.get("symbol") or "") == self.symbol]
        volume = sum(float(p.get("volume") or 0.0) for p in nosso)
        aberto = sum(float(p.get("profit") or 0.0) for p in nosso)

        realizado = None
        dia_confiavel = False
        motivo_dia = ""
        consulta_neg = getattr(self.executor, "negocios", None)
        if callable(consulta_neg):
            agora = time.time()
            try:
                deals = consulta_neg(agora - 48 * 3600, agora + 3600)
            except Exception as e:  # noqa: BLE001
                log.error("[risco] history_deals_get falhou: %s", e)
                deals = None
            if deals is not None:
                r = soma_realizado(deals, self.symbol, self.magic, agora)
                realizado = r.total
                dia_confiavel = r.dia_confiavel
                motivo_dia = r.motivo
                if perdas_consecutivas is None:
                    perdas_consecutivas = conta_perdas_seguidas(
                        deals, self.symbol, self.magic, agora)

        if realizado is None:
            return RetratoRisco(
                fonte=FONTE_INDISPONIVEL,
                resultado_dia_pts=None,
                resultado_posicao_pts=aberto if nosso else None,
                exposicao_contratos=volume,
                perdas_consecutivas=perdas_consecutivas,
                idade_dado_s=idade_dado_s,
                tem_indeterminada=tem_indeterminada,
                extras={"motivo": "deals indisponiveis: limite diario "
                                  "nao pode ser avaliado"},
            )

        return RetratoRisco(
            resultado_dia_pts=realizado + aberto,
            resultado_posicao_pts=aberto if nosso else None,
            exposicao_contratos=volume,
            perdas_consecutivas=perdas_consecutivas,
            idade_dado_s=idade_dado_s,
            fonte=FONTE_CORRETORA,
            tem_indeterminada=tem_indeterminada,
            extras={
                "realizado_dia": realizado,
                "aberto": aberto,
                "dia_confiavel": dia_confiavel,
                "motivo_janela": motivo_dia,
            },
        )

    def _emergencia(self, motivo: str) -> None:
        consulta = getattr(self.executor, "posicoes", None)

        def enviar(req):
            return self.executor.enviar_dict(req)

        def consultar():
            if not callable(consulta):
                return None
            try:
                return consulta()
            except Exception:  # noqa: BLE001
                return None

        log.error("[risco] EMERGENCIA: %s", motivo)
        res = zerar(self._posicoes_cache, enviar, consultar,
                    magic=self.magic, symbol=self.symbol, escopo=self.escopo)
        self.zeragem = {**res.como_dict(), "motivo_acionamento": motivo}
        if not res.seguro:
            log.error("[risco] zeragem NAO confirmada — emergencia segue ativa")
