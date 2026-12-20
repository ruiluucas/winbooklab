from __future__ import annotations

"""Sanitizacao, custo B3/RLP e leitores compartilhados de `research/`.

REGRA CONGELADA (2026-12-20): este modulo e a unica fonte de custo e de
filtro para os scripts de diagnostico. Nao redefina custo em outro arquivo.

CUSTO (sem dupla contagem de spread):
  CUSTO_PASSIVO = 2.56 pts  -> round-trip com execucao passiva / BTG+RLP
                              (entrada e saida no preco do proprio lado, sem
                              cruzar o spread; so emolumentos + corretagem).
  CUSTO_ATIVO   = 7.56 pts  -> round-trip a mercado cruzando 1 tick (5.00 pts
                              de spread sobre o mid) + 2.56 de emol+corr.
  O spread NAO soma duas vezes: em retorno medido sobre o mid cru, o spread
  tem de ser pago (CUSTO_ATIVO); em retorno executavel (compra no ask, venda
  no bid) ele ja esta embutido e so o fixo (CUSTO_PASSIVO) e descontado.

FLAGS MT5/B3 (convencao do banco, confirmada em 20/12/2026):
  TICK_FLAG_LAST=8 | VOLUME=16 | BUY=32 | SELL=64.
  TICK_FLAG_BUY|TICK_FLAG_SELL (96) -> lado NEUTRO (0): nao entra no delta de
  agressao, mas o volume PERMANECE no Volume Profile.

SANITIZACAO (descartar antes de qualquer calculo):
  - ask < bid  (tick corrompido; ex.: 524 ticks em 10/12 as 09:02:56)
  - last <= 0
  - volume <= 0
  - flags BUY|SELL simultaneos -> lado 0 (nao descarta o tick)
  - lacuna de sessao > GAP_ALERTA_S (3.0 s) entre ticks consecutivos ->
    qualquer janela que cruzaria a lacuna e' invalidada.
"""
import datetime as dt
import os

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- custo congelado -------------------------------------------------------
CUSTO_PASSIVO = 2.56          # (emol 2.56 + corretagem 0.00) round-trip passivo
CUSTO_ATIVO = 5.00 + 2.56     # cruza 1 tick de spread (5.00) + emol+corr
C_EMOL = 2.56
C_CORR = 0.00

# --- flags MT5/B3 ----------------------------------------------------------
TICK_FLAG_LAST = 8
TICK_FLAG_VOLUME = 16
TICK_FLAG_BUY = 32
TICK_FLAG_SELL = 64
TICK_FLAG_BUY_SELL = TICK_FLAG_BUY | TICK_FLAG_SELL   # 96 -> lado neutro

# --- lacuna ----------------------------------------------------------------
GAP_ALERTA_S = 3.0

DIAS_PADRAO = ("2026-12-08", "2026-12-09", "2026-12-10",
               "2026-12-11", "2026-12-14")


def flags_para_lado(flags: int, last: float, bid: float, ask: float) -> int:
    """Mapeia flags MT5/B3 para lado de agressao (-1 venda, 0 neutro, +1 compra)."""
    f = int(flags or 0)
    if (f & TICK_FLAG_BUY) and (f & TICK_FLAG_SELL):
        return 0
    if f & TICK_FLAG_BUY:
        return 1
    if f & TICK_FLAG_SELL:
        return -1
    if bid <= 0 or ask <= 0 or bid >= ask:
        return 0
    if last >= ask:
        return 1
    if last <= bid:
        return -1
    return 0


def _dsn() -> str:
    from dotenv import dotenv_values
    env = dotenv_values(os.path.join(RAIZ, ".env"))
    s = env.get("DB_PASSWORD") or ""
    return (f"postgresql://postgres:{s}@127.0.0.1:5435/mercado" if s
            else "postgresql://postgres@127.0.0.1:5435/mercado")


def le_ticks(dia: str, sanitiza: bool = True) -> list[tuple]:
    """Ticks do dia, sanitizados, ordenados por ts.

    Retorna tuplas (ts_epoch, bid, ask, last, volume, lado).
    """
    import psycopg2
    cur = psycopg2.connect(_dsn()).cursor()
    cur.execute("""
        SELECT ts, bid, ask, last, volume, flags_tick
        FROM tick
        WHERE ts::date=%s AND volume > 0
        ORDER BY ts
    """, (dia,))
    out = []
    for ts, bid, ask, last, vol, flags in cur.fetchall():
        if sanitiza:
            if not bid or not ask or bid <= 0 or ask <= 0:
                continue
            if ask < bid:            # tick corrompido
                continue
            if last is None or last <= 0:
                continue
        lado = flags_para_lado(flags, last or 0.0, bid or 0.0, ask or 0.0)
        out.append((ts.timestamp(), float(bid), float(ask),
                    float(last or 0.0), float(vol), lado))
    return out


def le_book(dia: str) -> list[tuple]:
    """Snapshots do book do dia como (ts, ladder).

    `ladder` e' dict {lado: {nivel: (preco, volume)}} com lado 1=ASK, 2=BID.
    No banco, BID ocupa niveis 0..9 (preco decrescente) e ASK niveis 10..19
    (preco crescente) -- confirmado em 20/12/2026.
    """
    import psycopg2
    cur = psycopg2.connect(_dsn()).cursor()
    cur.execute("""
        SELECT ts, lado, nivel, preco, volume
        FROM book
        WHERE ts::date=%s
        ORDER BY ts, lado, nivel
    """, (dia,))
    snaps: dict[float, dict] = {}
    for ts, lado, nivel, preco, vol in cur.fetchall():
        t = ts.timestamp()
        lad = snaps.setdefault(t, {1: {}, 2: {}})
        lad[int(lado)][int(nivel)] = (float(preco), float(vol))
    return sorted(snaps.items())


def gaps(ts_list: list[float], limiar: float = GAP_ALERTA_S) -> list[tuple]:
    """Intervalos (t_ini, t_fim) onde ha lacuna > limiar entre ticks."""
    out = []
    for a, b in zip(ts_list, ts_list[1:]):
        if b - a > limiar:
            out.append((a, b))
    return out


def janela_valida(ts_ini: float, ts_fim: float, gaps_l: list[tuple]) -> bool:
    """True se a janela [ts_ini, ts_fim] nao cruza nenhuma lacuna."""
    for g0, g1 in gaps_l:
        if ts_ini <= g1 and ts_fim >= g0:
            return False
    return True


def sessao_dia(dia: str) -> tuple[float, float]:
    """Janela de sessao B3 do dia (09:00-18:25 America/Sao_Paulo)."""
    tz = dt.timezone(dt.timedelta(hours=-3))
    ini = dt.datetime.strptime(dia, "%Y-%m-%d").replace(
        hour=9, tzinfo=tz).timestamp()
    fim = dt.datetime.strptime(dia, "%Y-%m-%d").replace(
        hour=18, minute=25, tzinfo=tz).timestamp()
    return ini, fim
