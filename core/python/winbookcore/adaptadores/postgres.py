from __future__ import annotations

from ..dominio.mercado import AgregadoSegundo, Snapshot, Tick

def _gravador_base():
    from ..banco import Gravador
    return Gravador

def _agregado_como_dict(a: AgregadoSegundo) -> dict:
    return {
        "ts": a.ts, "bid": a.bid, "ask": a.ask, "mid": a.mid,
        "nivel_bid": a.nivel_bid, "nivel_ask": a.nivel_ask,
        "vol_bid": a.vol_bid, "vol_ask": a.vol_ask, "n_snap": a.n_snap,
    }

class GravadorPostgres:

    def __init__(self, simbolo: str, dsn_url: str | None = None, gravador=None,
                 **kwargs):
        base = _gravador_base()
        self.simbolo = simbolo
        self._g = gravador or base(simbolo, dsn_url=dsn_url, **kwargs)

    def gravar_book(self, snap: Snapshot, symbol: str | None = None) -> None:
        self._g.empurra_book(_snapshot_como_gravador(snap), simbolo=symbol)

    def gravar_tick(self, tick: Tick) -> None:
        self._g.empurra_tick(_tick_como_gravador(tick))

    def gravar_agregado(self, agregado: AgregadoSegundo) -> None:
        self._g.empurra_agregado(_agregado_como_dict(agregado))

    def gravar_evento(self, evento: dict) -> None:
        self._g.empurra_decisao(evento)

    def iniciar(self) -> None:
        self._g.iniciar()

    def parar(self) -> None:
        self._g.parar()

    def estatisticas(self) -> dict:
        return self._g.stats()

def _snapshot_como_gravador(snap: Snapshot):
    return snap

class _TickParaGravador:

    __slots__ = ("ts", "sym", "time_msc", "bid", "ask", "last", "volume",
                 "lado", "t_recv_ns", "t_ponte_ns", "t_commit_ns",
                 "rtt_ponte_ns", "flags_tick")

    def __init__(self, t: Tick):
        self.ts = t.ts
        self.sym = t.symbol
        self.time_msc = t.time_msc
        self.bid = t.bid
        self.ask = t.ask
        self.last = t.last
        self.volume = t.volume
        self.lado = t.lado
        self.t_recv_ns = t.t_recv_ns
        self.t_ponte_ns = t.t_ponte_ns
        self.t_commit_ns = t.t_commit_ns
        self.rtt_ponte_ns = t.rtt_ponte_ns
        self.flags_tick = t.flags_tick

def _tick_como_gravador(tick: Tick):
    return _TickParaGravador(tick)

class LeitorPostgres:

    def __init__(self, dsn_url: str | None = None):
        self.dsn = dsn_url

    def mids_do_dia(self, symbol: str, limite: int = 200_000) -> list[float]:
        import os
        from ..banco import ler_mids_do_dia
        return ler_mids_do_dia(self.dsn or os.getenv("DATABASE_URL"), symbol, limite)

class CoberturaPostgres:

    def __init__(self, dsn_url: str | None = None):
        import os
        self.dsn = dsn_url or os.getenv("DSN") or ""
        self.ultimo_erro: str | None = None
        self.gravacoes = 0
        self._tem_tabela = False

    def _conecta(self):
        import psycopg
        return psycopg.connect(self.dsn, autocommit=True)

    def _garante_tabela(self, conn) -> None:
        if self._tem_tabela:
            return
        with conn.cursor() as cur:
            cur.execute(
                """CREATE TABLE IF NOT EXISTS cobertura (
                     symbol text NOT NULL PRIMARY KEY,
                     ultimo_s bigint NOT NULL,
                     atualizado_em timestamptz NOT NULL DEFAULT now(),
                     versao text)""")
        self._tem_tabela = True

    def ler_cobertura(self, symbol: str) -> int | None:
        try:
            with self._conecta() as conn:
                self._garante_tabela(conn)
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT ultimo_s FROM cobertura WHERE symbol = %s",
                        (symbol,))
                    linha = cur.fetchone()
            self.ultimo_erro = None
            return int(linha[0]) if linha else None
        except Exception as e:  # noqa: BLE001
            self.ultimo_erro = str(e)[:200]
            return None

    def gravar_cobertura(self, symbol: str, ultimo_s: int) -> None:
        try:
            with self._conecta() as conn:
                self._garante_tabela(conn)
                with conn.cursor() as cur:
                    cur.execute(
                        """INSERT INTO cobertura (symbol, ultimo_s, atualizado_em)
                           VALUES (%s, %s, now())
                           ON CONFLICT (symbol) DO UPDATE
                             SET ultimo_s = GREATEST(cobertura.ultimo_s,
                                                     EXCLUDED.ultimo_s),
                                 atualizado_em = now()""",
                        (symbol, int(ultimo_s)))
            self.ultimo_erro = None
            self.gravacoes += 1
        except Exception as e:  # noqa: BLE001
            self.ultimo_erro = str(e)[:200]
            self._tem_tabela = False

__all__ = ["GravadorPostgres", "LeitorPostgres", "CoberturaPostgres"]
