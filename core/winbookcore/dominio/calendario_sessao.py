from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum

TZ_B3 = dt.timezone(dt.timedelta(hours=-3))

ABRE_PADRAO = dt.time(9, 0)
FECHA_PADRAO = dt.time(18, 25)

FERIADOS: dict[str, str] = {
    "2026-01-01": "Confraternização Universal",
    "2026-02-16": "Carnaval",
    "2026-02-17": "Carnaval",
    "2026-04-03": "Sexta-feira Santa",
    "2026-04-21": "Tiradentes",
    "2026-05-01": "Dia do Trabalho",
    "2026-06-04": "Corpus Christi",
    "2026-09-07": "Independência",
    "2026-10-12": "Nossa Senhora Aparecida",
    "2026-11-02": "Finados",
    "2026-11-20": "Consciência Negra",
    "2026-12-25": "Natal",
}

VERSAO_FERIADOS = 1

class Estado(Enum):

    PRE_ABERTURA = "pre_abertura"
    ABERTA = "aberta"
    INTERRUPCAO = "interrupcao"
    LEILAO = "leilao"
    POS_FECHAMENTO = "pos_fechamento"
    FERIADO = "feriado"
    FIM_DE_SEMANA = "fim_de_semana"
    DESCONHECIDA = "desconhecida"

    @property
    def grava(self) -> bool:
        return self in (Estado.ABERTA, Estado.INTERRUPCAO, Estado.LEILAO)

@dataclass(frozen=True)
class Janela:

    data: dt.date
    abre: dt.time
    fecha: dt.time
    estado: Estado
    motivo: str = ""
    fonte: str = "tabela"
    interrupcoes: tuple[tuple[dt.time, dt.time], ...] = field(default_factory=tuple)

    def inicio(self) -> dt.datetime:
        return dt.datetime.combine(self.data, self.abre, tzinfo=TZ_B3)

    def fim(self) -> dt.datetime:
        return dt.datetime.combine(self.data, self.fecha, tzinfo=TZ_B3)

    def contem(self, quando: dt.datetime) -> bool:
        if not self.estado.grava:
            return False
        local = quando.astimezone(TZ_B3)
        if local.date() != self.data:
            return False
        hora = local.time()
        if not (self.abre <= hora <= self.fecha):
            return False
        return not any(ini <= hora <= fim for ini, fim in self.interrupcoes)

def feriado_de(data: dt.date) -> str | None:
    return FERIADOS.get(data.isoformat())

def sessao_do_dia(
    data: dt.date,
    *,
    agora: dt.datetime | None = None,
    abre_ponte: dt.time | None = None,
    fecha_ponte: dt.time | None = None,
) -> Janela:
    abre = abre_ponte or ABRE_PADRAO
    fecha = fecha_ponte or FECHA_PADRAO
    fonte = "ponte" if (abre_ponte and fecha_ponte) else "tabela"

    if data.weekday() >= 5:
        return Janela(data, abre, fecha, Estado.FIM_DE_SEMANA,
                      motivo="fim de semana", fonte=fonte)

    nome = feriado_de(data)
    if nome is not None:
        return Janela(data, abre, fecha, Estado.FERIADO,
                      motivo=nome, fonte=fonte)

    if fonte == "tabela" and VERSAO_FERIADOS == 0:
        return Janela(data, abre, fecha, Estado.DESCONHECIDA,
                      motivo="tabela de feriados não verificada", fonte=fonte)

    if agora is None:
        agora = dt.datetime.now(tz=TZ_B3)
    local = agora.astimezone(TZ_B3)
    if local.date() != data:
        return Janela(data, abre, fecha, Estado.DESCONHECIDA,
                      motivo="data diferente da consulta", fonte=fonte)

    hora = local.time()
    if hora < abre:
        estado = Estado.PRE_ABERTURA
        motivo = f"abre às {abre.strftime('%H:%M')}"
    elif hora > fecha:
        estado = Estado.POS_FECHAMENTO
        motivo = f"fechou às {fecha.strftime('%H:%M')}"
    else:
        estado = Estado.ABERTA
        motivo = ""

    return Janela(data, abre, fecha, estado, motivo=motivo, fonte=fonte)

def deve_gravar(
    quando: dt.datetime,
    *,
    abre_ponte: dt.time | None = None,
    fecha_ponte: dt.time | None = None,
) -> tuple[bool, str]:
    local = quando.astimezone(TZ_B3)
    j = sessao_do_dia(local.date(), agora=quando,
                      abre_ponte=abre_ponte, fecha_ponte=fecha_ponte)
    if j.contem(quando):
        return True, f"{j.estado.value} em {local.isoformat()}"
    mot = j.motivo or j.estado.value
    return False, f"descartado ({j.estado.value}): {mot}"

__all__ = [
    "ABRE_PADRAO", "FECHA_PADRAO", "FERIADOS", "TZ_B3", "VERSAO_FERIADOS",
    "Estado", "Janela", "deve_gravar", "feriado_de", "sessao_do_dia",
]
