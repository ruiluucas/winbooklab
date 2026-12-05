"""Adaptador de persistência: o `Gravador` em lote por trás das portas.

O GRAVADOR NÃO FOI REESCRITO
    Ele já resolvia o problema difícil (duas filas com políticas opostas,
    teto de buffer, retry que não mata a thread, DDL em savepoints para
    hypertable). Reimplementar isso "mais bonito" seria trocar código provado
    por código não provado. Este módulo só o veste com as portas:

        RepositorioDeBook + RepositorioDeTrades + LeitorDeHistorico

    e traduz eventos de domínio (`dict` de decisão) para o formato que ele
    já esperava.

PONTO DE ATENÇÃO — CONSTRUTOR DO GRAVADOR
    `Gravador.empurra_agregado(dict)` recebe um dict com chaves `ts/bid/ask/
    mid/nivel_bid/nivel_ask/vol_bid/vol_ask/n_snap` (herança da tabela
    `book_seg`). Isso antes vazava para o coletor; agora a tradução do
    `AgregadoSegundo` fica AQUI, no adaptador — que é onde o formato de banco
    deve morar.

    A agregação que produz esses valores é do caso de uso
    (`aplicacao/coletar_snapshot._agrega_snapshot` e `_agrega_tick`), não
    deste módulo. AQUI NÃO HÁ CÁLCULO — só tradução de nome e de forma.
"""
from __future__ import annotations

from ..dominio.mercado import AgregadoSegundo, Snapshot, Tick


def _gravador_base():
    from ..banco import Gravador
    return Gravador


def _agregado_como_dict(a: AgregadoSegundo) -> dict:
    """`AgregadoSegundo` -> as colunas de `book_seg` que o Gravador espera.

    Tradução pura: nenhuma regra de negócio mora aqui. A semântica dos campos
    é decidida na agregação (`aplicacao/coletar_snapshot._agrega_snapshot`).
    """
    return {
        "ts": a.ts, "bid": a.bid, "ask": a.ask, "mid": a.mid,
        "nivel_bid": a.nivel_bid, "nivel_ask": a.nivel_ask,
        "vol_bid": a.vol_bid, "vol_ask": a.vol_ask, "n_snap": a.n_snap,
    }


class GravadorPostgres:
    """Implementa as portas de arquivo sobre o `banco.Gravador` original."""

    def __init__(self, simbolo: str, dsn_url: str | None = None, gravador=None,
                 **kwargs):
        base = _gravador_base()
        self.simbolo = simbolo
        self._g = gravador or base(simbolo, dsn_url=dsn_url, **kwargs)

    # ------------------------------------------------ RepositorioDeBook
    def gravar_book(self, snap: Snapshot, symbol: str | None = None) -> None:
        self._g.empurra_book(_snapshot_como_gravador(snap), simbolo=symbol)

    def gravar_tick(self, tick: Tick) -> None:
        # O Gravador lê `tk.sym`; a entidade de domínio chama o campo `symbol`.
        # Esta tradução é justamente o trabalho do adaptador.
        self._g.empurra_tick(_tick_como_gravador(tick))

    def gravar_agregado(self, agregado: AgregadoSegundo) -> None:
        self._g.empurra_agregado(_agregado_como_dict(agregado))

    # ---------------------------------------------- RepositorioDeTrades
    def gravar_evento(self, evento: dict) -> None:
        self._g.empurra_decisao(evento)

    # ------------------------------------------------------------ ciclo
    def iniciar(self) -> None:
        self._g.iniciar()

    def parar(self) -> None:
        self._g.parar()

    def estatisticas(self) -> dict:
        return self._g.stats()


def _snapshot_como_gravador(snap: Snapshot):
    """O Gravador espera `.ts` e `.ladder` como (lado, preco, vol) — já temos."""
    return snap


class _TickParaGravador:
    """Vista do `Tick` de domínio com os nomes que o `Gravador` original usa.

    `banco.py` (código provado, não reescrito) lê `tk.sym`. A entidade chama
    `symbol`. Em vez de renomear a entidade por causa do banco — o que seria
    deixar o schema ditar o domínio —, o adaptador traduz.
    """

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
    """`LeitorDeHistorico`: SELECT único no start para aquecer o zigzag."""

    def __init__(self, dsn_url: str | None = None):
        self.dsn = dsn_url

    def mids_do_dia(self, symbol: str, limite: int = 200_000) -> list[float]:
        import os
        from ..banco import ler_mids_do_dia
        return ler_mids_do_dia(self.dsn or os.getenv("DATABASE_URL"), symbol, limite)


class CoberturaPostgres:
    """`PersistenciaDeCobertura`: onde a captura parou, no banco (05/12/2026).

    CONEXÃO PRÓPRIA, AUTCOMMIT, FORA DA TRANSAÇÃO DO LOTE
        O cursor é escrito a cada MUDANÇA de segundo (não a cada lote — ver
        `CursorDeRecuperacao.a_persistir`), ou seja ~1 write/s. Numa transação
        com 10 mil linhas de tick, um erro neste UPSERT derrubaria o lote
        inteiro para gravar um ponteiro. Conexão separada isola os dois.

    LEITURA NO BOOT
        `ler_cobertura` é chamado UMA vez, antes de o coletor ligar. `None`
        significa "nunca gravou" — primeira execução, ou tabela recém-criada.
        O chamador NÃO pode tratar `None` como zero: `planejar()` lê 0 como
        "começo de sessão" e não recupera nada, que é o comportamento certo
        para primeira execução e o errado para um boot após queda.
    """

    def __init__(self, dsn_url: str | None = None):
        import os
        self.dsn = dsn_url or os.getenv("DSN") or ""
        self.ultimo_erro: str | None = None
        self.gravacoes = 0
        #: A tabela foi garantida nesta instância?
        self._tem_tabela = False

    def _conecta(self):
        import psycopg
        return psycopg.connect(self.dsn, autocommit=True)

    def _garante_tabela(self, conn) -> None:
        """Cria `cobertura` se ainda não existe.

        POR QUE AQUI E NÃO SÓ NO `DDL_COMANDOS`
            O DDL do `Gravador` roda em `Gravador._conecta()`, que acontece
            quando ele sobe. A ordem do `main` põe o gravador antes da ponta,
            então hoje dá certo — mas isso é acoplamento de SEQUÊNCIA: quem
            ligar o coletor antes (script, teste, diagnóstico) bateria num
            `relation "cobertura" does not exist` e a recuperação no boot
            falharia em silêncio, exatamente no caso em que ela importa.
            Uma vez por instância, custa um round-trip.
        """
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
            # Banco fora no boot não impede subir: o coletor começa sem
            # referência (como hoje) e a cobertura é reescrita no primeiro
            # segundo aceito. Perder a RECUPERAÇÃO é ruim; não subir é pior.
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
            # Não levanta: o chamador decide se tenta de novo no próximo
            # segundo. `GREATEST` no SQL impede que um atraso de rede recue
            # o cursor — o mesmo cuidado do lado do domínio.
            self.ultimo_erro = str(e)[:200]
            self._tem_tabela = False     # tentar criar de novo na próxima


__all__ = ["GravadorPostgres", "LeitorPostgres", "CoberturaPostgres"]
