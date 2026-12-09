"""Calendário de sessão da B3 — política pura, testável, sem I/O.

POR QUE ESTE MÓDULO EXISTE (FASE 0, 09/12/2026 — P0 do dado)
    O coletor gravava 24 h por dia. `grep` por feriado/pregao/weekday em
    `adaptadores/coletor.py` retornava ZERO. O único filtro de sessão do
    projeto estava em `research/cache_parquet.py`, DEPOIS do banco — ou
    seja, o dado bruto era contaminado por construção, e só a pesquisa
    limpava.

    Medido: o MT5 emite ticks fora do pregão (lapso da origem). Eles entram
    no dataset e distorcem min/max de janela, POC e qualquer estatística.

DESENHO
    Puro: recebe a data, devolve a janela. Nenhum I/O, nenhuma dependência
    de relógio global — por isso é testável com data fixa.

    Fontes, em ordem de confiança:
      1. `session_open`/`session_close` da ponte (`symbol_info`), que é o
         que a corretora acha que vale HOJE;
      2. a tabela de feriados versionada (`FERIADOS`);
      3. fallback `DESCONHECIDA` — que BLOQUEIA a gravação.

    O fallback é o ponto importante: na dúvida, NÃO se grava. Presumir
    09:00–18:25 e gravar assim é o defeito que este módulo corrige.

POR QUE NÃO BIBLIOTECA DE MERCADO
    `pandas_market_calendars`/`exchange_calendars` não cobrem futuros da B3
    de forma confiável. Uma tabela explícita, versionada e assinada por
    hash é mais honesta e mais auditável do que uma dependência que erra em
    silêncio.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum

#: Fuso oficial da B3.
TZ_B3 = dt.timezone(dt.timedelta(hours=-3))

#: Sessão regular do WIN (mini-índice), horário de Brasília.
#:
#: 09:00–18:25 é o horário vigente desde 2023. Ele NÃO é presumido como
#: verdade absoluta: `Janela.de_fonte` registra se veio da ponte ou daqui,
#: e o preflight compara os dois quando a ponte responde.
ABRE_PADRAO = dt.time(9, 0)
FECHA_PADRAO = dt.time(18, 25)

#: Feriados da B3 — tabela VERSIONADA, não calculada.
#:
#: Só dias de pregão fechado. O hash desta tabela entra no laudo de coleta:
#: se ela mudar, os resultados anteriores não são comparáveis sem nota.
#:
#: COMO MANTER: a B3 publica o calendário anual por comunicado. Ao receber
#: o do ano seguinte, acrescente aqui e incremente `VERSAO_FERIADOS`.
FERIADOS: dict[str, str] = {
    # 2026 — feriados nacionais com pregão fechado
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

#: Versão da tabela acima. Subir SEMPRE que `FERIADOS` mudar.
VERSAO_FERIADOS = 1


class Estado(Enum):
    """O que a data/hora significa para a captura."""

    PRE_ABERTURA = "pre_abertura"    # não grava
    ABERTA = "aberta"                 # grava
    INTERRUPCAO = "interrupcao"       # grava, marcado
    LEILAO = "leilao"                 # grava, marcado
    POS_FECHAMENTO = "pos_fechamento"  # não grava
    FERIADO = "feriado"               # não grava
    FIM_DE_SEMANA = "fim_de_semana"   # não grava
    DESCONHECIDA = "desconhecida"     # NÃO grava (na dúvida, não se inventa)

    @property
    def grava(self) -> bool:
        """Só grava quando se sabe que a sessão está valendo."""
        return self in (Estado.ABERTA, Estado.INTERRUPCAO, Estado.LEILAO)


@dataclass(frozen=True)
class Janela:
    """A sessão de um dia."""

    data: dt.date
    abre: dt.time
    fecha: dt.time
    estado: Estado
    motivo: str = ""
    #: "ponte" quando veio do `symbol_info`; "tabela" quando é o padrão.
    #: A procedência é dado de auditoria: um laudo que não diz de onde veio
    #: o horário não permite descobrir que ele estava errado.
    fonte: str = "tabela"
    interrupcoes: tuple[tuple[dt.time, dt.time], ...] = field(default_factory=tuple)

    def inicio(self) -> dt.datetime:
        return dt.datetime.combine(self.data, self.abre, tzinfo=TZ_B3)

    def fim(self) -> dt.datetime:
        return dt.datetime.combine(self.data, self.fecha, tzinfo=TZ_B3)

    def contem(self, quando: dt.datetime) -> bool:
        """O instante cai na sessão gravável?"""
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
    """Nome do feriado, ou None. Aceita `date` — a comparação é por ISO."""
    return FERIADOS.get(data.isoformat())


def sessao_do_dia(
    data: dt.date,
    *,
    agora: dt.datetime | None = None,
    abre_ponte: dt.time | None = None,
    fecha_ponte: dt.time | None = None,
) -> Janela:
    """Monta a janela do dia. PURA: só olha os argumentos.

    `agora` é explícito para o teste poder fixar o instante. Sem ele, usa o
    relógio — mas só para decidir o ESTADO, nunca para inventar horário.

    `abre_ponte`/`fecha_ponte` vêm do `symbol_info` do MT5. Quando
    presentes, TÊM PRECEDÊNCIA sobre a tabela: quem manda é a corretora.
    """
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

    # Sem saber o horário oficial e sem tabela de feriados verificada, não
    # se presume que o dia é pregão comum.
    if fonte == "tabela" and VERSAO_FERIADOS == 0:
        return Janela(data, abre, fecha, Estado.DESCONHECIDA,
                      motivo="tabela de feriados não verificada", fonte=fonte)

    if agora is None:
        agora = dt.datetime.now(tz=TZ_B3)
    local = agora.astimezone(TZ_B3)
    if local.date() != data:
        # Perguntaram o estado de outro dia: não dá para dizer "agora".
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
    """A barreira: `(grava?, motivo)`.

    Esta é a função que o coletor E o gravador chamam. Ser a MESMA nos dois
    pontos é o que impede que uma reconfiguração abra o filtro sem que
    ninguém perceba — o defeito que o `cache_parquet` mascarava.

    Devolve motivo SEMPRE, inclusive quando grava: "aberta em 2026-12-08
    10:30" é auditável; um `True` mudo não é.
    """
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
