"""Zeramento de emergência: fecha, CONFERE e não declara segurança antes.

POR QUE ESTE MÓDULO É O MAIS DELICADO DO PROJETO (02/12/2026)
    Um kill switch que diz "zerado" quando a corretora ainda tem posição é
    pior que não existir: o operador desliga o alerta e a exposição segue
    viva, agora sem ninguém olhando.

    A regra aqui é uma só, e ela custa tempo e falha visível:

        uma posição só é considerada fechada quando `positions_get` NÃO a
        lista mais — não quando `order_send` respondeu 10009.

    `10009` (DONE) significa "o servidor aceitou a ordem", não "não há mais
    posição". Execução parcial devolve 10009 com volume menor; a posição
    remanescente continua aberta.

ESCOPO (decisão registrada)
    O padrão fecha APENAS posições do winbooklab: mesmo `magic` E mesmo
    símbolo. Fechar por símbolo atingiria outro robô ou operação manual;
    fechar a conta inteira, idem.

    `escopo="conta"` existe para emergência explícita do operador, nunca
    acionada por limite automático.

POR QUE NÃO REENVIA EM LOOP
    Se a corretora recusa a zeragem, insistir a 20 Hz vira martelada e pode
    gerar sequência de ordens que o broker bloqueia. O laço é limitado em
    tentativas, com espera entre elas, e termina declarando FALHA — nunca
    sucesso por exaustão.
"""
from __future__ import annotations

import logging
import time

log = logging.getLogger("core.emergencia")

#: TRADE_ACTION_DEAL — executar a mercado.
_ACAO_DEAL = 1
#: ORDER_TYPE_BUY / SELL.
_BUY, _SELL = 0, 1
#: Symbol trade mode: só fechamento permitido.
_CLOSEONLY = 1
#: Retcode de ordem aceita (não confirma ausência de posição).
_DONE = 10009


def _espelho(tipo_posicao: int) -> int:
    """Para FECHAR uma posição, a ordem vai no sentido contrário.

    Posição BUY (0) fecha com SELL (1) e vice-versa. Inverter isso dobra a
    exposição em vez de zerar — foi exatamente o achado #1 da auditoria, só
    que no caminho de emergência, onde o dano é maior.
    """
    return _SELL if tipo_posicao == _BUY else _BUY


class ResultadoZeragem:
    """O que aconteceu. `seguro=True` exige confirmação, nunca suposição."""

    def __init__(self) -> None:
        self.tentativas: int = 0
        self.fechadas: list[dict] = []
        self.resistiram: list[dict] = []      #posições que seguem abertas
        self.erros: list[str] = []
        #: `True` SÓ quando `positions_get` devolveu lista vazia no escopo.
        self.seguro: bool = False
        self.motivo: str = ""

    def como_dict(self) -> dict:
        return {
            "seguro": self.seguro,
            "motivo": self.motivo,
            "tentativas": self.tentativas,
            "fechadas": [p.get("ticket") for p in self.fechadas],
            "resistiram": [p.get("ticket") for p in self.resistiram],
            "erros": self.erros[-5:],
        }


def zerar(posicoes: list[dict], enviar, consultar, *,
          magic: int, symbol: str, escopo: str = "nosso",
          tentativas: int = 3, espera_s: float = 0.5,
          dorme=None) -> ResultadoZeragem:
    """Fecha as posições em escopo e CONFERE o resultado.

    `enviar(dict)` -> dict com `retcode` (o `order_send` do cliente).
    `consultar()`  -> lista de posições ABERTAS, ou `None` se não deu para
                      perguntar. `None` nunca é "zero".

    Devolve `ResultadoZeragem`. `seguro` só é `True` quando a consulta
    final, bem-sucedida, não achar nada em escopo.
    """
    r = ResultadoZeragem()
    dorme = dorme or time.sleep

    alvo = _em_escopo(posicoes, magic=magic, symbol=symbol, escopo=escopo)
    if not alvo:
        # Nada em escopo: NÃO é sucesso automático — ainda é preciso
        # confirmar, porque a lista pode ter vindo velha.
        abertas = consultar()
        if abertas is None:
            r.motivo = ("nada em escopo na lista inicial, mas a consulta "
                        "falhou — NAO e possivel declarar zerado")
            return r
        r.seguro = not _em_escopo(abertas, magic=magic, symbol=symbol,
                                  escopo=escopo)
        r.motivo = ("confirmado: sem exposicao em escopo" if r.seguro
                    else "lista inicial estava velha; ainda ha posicao")
        return r

    for tentativa in range(1, max(1, tentativas) + 1):
        r.tentativas = tentativa
        for p in alvo:
            req = _pedido_fechamento(p, symbol=symbol, magic=magic)
            if req is None:
                r.erros.append(
                    f"ticket {p.get('ticket')}: dados incompletos "
                    f"para montar o fechamento")
                continue
            try:
                resp = enviar(req) or {}
            except Exception as e:  # noqa: BLE001 — emergência não levanta
                r.erros.append(f"ticket {p.get('ticket')}: envio levantou {e}")
                continue
            rc = int(resp.get("retcode", -1) or -1)
            if rc == _DONE:
                # ACEITA não é FECHADA. Registra como enviada; a confirmação
                # vem da consulta abaixo, não deste retcode.
                r.fechadas.append(p)
            else:
                r.erros.append(
                    f"ticket {p.get('ticket')}: retcode {rc} "
                    f"({resp.get('comment', '')})")

        dorme(espera_s)

        abertas = consultar()
        if abertas is None:
            # NAO perguntar != zerado. Continua tentando, e o resultado
            # final dirá que não foi possível confirmar.
            r.erros.append("positions_get indisponivel apos a tentativa")
            continue

        restantes = _em_escopo(abertas, magic=magic, symbol=symbol,
                               escopo=escopo)
        if not restantes:
            r.seguro = True
            r.motivo = "confirmado por positions_get: sem exposicao em escopo"
            r.resistiram = []
            return r
        alvo = restantes               # pode ter sobrado parcial

    abertas = consultar()
    restantes = (abertas if abertas is not None
                 else (alvo if abertas is None else []))
    r.resistiram = _em_escopo(restantes or [], magic=magic, symbol=symbol,
                              escopo=escopo)
    r.seguro = False
    if abertas is None:
        r.motivo = ("NAO CONFIRMADO: corretora nao respondeu a consulta "
                    "final — permanece em EMERGENCIA")
    else:
        r.motivo = (f"NAO ZERADO: {len(r.resistiram)} posicao(oes) seguem "
                    f"abertas em escopo apos {r.tentativas} tentativa(s) — "
                    f"EMERGENCIA ATIVA")
    log.error("[emergencia] %s", r.motivo)
    return r


def _em_escopo(posicoes, *, magic: int, symbol: str, escopo: str) -> list[dict]:
    """Filtra o que o zeramento pode tocar.

    `nosso`   : mesmo magic E mesmo simbolo (padrao)
    `simbolo` : tudo no simbolo (inclui manual e outros robos)
    `conta`   : tudo (qualquer simbolo, qualquer magic)
    """
    out = []
    for p in posicoes or []:
        if not isinstance(p, dict):
            continue
        try:
            vol = float(p.get("volume") or 0.0)
        except (TypeError, ValueError):
            continue
        if vol <= 0:
            continue
        if escopo == "conta":
            out.append(p)
        elif escopo == "simbolo":
            if str(p.get("symbol") or "") == symbol:
                out.append(p)
        else:                                   # `nosso` (padrao)
            if (int(p.get("magic") or 0) == int(magic)
                    and str(p.get("symbol") or "") == symbol):
                out.append(p)
    return out


def _pedido_fechamento(p: dict, *, symbol: str, magic: int) -> dict | None:
    """Monta o TRADE_ACTION_DEAL de fechamento desta posição.

    Fecha pelo TICKET da posição (`position`), não pelo símbolo: fechar por
    símbolo seleciona qualquer posição e pode fechar a errada.

    Preço SEMPRE a mercado (o terminal preenche no book). Mandar `price` de
    um book velho faria a ordem ser rejeitada por desvio, ou pior, executar
    longe.
    """
    try:
        ticket = int(p.get("ticket") or 0)
        tipo = int(p.get("type"))
        volume = float(p.get("volume") or 0.0)
    except (TypeError, ValueError):
        return None
    if ticket <= 0 or volume <= 0 or tipo not in (_BUY, _SELL):
        return None
    if str(p.get("symbol") or symbol) != symbol:
        # Defesa em profundidade: `_em_escopo` já filtrou, mas montar ordem
        # de símbolo diferente do configurado nunca pode acontecer.
        return None

    # ─── PREÇO: nunca zero (03/12/2026 — achado K2) ────────────────────────
    #   Era `float(p.get("price_current") or 0.0)`. Quando `price_current`
    #   falta em `positions_get`, o payload saía com `price = 0.0`, e o MT5
    #   rejeita ordem de preço zero (`Invalid price`).
    #
    #   A saída é SEMPRE a mercado (o terminal preenche no book), então o
    #   número aqui só precisa ser plausível — mas plausível não é zero.
    #   Ordem: `price_current` > `price_open` > recusa.
    #
    #   RECUSAR, nunca inventar: mandar um preço tirado do nada executa longe,
    #   o que é pior que não fechar. O chamador registra "dados incompletos".
    def _preco_valido(*chaves) -> float | None:
        for chave in chaves:
            try:
                v = float(p.get(chave) or 0.0)
            except (TypeError, ValueError):
                continue
            if v > 0:
                return v
        return None

    preco = _preco_valido("price_current", "price_open")
    if preco is None:
        return None

    return {
        "action": _ACAO_DEAL,
        "symbol": symbol,
        "volume": volume,
        "type": _espelho(tipo),
        "position": ticket,        # fecha ESTA posicao
        "price": preco,
        "deviation": 20,           # tolerado ao fechar: sair importa mais
        "magic": int(magic),
        "type_filling": 2,         # ORDER_FILLING_IOC
        "type_time": 0,            # GTC
        "comment": "a9-emerg",
    }
