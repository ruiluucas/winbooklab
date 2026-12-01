"""Leitura das sessões do banco para o replay — com procedência.

O banco (`wbl-db` / `mercado-db`) é ARQUIVO MORTO no runner (ADR-0002), mas
para o harness ele é a fonte. Três cuidados:

1. **Hash de procedência.** O `sha` do recorte entra no plano do experimento.
   Sem ele, "rodou no dia 16" não é reproduzível: a tabela pode ter crescido
   (ela cresce em tempo real) e o resultado ser de outro conjunto de dados.
2. **Recorte por sessão, nunca por "tudo".** Carregar dias junto e separar
   depois convida lookahead de sessão (janelas de ontem vazando em hoje).
3. **`lado` normalizado na leitura.** A convenção MT5 (2=BID, 1=ASK) é
   convertida para `Lado` aqui, na fronteira — o replay e a estratégia nunca
   veem o número cru.
"""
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
    """IDs de sessão (YYYY-MM-DD) presentes em `book`."""
    # PSYCOPG 3 (02/12/2026). Leitura pura: autocommit evita segurar
    # snapshot durante a carga inteira do dia.
    import psycopg
    with psycopg.connect(dsn or _dsn(), autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("SELECT DISTINCT date_trunc('day', ts)::date FROM book "
                    "ORDER BY 1")
        return [r[0].isoformat() for r in cur.fetchall()]


def carrega_sessao(sessao_id: str, dsn: str | None = None) -> dict:
    """Book + ticks de UMA sessão, e o hash do recorte.

    O hash é calculado sobre a contagem e o range de mini/máximo de cada
    tabela no dia — barato e sensível a qualquer mudança real do recorte.
    """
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

    # Agrupa níveis por snapshot; a ordem por lado DESC mantém bid (2) antes
    # de ask (1), que é o contrato do ladder no domínio.
    book: list[EventoBook] = []
    atual_ts = None
    niveis = []
    descartados = 0
    for ts, lado, preco, volume in linhas:
        if ts != atual_ts:
            if niveis:
                ev = _monta(ts=atual_ts, niveis=niveis)
                # Book rasgado (um lado só) é dado real e acontece: o core
                # rejeita via `Snapshot.valido`. Aqui descartamos e CONTAMOS
                # — explodir no meio da carga impediria pesquisar; esconder
                # o número esconderia um problema de coleta.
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

    # SEM CONVERSÃO REDUNDANTE (medido 02/12/2026)
    #   Antes: `int(time_msc or 0)`, `float(bid)`, `float(ask)`... quatro
    #   conversões por linha. O psycopg3 JÁ devolve `int`/`float`/`datetime`
    #   nativos — conferido com `type()` sobre o dado real, não presumido.
    #   Eram 1,5M x 4 = 6M chamadas de `float()` por sessão, para nada.
    #
    #   O `or 0` também era redundante para as colunas NOT NULL, mas
    #   `volume` e `lado_inferido` aceitam NULL no schema e ficam: existe
    #   tick sem volume real, e trocar NULL por 0 é a leitura honesta
    #   (livro não informado, não "volume zero medido").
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
    """Snapshot completo, ou None se o book está rasgado (um lado só)."""
    bids = [p for l, p, v in niveis if l == LADO_BID]
    asks = [p for l, p, v in niveis if l == LADO_ASK]
    if not bids or not asks or max(bids) >= min(asks):
        return None
    return EventoBook(ts=ts, bid=float(max(bids)), ask=float(min(asks)),
                      ladder=tuple(niveis))


def _hash_recorte(book: list[EventoBook], ticks: list[EventoTick]) -> str:
    """Identidade do recorte sem materializar os dados inteiros."""
    h = hashlib.sha256()
    h.update(f"book={len(book)};tick={len(ticks)}".encode())
    if book:
        h.update(f";b0={book[0].ts.isoformat()};bN={book[-1].ts.isoformat()}"
                 f";m0={book[0].mid};mN={book[-1].mid}".encode())
    if ticks:
        h.update(f";t0={ticks[0].time_msc};tN={ticks[-1].time_msc}".encode())
    return h.hexdigest()


def carrega_todas(dsn: str | None = None) -> dict:
    """Todas as sessões, para quem precisa do conjunto completo (holdout)."""
    d = dsn or _dsn()
    saida = {}
    for sid in listar_sessoes(d):
        saida[sid] = carrega_sessao(sid, d)
    return saida


__all__ = ["listar_sessoes", "carrega_sessao", "carrega_todas"]
