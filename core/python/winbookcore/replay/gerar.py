"""Gera um replay de um dia a partir do banco.

Fluxo: `book` (ladder por snapshot, ~100 ms) + `trade` -> `.wbr`.

O QUE O BANCO TEM E O REPLAY PRECISA
    `book` guarda o ladder completo por snapshot: (ts, symbol, lado, nivel,
    preco, volume). Um dia de 08/12 tem 4.628.880 linhas. O replay NÃO é
    isso — é uma linha do tempo de ~1 snapshot/s, o suficiente para o
    bookmap desenhar a coluna. Reduzir de 4,6M para ~23k snapshots é a
    diferença entre 56 MB no banco e 1,5 MB no arquivo.

DECIMAIS
    `book.preco` é double (166500.0). O formato grava int em pontos × 10,
    mesma convenção do WebSocket (`Nivel.preco`), então o app recebe o
    mesmo tipo nos dois caminhos.

USO
    python -m winbookcore.replay.gerar --dia 2026-12-08 --saida app/data/replay/20261208.wbr
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

from .formato import PontoPerfil, Replay, Snapshot, Trade

# Um snapshot por segundo é o que o bookmap desenha; 100 ms encheria o
# arquivo sem ganho visual e multiplicaria a memória do app por 10.
INTERVALO_S = 1.0

MAX_NIVEIS = 10


def _dsn() -> str:
    dsn = os.environ.get("DSN")
    if dsn:
        return dsn
    senha = os.environ.get("DB_PASSWORD", "")
    porta = os.environ.get("WBL_DB_PORT", "5435")
    return (f"host=127.0.0.1 port={porta} dbname=mercado "
            f"user=postgres password={senha}")


def _decimos(preco: float) -> int:
    """Pontos × 10, como no contrato do WebSocket."""
    return int(round(float(preco) * 10))


def carregar(dia: str, dsn: str | None = None,
             intervalo_s: float = INTERVALO_S,
             symbol: str | None = None) -> Replay:
    """Lê o banco e monta o Replay do dia (YYYY-MM-DD)."""
    import psycopg

    dsn = dsn or _dsn()
    inicio = dt.datetime.strptime(dia, "%Y-%m-%d").replace(
        hour=9, minute=0, tzinfo=dt.timezone(dt.timedelta(hours=-3)))
    fim = inicio + dt.timedelta(hours=7, minutes=30)

    replay = Replay()

    with psycopg.connect(dsn) as conn:
        cur = conn.cursor()

        filtro_sym = " AND symbol = %s" if symbol else ""
        params_sym = (symbol,) if symbol else ()

        # ---- book reduzido: o último snapshot de cada janela de INTERVALO_S
        # date_bin + uma marca por (janela, symbol) e depois TODAS as linhas
        # daquele ts. O row_number tem de particionar pela chave do snapshot
        # (ts, symbol), não pela janela — senão só uma célula do ladder sobra.
        cur.execute(f"""
            WITH base AS (
                SELECT ts, symbol, lado, nivel, preco, volume,
                       date_bin(make_interval(secs => %s), ts,
                                '2026-01-01 00:00:00+00') AS janela
                FROM book
                WHERE ts >= %s AND ts < %s{filtro_sym}
            ),
            marca AS (
                SELECT DISTINCT ON (janela, symbol) ts, symbol
                FROM base
                ORDER BY janela, symbol, ts DESC
            )
            SELECT b.ts, b.symbol, b.lado, b.nivel, b.preco, b.volume
            FROM base b
            JOIN marca m ON m.ts = b.ts AND m.symbol = b.symbol
            ORDER BY b.ts, b.lado, b.nivel
        """, (intervalo_s, inicio, fim, *params_sym))

        # ATENÇÃO: o nível não é 0..9 para os dois lados. Medido no banco
        # (08/12): bid = nível 0..9, ask = nível 10..19. Filtrar `nivel >= 10`
        # jogaria TODOS os asks fora e o mid sairia NaN.
        atuais: dict[tuple, Snapshot] = {}
        ordem: list[tuple] = []
        por_lado: dict[tuple, dict[int, int]] = {}
        for ts, sym, lado, nivel, preco, volume in cur:
            chave = (ts, sym)
            if chave not in atuais:
                atuais[chave] = Snapshot(ts=ts.timestamp(), mid=float("nan"),
                                         compra=0.0, venda=0.0, celulas=[])
                ordem.append(chave)
                por_lado[chave] = {}
            contagem = por_lado[chave].get(int(lado), 0)
            if contagem >= MAX_NIVEIS:
                continue
            sn = atuais[chave]
            sn.celulas.append((int(lado), _decimos(preco), int(round(volume))))
            por_lado[chave][int(lado)] = contagem + 1
            if int(lado) == 2:
                sn.compra += float(volume)
            else:
                sn.venda += float(volume)

        replay.snapshots = [atuais[k] for k in ordem]

        # ---- trade do dia
        cur.execute(f"""
            SELECT aberto_em, fechado_em, direcao, entrada, saida,
                   bruto, liq, motivo, duracao_s, id
            FROM trade
            WHERE aberto_em >= %s AND aberto_em < %s
            ORDER BY aberto_em
        """, (inicio, fim))

        for (abre, fecha, direcao, entrada, saida, bruto, liq,
             motivo, dur, tid) in cur:
            replay.trades.append(Trade(
                entrada=_decimos(entrada),
                saida=_decimos(saida) if saida is not None else 0,
                direcao=int(direcao),
                pnl=_decimos(liq) if liq is not None else 0,
                risco=0,
                abre=int(abre.timestamp()),
                fecha=int(fecha.timestamp()) if fecha else 0,
                dur=int(dur or 0),
                ordem=int(tid),
                motivo=(motivo or "")[:24],
            ))

    _preencher_mid(replay)
    return replay


def _preencher_mid(replay: Replay) -> None:
    """mid = (melhor bid + melhor ask) / 2, em pontos (não décimos)."""
    for sn in replay.snapshots:
        if not sn.celulas:
            continue
        bids = [c for c in sn.celulas if c[0] == 2]
        asks = [c for c in sn.celulas if c[0] == 1]
        if not bids or not asks:
            continue
        melhor_bid = max(b[1] for b in bids)
        melhor_ask = min(a[1] for a in asks)
        sn.mid = (melhor_bid + melhor_ask) / 20.0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gera .wbr a partir do banco.")
    ap.add_argument("--dia", required=True, help="YYYY-MM-DD")
    ap.add_argument("--saida", help="arquivo .wbr (default: <dia>.wbr no cwd)")
    ap.add_argument("--symbol", default=None)
    ap.add_argument("--intervalo", type=float, default=INTERVALO_S)
    args = ap.parse_args(argv)

    from .wbr import escrever

    replay = carregar(args.dia, intervalo_s=args.intervalo, symbol=args.symbol)
    if not replay.snapshots:
        print(f"sem book para {args.dia}", file=sys.stderr)
        return 1

    saida = args.saida or f"{args.dia.replace('-', '')}.wbr"
    tamanho = escrever(replay, saida)

    pmin, pmax = replay.faixa_preco
    ts0, ts1 = replay.faixa_ts
    print(f"{saida}: {tamanho/1024:.0f} KB")
    print(f"  {len(replay.snapshots)} snapshots, {replay.n_celulas} celulas, "
          f"{len(replay.trades)} trades")
    print(f"  preco {pmin/10:.0f}-{pmax/10:.0f} | "
          f"{dt.datetime.fromtimestamp(ts0):%H:%M} - "
          f"{dt.datetime.fromtimestamp(ts1):%H:%M}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
