from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime

from ..dominio_compat import LADO_ASK, LADO_BID
from .replay import EventoBook, EventoTick

def _dsn() -> str:
    dsn = os.getenv("WBL_RESEARCH_DSN") or os.getenv("DATABASE_URL")
    if not dsn:
        raise RuntimeError(
            "sem DSN. Defina WBL_RESEARCH_DSN (ex.: "
            "postgresql://postgres:senha@127.0.0.1:5435/mercado)")
    return dsn

def listar_sessoes(dsn: str | None = None) -> list[str]:
    import psycopg
    with psycopg.connect(dsn or _dsn(), autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("SELECT DISTINCT date_trunc('day', ts)::date FROM book "
                    "ORDER BY 1")
        return [r[0].isoformat() for r in cur.fetchall()]

def carrega_sessao(sessao_id: str, dsn: str | None = None) -> dict:
    import psycopg
    d = dsn or _dsn()
    with psycopg.connect(d, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT ts, lado, preco, volume FROM book
            WHERE date_trunc('day', ts)::date = %s
            ORDER BY ts, lado DESC, nivel
        """, (sessao_id,))
        linhas = cur.fetchall()

        cur.execute("""
            SELECT ts, time_msc, bid, ask, last, volume, lado_inferido
            FROM tick WHERE date_trunc('day', ts)::date = %s
            ORDER BY time_msc, ts
        """, (sessao_id,))
        ticks = cur.fetchall()

    if not linhas:
        raise RuntimeError(f"sessão {sessao_id}: sem book")

    book: list[EventoBook] = []
    atual_ts = None
    niveis = []
    descartados = 0
    for ts, lado, preco, volume in linhas:
        if ts != atual_ts:
            if niveis:
                ev = _monta(ts=atual_ts, niveis=niveis)
                if ev is None:
                    descartados += 1
                else:
                    book.append(ev)
            atual_ts, niveis = ts, []
        niveis.append((int(lado), int(preco), int(volume)))
    if niveis:
        ev = _monta(ts=atual_ts, niveis=niveis)
        if ev is None:
            descartados += 1
        else:
            book.append(ev)

    ev_ticks = [
        EventoTick(ts=ts, time_msc=time_msc, bid=bid, ask=ask, last=last,
                   volume=volume if volume is not None else 0.0,
                   lado=lado if lado is not None else 0)
        for ts, time_msc, bid, ask, last, volume, lado in ticks
    ]

    sha = _hash_recorte(book, ev_ticks)
    return {"sessao_id": sessao_id, "book": book, "ticks": ev_ticks,
            "sha": sha, "snapshots_descartados": descartados}

def _monta(ts, niveis) -> EventoBook | None:
    bids = [p for l, p, v in niveis if l == LADO_BID]
    asks = [p for l, p, v in niveis if l == LADO_ASK]
    if not bids or not asks or max(bids) >= min(asks):
        return None
    return EventoBook(ts=ts, bid=float(max(bids)), ask=float(min(asks)),
                      ladder=tuple(niveis))

def _hash_recorte(book: list[EventoBook], ticks: list[EventoTick]) -> str:
    h = hashlib.sha256()
    h.update(f"book={len(book)};tick={len(ticks)}".encode())
    if book:
        h.update(f";b0={book[0].ts.isoformat()};bN={book[-1].ts.isoformat()}"
                 f";m0={book[0].mid};mN={book[-1].mid}".encode())
    if ticks:
        h.update(f";t0={ticks[0].time_msc};tN={ticks[-1].time_msc}".encode())
    return h.hexdigest()

def carrega_todas(dsn: str | None = None) -> dict:
    d = dsn or _dsn()
    saida = {}
    for sid in listar_sessoes(d):
        saida[sid] = carrega_sessao(sid, d)
    return saida

__all__ = ["listar_sessoes", "carrega_sessao", "carrega_todas"]
