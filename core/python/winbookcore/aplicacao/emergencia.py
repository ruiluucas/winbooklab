from __future__ import annotations

import logging
import time

log = logging.getLogger("core.emergencia")

_ACAO_DEAL = 1
_BUY, _SELL = 0, 1
_CLOSEONLY = 1
_DONE = 10009

def _espelho(tipo_posicao: int) -> int:
    return _SELL if tipo_posicao == _BUY else _BUY

class ResultadoZeragem:

    def __init__(self) -> None:
        self.tentativas: int = 0
        self.fechadas: list[dict] = []
        self.resistiram: list[dict] = []
        self.erros: list[str] = []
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
    r = ResultadoZeragem()
    dorme = dorme or time.sleep

    alvo = _em_escopo(posicoes, magic=magic, symbol=symbol, escopo=escopo)
    if not alvo:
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
                r.fechadas.append(p)
            else:
                r.erros.append(
                    f"ticket {p.get('ticket')}: retcode {rc} "
                    f"({resp.get('comment', '')})")

        dorme(espera_s)

        abertas = consultar()
        if abertas is None:
            r.erros.append("positions_get indisponivel apos a tentativa")
            continue

        restantes = _em_escopo(abertas, magic=magic, symbol=symbol,
                               escopo=escopo)
        if not restantes:
            r.seguro = True
            r.motivo = "confirmado por positions_get: sem exposicao em escopo"
            r.resistiram = []
            return r
        alvo = restantes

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
        else:
            if (int(p.get("magic") or 0) == int(magic)
                    and str(p.get("symbol") or "") == symbol):
                out.append(p)
    return out

def _pedido_fechamento(p: dict, *, symbol: str, magic: int) -> dict | None:
    try:
        ticket = int(p.get("ticket") or 0)
        tipo = int(p.get("type"))
        volume = float(p.get("volume") or 0.0)
    except (TypeError, ValueError):
        return None
    if ticket <= 0 or volume <= 0 or tipo not in (_BUY, _SELL):
        return None
    if str(p.get("symbol") or symbol) != symbol:
        return None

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
        "position": ticket,
        "price": preco,
        "deviation": 20,
        "magic": int(magic),
        "type_filling": 2,
        "type_time": 0,
        "comment": "a9-emerg",
    }
