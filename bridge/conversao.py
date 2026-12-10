"""Conversão dos retornos do MetaTrader5 para tipos JSON-serializáveis.

A API do MT5 devolve `numpy.recarray` (ticks/rates), `namedtuple` (positions,
deals) ou `None` com `last_error()` preenchido. Estes conversores normalizam
tudo em listas de dicts, descartando linha malformada em vez de perder o lote
inteiro — uma recarray com uma linha ruim não pode zerar a resposta.
"""
from __future__ import annotations

from .erros import plano, plano_erro

COPY_TICKS_ALL = -1
COPY_TICKS_INFO = 1
COPY_TICKS_TRADE = 2

_CAMPOS_TICK = ("time", "bid", "ask", "last", "volume", "time_msc", "flags",
                "volume_real")


def ticks(bruto) -> str:
    """numpy.recarray de ticks -> JSON de tuplas posicionais."""
    if bruto is None:
        return plano([])
    try:
        n = len(bruto)
    except TypeError:
        return plano([])
    if n == 0:
        return plano([])

    saida = []
    for t in bruto:
        try:
            saida.append((
                int(t["time"]),
                float(t["bid"]),
                float(t["ask"]),
                float(t["last"]),
                float(t["volume"]),
                int(t["time_msc"]),
                int(t["flags"]),
                float(t["volume_real"]),
            ))
        except (ValueError, KeyError, TypeError):
            continue
    return plano(saida)


def rates(bruto) -> str:
    """numpy.recarray de candles -> JSON. `real_volume` pode não existir."""
    if bruto is None:
        return plano([])

    tem_real = False
    dtype = getattr(bruto, "dtype", None)
    if dtype is not None and getattr(dtype, "names", None):
        tem_real = "real_volume" in dtype.names

    return plano([{
        "time": int(r["time"]),
        "open": float(r["open"]),
        "high": float(r["high"]),
        "low": float(r["low"]),
        "close": float(r["close"]),
        "tick_volume": int(r["tick_volume"]),
        "real_volume": int(r["real_volume"]) if tem_real else 0,
        "spread": int(r["spread"]),
    } for r in bruto])


def posicoes(bruto, erro: tuple[int, str] | None = None) -> str:
    if bruto is None:
        codigo, msg = erro or (0, "positions_get devolveu None")
        return plano_erro(f"{codigo}: {msg}")
    return plano([{
        "ticket": int(getattr(p, "ticket", 0) or 0),
        "symbol": str(getattr(p, "symbol", "") or ""),
        "type": int(getattr(p, "type", -1)),
        "volume": float(getattr(p, "volume", 0.0) or 0.0),
        "price_open": float(getattr(p, "price_open", 0.0) or 0.0),
        "price_current": float(getattr(p, "price_current", 0.0) or 0.0),
        "sl": float(getattr(p, "sl", 0.0) or 0.0),
        "tp": float(getattr(p, "tp", 0.0) or 0.0),
        "profit": float(getattr(p, "profit", 0.0) or 0.0),
        "time": int(getattr(p, "time", 0) or 0),
        "magic": int(getattr(p, "magic", 0) or 0),
        "comment": str(getattr(p, "comment", "") or ""),
    } for p in bruto])


def deals(bruto, erro: tuple[int, str] | None = None) -> str:
    if bruto is None:
        codigo, msg = erro or (0, "history_deals_get devolveu None")
        return plano_erro(f"{codigo}: {msg}")
    return plano([{
        "ticket": int(getattr(d, "ticket", 0) or 0),
        "order": int(getattr(d, "order", 0) or 0),
        "position_id": int(getattr(d, "position_id", 0) or 0),
        "symbol": str(getattr(d, "symbol", "") or ""),
        "type": int(getattr(d, "type", -1)),
        "entry": int(getattr(d, "entry", -1)),
        "volume": float(getattr(d, "volume", 0.0) or 0.0),
        "price": float(getattr(d, "price", 0.0) or 0.0),
        "profit": float(getattr(d, "profit", 0.0) or 0.0),
        "time": int(getattr(d, "time", 0) or 0),
        "magic": int(getattr(d, "magic", 0) or 0),
        "comment": str(getattr(d, "comment", "") or ""),
    } for d in bruto])


def ordem(resultado, erro: tuple[int, str] | None = None) -> str:
    if resultado is None:
        codigo, msg = erro or (-1, "order_send devolveu None")
        return plano({"retcode": int(codigo), "comment": f"None: {msg}"})
    return plano({
        "retcode": int(getattr(resultado, "retcode", -1)),
        "deal": int(getattr(resultado, "deal", 0) or 0),
        "order": int(getattr(resultado, "order", 0) or 0),
        "volume": float(getattr(resultado, "volume", 0.0) or 0.0),
        "price": float(getattr(resultado, "price", 0.0) or 0.0),
        "comment": str(getattr(resultado, "comment", "") or ""),
    })


def simbolo(info) -> str | None:
    if info is None:
        return None
    return plano({
        "name": str(info.name),
        "description": str(getattr(info, "description", "") or ""),
        "path": str(getattr(info, "path", "") or ""),
        "digits": int(info.digits),
        "point": float(info.point),
        "spread": int(info.spread),
        "trade_tick_size": float(getattr(info, "trade_tick_size", 0.0) or 0.0),
        "trade_tick_value": float(getattr(info, "trade_tick_value", 0.0) or 0.0),
        "volume_min": float(getattr(info, "volume_min", 0.0) or 0.0),
        "trade_contract_size": float(getattr(info, "trade_contract_size", 0.0) or 0.0),
        "session_deals": int(getattr(info, "session_deals", 0) or 0),
        "session_buy_orders": int(getattr(info, "session_buy_orders", 0) or 0),
        "session_sell_orders": int(getattr(info, "session_sell_orders", 0) or 0),
        "session_open": float(getattr(info, "session_open", 0.0) or 0.0),
        "session_close": float(getattr(info, "session_close", 0.0) or 0.0),
        "session_price_settlement": float(
            getattr(info, "session_price_settlement", 0.0) or 0.0),
        "session_price_limit_min": float(
            getattr(info, "session_price_limit_min", 0.0) or 0.0),
        "session_price_limit_max": float(
            getattr(info, "session_price_limit_max", 0.0) or 0.0),
        "session_volume": float(getattr(info, "session_volume", 0.0) or 0.0),
        "expiration_time": int(getattr(info, "expiration_time", 0) or 0),
    })


def tick(t) -> str | None:
    if t is None:
        return None
    return plano({
        "time": int(t.time),
        "bid": float(t.bid),
        "ask": float(t.ask),
        "last": float(t.last),
        "volume": float(t.volume),
        "time_msc": int(t.time_msc),
        "flags": int(t.flags),
        "volume_real": float(getattr(t, "volume_real", 0.0) or 0.0),
    })


def livro(bruto) -> str:
    """market_book_get -> lista de (tipo, preco, volume)."""
    if bruto is None:
        return plano([])
    saida = []
    for x in bruto:
        if isinstance(x, dict):
            tipo, preco, vol = x["type"], x["price"], x["volume"]
        else:
            tipo, preco, vol = x.type, x.price, x.volume
        saida.append((int(tipo), float(preco), float(vol)))
    return plano(saida)
