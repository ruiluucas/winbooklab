"""P&L realizado do dia, somado dos deals da corretora.

POR QUE (02/12/2026 — lacuna declarada do guardião)
    O limite diário só considerava o P&L ABERTO (`positions_get.profit`).
    Um dia que fechou -400 e reabriu +50 aparecia como +50: o kill switch
    desligaria tarde ou nunca.

    O `history_deals_get` já estava exposto na ponte e ligado no adapter —
    faltava somar. Este módulo faz a soma e, principalmente, define a JANELA.

A JANELA É O PROBLEMA
    "Hoje" é ambíguo. O MT5 conta o dia pelo fuso do SERVIDOR, que nem sempre
    é o do operador. Usar meia-noite local com um servidor em outro fuso soma
    deals de ontem (ou perde os de hoje) — e o erro é silencioso: o número
    parece plausível.

    Estratégia, em ordem de preferência:
      1. `inicio_do_dia_servidor` — se quem chamou tem o fuso. É o correto.
      2. Meia-noite no fuso LOCAL — aproximação, MARCADA como aproximada.
         O retrato carrega `dia_confiavel=False` e o operador vê.

    MEDIDO 03/12/2026: nesta conta `agora_servidor` coincide com o relógio
    local (mesmo fuso). Isso justifica o fallback, não o transforma em regra.

O QUE NÃO ENTRA
    `entry` 0 é ENTRADA; `entry` 1 é SAÍDA. O realizado de uma operação
    aparece na SAÍDA (`profit`), não na entrada. Somar as duas dobra o
    número com sinal oposto — noutras palavras, zera o P&L.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class Realizado:
    """Resultado dos deals fechados na janela. Em R$ (o `profit` do MT5)."""

    total: float
    n_deals: int
    inicio: float
    fim: float
    dia_confiavel: bool
    motivo: str = ""

    def como_dict(self) -> dict:
        return {"total": self.total, "n_deals": self.n_deals,
                "inicio": self.inicio, "fim": self.fim,
                "dia_confiavel": self.dia_confiavel, "motivo": self.motivo}


#: `DEAL_ENTRY_OUT` e `DEAL_ENTRY_INOUT` fecham (ou fecham parcialmente).
#: `DEAL_ENTRY_IN` (0) abre e NÃO realiza nada.
_ENTRY_SAIDA = (1, 2)


def janela_do_dia(agora_epoch: float,
                  fuso_servidor: dt.tzinfo | None = None) -> tuple[float, float, bool]:
    """(inicio, fim, confiavel) para "o dia de hoje".

    `fuso_servidor` None -> usa o fuso local e devolve `confiavel=False`.
    A confiança é sobre a JANELA, não sobre os dados: o número pode estar
    certo por coincidência de fuso, e quem lê precisa saber disso.
    """
    agora = dt.datetime.fromtimestamp(agora_epoch,
                                      tz=fuso_servidor) if fuso_servidor \
        else dt.datetime.fromtimestamp(agora_epoch)
    inicio = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    return (inicio.timestamp(), agora_epoch + 1.0, fuso_servidor is not None)


def soma_realizado(deals, simbolo: str, magic: int,
                   agora_epoch: float,
                   fuso_servidor: dt.tzinfo | None = None) -> Realizado:
    """Soma o `profit` dos deals FECHADOS do nosso escopo, no dia.

    Filtros, e por que cada um existe:
      symbol == simbolo   -> outra perna de outro ativo não é nossa
      magic == magic      -> posição de outro robô não conta
      entry in (1, 2)     -> só SAÍDA realiza; somar entradas zera o número
      time na janela      -> o deal fechou hoje, não na semana passada

    Deal sem `time` válido é IGNORADO e o motivo sai em `motivo` — melhor um
    número menor e explicado que um número inflado por linha corrompida.
    """
    inicio, fim, confiavel = janela_do_dia(agora_epoch, fuso_servidor)
    total = 0.0
    n = 0
    ignorados = 0

    for d in deals or []:
        if not isinstance(d, dict):
            ignorados += 1
            continue
        if str(d.get("symbol") or "") != simbolo:
            continue
        try:
            if int(d.get("magic") or 0) != int(magic):
                continue
            entry = int(d.get("entry", -1))
            # O `time` é lido AQUI, antes de qualquer `continue` por valor:
            # deal do nosso escopo com `time` ausente é dado corrompido, e
            # precisa ser CONTADO como ignorado. Validar depois do filtro de
            # `entry` o deixava passar em silêncio quando `entry` também
            # faltava.
            #
            # `d.get("time") or 0.0` NÃO bastava: `float(None or 0.0)` dá 0.0
            # sem levantar, e o deal contava como "fora da janela" em vez de
            # "corrompido" — silêncio onde devia haver aviso.
            bruto_t = d.get("time")
            if bruto_t in (None, ""):
                ignorados += 1
                continue
            t = float(bruto_t)
        except (TypeError, ValueError):
            ignorados += 1
            continue
        if entry not in _ENTRY_SAIDA:
            continue
        if not (inicio <= t < fim):
            continue
        try:
            total += float(d.get("profit") or 0.0)
        except (TypeError, ValueError):
            ignorados += 1
            continue
        n += 1

    motivo = ""
    if not confiavel:
        motivo = ("janela do dia montada no fuso LOCAL; o servidor pode usar "
                  "outro e alguns deals podem ficar de fora")
    if ignorados:
        motivo = (motivo + " | " if motivo else "") + \
            f"{ignorados} deal(s) ignorado(s) por dado incompleto"

    return Realizado(total=round(total, 2), n_deals=n, inicio=inicio,
                     fim=fim, dia_confiavel=confiavel, motivo=motivo)


def perdas_consecutivas(deals, simbolo: str, magic: int,
                        agora_epoch: float,
                        fuso_servidor: dt.tzinfo | None = None) -> int:
    """Quantas SAÍDAS negativas seguidas, do nosso escopo, no dia.

    POR QUE ISSO EXISTE (04/12/2026 — achado K4)
        `LimitesRisco.perdas_consecutivas_max` era lido pelo guardião e
        comparado com `RetratoRisco.perdas_consecutivas` — campo que NUNCA
        era escrito. O limite existia no papel e não podia disparar.

    POR QUE DERIVAR DOS DEALS, E NÃO CONTAR NO ENVIO DA ORDEM
        Contar "mandei a saída" anda a sequência antes de o broker responder:
        um fechamento REJEITADO viraria perda que não aconteceu. Os deals são
        o registro do que ocorreu, então a contagem só enxerga operação
        encerrada de verdade — que é a decisão do dono.

    A REGRA (decidida pelo dono, 04/12/2026)
        * `profit < 0`  -> incrementa
        * `profit == 0` -> INCREMENTA. Empate exato não é ganho: "pq teve os
          custos". Sem custo zero o resultado nunca é neutro, e fingir que
          zera daria ao sistema uma pausa que o dinheiro não autoriza.
        * `profit > 0`  -> zera a sequência.
        * `entry in (1, 2)` (saída / inout) — abertura não realiza nada.

    ORDEM PELO TEMPO, NÃO PELA LISTA
        O MT5 pode devolver os deals fora de ordem; a sequência é cronológica.
        Deal com `time` inválido é IGNORADO (dado corrompido não vira nem
        ganho nem perda).

    SÓ O DIA
        Mesma janela de `soma_realizado`: a sequência não atravessa o
        fechamento do dia — reinício de sessão não herda a contagem de ontem.
    """
    inicio, fim, _ = janela_do_dia(agora_epoch, fuso_servidor)

    saidas = []
    for d in deals or []:
        if not isinstance(d, dict):
            continue
        if str(d.get("symbol") or "") != simbolo:
            continue
        try:
            if int(d.get("magic") or 0) != int(magic):
                continue
            entry = int(d.get("entry", -1))
            bruto_t = d.get("time")
            if bruto_t in (None, ""):
                continue
            t = float(bruto_t)
            profit = float(d.get("profit") or 0.0)
        except (TypeError, ValueError):
            continue
        if entry not in _ENTRY_SAIDA:
            continue
        if not (inicio <= t < fim):
            continue
        saidas.append((t, profit))

    saidas.sort(key=lambda x: x[0])

    seq = 0
    for _t, profit in saidas:
        if profit > 0:
            seq = 0
        else:
            seq += 1
    return seq
