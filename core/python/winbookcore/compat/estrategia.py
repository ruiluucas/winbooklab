"""`winbookcore.estrategia` — fachada para o A9 refatorado.

`MotorA9` agora é `SessaoA9` + delegação de ordem por `DecidirEntrada`.
Os nomes de atributo que os testes observam (`mids`, `mids_dia`, `pernadas`,
`alvo`, `posicao`, `trades`, `_relogio`, `_ticks`, `ultimo_erro`) continuam
existindo — por isso `SessaoA9` os mantém.
"""
from __future__ import annotations

from ..aplicacao.decidir_entrada import DecidirEntrada
from ..aplicacao.sessao import SessaoA9
from ..dominio.a9 import (  # noqa: F401 — reexportado por compat
    amplitude_percentual, arredonda_tick, decisao_entrada, pct, zigzag, zonas_de,
)
from ..dominio.parametros import (  # noqa: F401
    AGRESSAO_MIN, ALVO_PCT, CAMPO, CONFIRMACAO_REAL, CUSTO, FATOR_AGRESSAO,
    FILTRO_ZIG, JANELA_AGRESSAO, JAN_DIA, JAN_DIA_MAX, JAN_MEMORIA, PERNADAS_MIN,
    STOP_PCT, TICK,
)


class MotorA9(SessaoA9):
    """`SessaoA9` com o gancho de ordem `envia_ordem` que existia antes.

    O parâmetro `envia_ordem` continua aceito para não quebrar chamadores, mas
    a chamada passou a acontecer em `DecidirEntrada` (aplicação), não no
    domínio. `passo()` mantém o comportamento observável: em `real`, o
    callable é invocado na entrada e na saída.
    """

    def __init__(self, simbolo="WINZ26", modo="paper", envia_ordem=None,
                 relogio=None):
        super().__init__(simbolo, modo, relogio=relogio)
        self._envia_ordem = envia_ordem
        self._resultados_ordem: list[dict] = []

    def passo(self) -> dict | None:
        evento = super().passo()
        if evento is None or self.modo != "real" or self._envia_ordem is None:
            return evento
        etapa = evento["evento"]
        direcao = evento["direcao"]
        preco = evento["entrada"] if etapa == "entrada" else evento["saida"]
        try:
            r = self._envia_ordem(etapa, direcao, 1, preco)
            self._resultados_ordem.append({"etapa": etapa, "ok": True, "res": r})
        except Exception as e:  # noqa: BLE001 — ordem nunca derruba o sinal
            self.ultimo_erro = f"ordem {etapa}: {str(e)[:120]}"
            self._resultados_ordem.append({"etapa": etapa, "ok": False,
                                           "erro": str(e)[:200]})
        return evento


__all__ = [
    "MotorA9", "SessaoA9", "DecidirEntrada", "pct", "zigzag", "arredonda_tick",
    "zonas_de", "amplitude_percentual", "decisao_entrada", "TICK", "CAMPO",
    "ALVO_PCT", "STOP_PCT", "CUSTO", "FILTRO_ZIG", "PERNADAS_MIN",
    "AGRESSAO_MIN", "FATOR_AGRESSAO", "JANELA_AGRESSAO", "CONFIRMACAO_REAL",
    "JAN_MEMORIA", "JAN_DIA", "JAN_DIA_MAX",
]
