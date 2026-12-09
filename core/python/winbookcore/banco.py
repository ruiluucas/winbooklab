"""Gravador em lote — o ULTIMO passo, fora do caminho critico.

Regra do desenho (docs/ARQUITETURA.md §4): o banco e arquivo, nao barramento.
Nada aqui bloqueia o produtor. Se o banco cair, a sessao continua e o buffer
tem teto; o que estoura e descartado com registro, nunca segurado para sempre.

DUAS FILAS, POLITICAS DIFERENTES
    - `arquivo` (book, tick): perder amostra e aceitavel -> descarta o MAIS
      ANTIGO quando o buffer enche (o recente e o que interessa para replay).
    - `decisao` (trades): perder linha de ordem executada NAO e aceitavel ->
      fila sem descarte, e falha de escrita e reportada como erro de verdade.

LOTE: a cada 1 s OU 500 linhas acumuladas, o que vier primeiro. `commit` unico
por lote; erro faz `rollback` e reconecta na proxima volta.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from datetime import datetime

log = logging.getLogger("core.banco")

DSN_PADRAO = "postgresql://postgres:senha@db:5432/mercado"
#: Intervalo de flush do buffer para o banco.
#:
#: ERA 1,0 s (até 02/12/2026). Reduzido para 0,1 s: o buffer é um `deque` em
#: MEMÓRIA, sem WAL — um `kill -9` ou crash de processo leva junto tudo que
#: não foi gravado. Com 1,0 s isso era até ~618 linhas ≈ 1 s de tape perdido;
#: com 0,1 s é ~62 linhas ≈ 100 ms.
#:
#: POR QUE VALE O CUSTO (medido, não estimado):
#:   COPY de 62 linhas  = 0,20-0,37 ms  (round-trip domina, não o volume)
#:   COPY de 618 linhas = 0,47 ms       (10x o volume, mesma ordem de custo)
#:   a 1,0 s:  1 COPY/s x 0,47 ms = 0,47 ms/s = 0,047% de um núcleo
#:   a 0,1 s: 10 COPY/s x 0,28 ms = 2,80 ms/s = 0,280% de um núcleo
#:   custo adicional: 0,23% de um núcleo — 10x menos perda por 0,23%.
#:
#: POR QUE NÃO WAL LOCAL AINDA: um WAL exige fsync por lote. A 10 Hz isso é
#: 10-100 ms/s de IO em disco, dez a trinta vezes mais caro que os 2,8 ms do
#: COPY — e ainda não protege contra queda de energia do host, só contra
#: crash de processo. Se a medição com `kill -9` mostrar perda inaceitável,
#: aí o WAL se justifica. Não antes.
#:
#: LIMITE DE DURABILIDADE (importante, não é o que este número compra):
#:   lote de 100 ms protege contra crash de PROCESSO. Queda de ENERGIA
#:   depende do `synchronous_commit` do PostgreSQL e do fsync do disco do
#:   container — assunto separado, não resolvido por este valor.
LOTE_SEG = 0.1
LOTE_MAX = 500
TETO_LINHAS = 200_000          # ~ teto de memoria: ~40 MB de tuplas

def _tabela_do_insert(insert: str, fallback: str) -> str:
    """"INSERT INTO book (...) VALUES ..." -> "book"."""
    import re
    m = re.search(r"INSERT\s+INTO\s+(\w+)", insert, re.IGNORECASE)
    return m.group(1) if m else fallback


def _colunas_do_insert(insert: str) -> str:
    """Extrai a lista de colunas do INSERT para o COPY.

    Fonte única: o COPY usa o MESMO INSERT que `SCHEMA` declara. Se alguém
    acrescentar coluna no INSERT, o COPY acompanha sozinho — divergir a ordem
    aqui é o que faz linha sumir sem erro.
    """
    import re
    m = re.search(r"\(([^)]+)\)\s*VALUES", insert, re.IGNORECASE)
    if not m:
        raise ValueError(f"INSERT sem lista de colunas: {insert[:60]}")
    return m.group(1)


def _sem_repetidos(linhas: list, chave: tuple[int, ...]) -> list:
    """Remove linhas com a mesma chave natural, preservando a ordem.

    POR QUE EXISTE (04/12/2026 — achado N3)
        `tick` e `book` ganharam UNIQUE natural. Mas a gravação é COPY, e
        COPY não tem `ON CONFLICT`: uma duplicata no lote faz o COPY INTEIRO
        falhar, perdendo o lote — pior que duplicar.

        A duplicata nasce da reconexão: o coletor pede a janela de novo e as
        linhas já gravadas voltam. Medido no banco: book com 27.752 grupos
        duplicados por (symbol, ts).

    QUAL SOBREVIVE
        A PRIMEIRA. As linhas de um mesmo re-poll têm o mesmo conteúdo
        (mesmo snapshot, mesmos preços) — exceto pela instrumentação de
        latência, que muda. Preservar a primeira mantém a leitura mais
        antiga, que é a que corresponde ao instante original.

    `chave` são POSIÇÕES na tupla, não nomes, porque o lote chega como
    tuplas posicionais direto do coletor.
    """
    vistos = set()
    saida = []
    for r in linhas:
        try:
            k = tuple(r[i] for i in chave)
        except (IndexError, TypeError):
            # Linha malformada: deixa passar e o COPY acusa. Sumir em
            # silêncio é pior que falhar visível.
            saida.append(r)
            continue
        if k in vistos:
            continue
        vistos.add(k)
        saida.append(r)
    return saida


SCHEMA = {
    # `%s` por coluna (psycopg3 nao tem `execute_values`). O caminho de
    # gravacao e COPY, nao INSERT — ver `_grava`. Estes INSERTs ficam para
    # `_grava_decisao` e para quem precise de uma linha so.
    "book": ("INSERT INTO book (ts,symbol,lado,nivel,preco,volume,versao,"
             "t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns) "
             "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"),
    "tick": ("INSERT INTO tick (ts,symbol,time_msc,bid,ask,last,volume,"
             "lado_inferido,versao,t_recv_ns,t_ponte_ns,t_commit_ns,"
             "rtt_ponte_ns,flags_tick) "
             "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"),
    "agregado": ("INSERT INTO book_seg (ts,symbol,bid,ask,mid,nivel_bid,nivel_ask,"
                 "vol_bid,vol_ask,n_snap) "
                 "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"),
}

# DDL idempotente: o compose monta core/sql/ no initdb, mas banco que ja existia
# (caso do mercado-db em 5434) nao passa pelo init. Criar aqui evita "relation
# does not exist" no primeiro segundo de uma sessao ao vivo.
#
# CADA COMANDO EM SEU PROPRIO SAVEPOINT. O `mercado-db` em 5434 guarda `book` e
# `tick` como HYPERTABLES do TimescaleDB (4 chunks cada). Um `CREATE INDEX IF
# NOT EXISTS` sobre hypertable existente pode falhar ao tocarem os chunks, e
# isso ABORTA A TRANSACAO inteira — os CREATE seguintes morrem com "current
# transaction is aborted". Rodando um a um, o que falha nao leva o resto junto.
DDL_COMANDOS = [
    """CREATE TABLE IF NOT EXISTS book (
         ts timestamptz NOT NULL, symbol text NOT NULL, lado smallint NOT NULL,
         nivel smallint NOT NULL, preco integer, volume integer,
         versao text,
         t_recv_ns bigint, t_ponte_ns bigint, t_commit_ns bigint,
         rtt_ponte_ns bigint)""",
    "ALTER TABLE book ADD COLUMN IF NOT EXISTS versao text",
    "CREATE INDEX IF NOT EXISTS book_ts_idx ON book (ts DESC)",
    "CREATE INDEX IF NOT EXISTS book_sym_ts_idx ON book (symbol, ts DESC)",
    """CREATE TABLE IF NOT EXISTS tick (
         ts timestamptz NOT NULL, symbol text NOT NULL, time_msc bigint,
         bid double precision, ask double precision, last double precision,
         volume double precision, lado_inferido smallint, versao text,
         t_recv_ns bigint, t_ponte_ns bigint, t_commit_ns bigint,
         rtt_ponte_ns bigint, flags_tick integer)""",
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS versao text",
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS t_recv_ns bigint",
    # ---- instrumentacao de latencia (ETAPA 6, 20/11/2026) ----------------
    # TUDO NULLABLE: o historico anterior a esta data fica NULL, que e a
    # verdade — nao sabiamos. Banco criado por initdb ja tem estas colunas na
    # 01-schema.sql; estes ALTER fecham a diferenca para banco que ja existia.
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS t_ponte_ns bigint",
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS t_commit_ns bigint",
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS rtt_ponte_ns bigint",
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS flags_tick integer",
    "ALTER TABLE book ADD COLUMN IF NOT EXISTS t_recv_ns bigint",
    "ALTER TABLE book ADD COLUMN IF NOT EXISTS t_ponte_ns bigint",
    "ALTER TABLE book ADD COLUMN IF NOT EXISTS t_commit_ns bigint",
    "ALTER TABLE book ADD COLUMN IF NOT EXISTS rtt_ponte_ns bigint",
    # ---- cobertura de fita (05/12/2026, auditoria de durabilidade) --------
    # ONDE A CAPTURA PAROU, persistido. `CursorDeRecuperacao.ultimo_coberto_s`
    # vivia so em memoria: um SIGKILL zerava no boot seguinte e o furo entre a
    # ultima linha gravada e a abertura nao era recuperado por ninguem.
    # Primeira versao vive AQUI (DDL idempotente em runtime) para fechar a
    # diferenca num banco que ja existe; `core/sql/01-schema.sql` tem a mesma
    # tabela para banco novo. Os dois tem de concordar.
    """CREATE TABLE IF NOT EXISTS cobertura (
         symbol text NOT NULL PRIMARY KEY,
         ultimo_s bigint NOT NULL,
         atualizado_em timestamptz NOT NULL DEFAULT now(),
         versao text)""",
    # SEMÂNTICA DE `ultimo_s` — LER ANTES DE CONSULTAR (07/12/2026)
    #
    #   `ultimo_s` é SEGUNDO DE PAREDE DO SERVIDOR MT5, que roda em **UTC**.
    #   Não é epoch local. Comparar com `extract(epoch from now())` dá uma
    #   diferença de 3 h (offset BRT/UTC) e faz parecer que a captura está
    #   atrasada quando não está — eu mesmo cai nisso em 07/12 e diagnostiquei
    #   "MT5 com 3 h de atraso" quando o dado estava em tempo real.
    #
    #   Leitura correta:
    #     to_timestamp(ultimo_s) AT TIME ZONE 'UTC'   -- hora de parede do MT5
    #
    #   `atualizado_em` é a hora REAL de gravação (timestamptz, do Postgres) e
    #   serve para saber se o coletor está vivo. Se `atualizado_em` está no
    #   presente e `ultimo_s` está 3 h atrás, o sistema está SAUDÁVEL: é só a
    #   semântica da coluna.
    #
    #   Por que não converter na escrita: `planejar(agora_s)` consome o MESMO
    #   relógio do servidor (`_relogio_servidor`), então UTC-vs-UTC fecha sem
    #   conversão. Converter aqui exigiria converter lá também, e a chance de
    #   divergir em dois pontos é maior que o ganho de leitura.
    # Saude da instrumentacao: 1 linha por minuto. Separada do dado de mercado
    # de proposito — nao contamina `tick` nem `book` e pode ser consultada
    # sem varrer hypertable.
    """CREATE TABLE IF NOT EXISTS instrumentacao (
         ts timestamptz NOT NULL,
         symbol text NOT NULL,
         rtt_ponte_ns bigint,
         rtt_p50_ns bigint,
         rtt_p99_ns bigint,
         offset_relogio_ns bigint,
         ticks_no_minuto integer,
         snaps_no_minuto integer,
         gaps_acima_1s integer,
         versao text,
         PRIMARY KEY (ts, symbol))""",
    "CREATE INDEX IF NOT EXISTS tick_ts_idx ON tick (ts DESC)",
    "CREATE INDEX IF NOT EXISTS tick_sym_ts_idx ON tick (symbol, ts DESC)",
    # ─── ÂNCORAS DE SESSÃO (08/12/2026) ───────────────────────────────────
    #
    #   POR QUE ESTA TABELA EXISTE
    #       `symbol_info()` traz `session_price_settlement` (preço de ajuste
    #       diário) e `session_close` (fechamento anterior). São as âncoras
    #       para qualquer referência percentual (±0,5%, ±1,0%) ou psicológica
    #       do pregão seguinte.
    #
    #       O coletor nunca os gravava. E o MT5 só serve histórico dos últimos
    #       ~20 min (medido: 20 min → 5.370 ticks; 25 min → 0) — um pregão que
    #       passa sem gravar isso é PERDA DEFINITIVA, não atraso.
    #
    #   UMA LINHA POR (symbol, dia): o ajuste do dia N é a âncora do dia N+1.
    #   `chave_dia` é a data em BRT (o pregão é BRT, não UTC).
    #
    #   CAMPOS NULOS TÊM SIGNIFICADO: `NULL` = não coletado naquele dia.
    #   Diferente de `0.0`, que é resposta legítima (contrato novo). Gravar 0
    #   onde o MT5 devolveu 0 é informação; gravar 0 onde não se perguntou é
    #   mentira — por isso as colunas aceitam NULL.
    """CREATE TABLE IF NOT EXISTS sessao_ref (
         symbol text NOT NULL,
         chave_dia date NOT NULL,
         ajuste double precision,
         fechamento_anterior double precision,
         abertura double precision,
         limite_min double precision,
         limite_max double precision,
         volume_sessao double precision,
         coletado_em timestamptz NOT NULL DEFAULT now(),
         origem text,
         PRIMARY KEY (symbol, chave_dia))""",
    # NOME PROPRIO: `book_1s` ja existe no mercado-db como VIEW do projeto
    # antigo (colunas segundo/melhor_bid/vol_bid/depth) — escrever nela e
    # impossivel e `CREATE TABLE IF NOT EXISTS` a deixa como esta.
    """CREATE TABLE IF NOT EXISTS book_seg (
         ts timestamptz NOT NULL, symbol text NOT NULL, bid double precision,
         ask double precision, mid double precision, nivel_bid double precision,
         nivel_ask double precision, vol_bid double precision,
         vol_ask double precision, n_snap integer)""",
    "CREATE INDEX IF NOT EXISTS book_seg_sym_ts_idx ON book_seg (symbol, ts DESC)",
    # Banco que JÁ existia não passa pelo initdb do compose, e o
    # `CREATE TABLE IF NOT EXISTS` acima não altera tabela existente. É o que
    # aconteceu no `mercado-db`: `book_seg` sem `n_snap`, e o agregado nunca
    # gravava. ADD COLUMN IF NOT EXISTS fecha essa diferença sem perder dado.
    "ALTER TABLE book_seg ADD COLUMN IF NOT EXISTS n_snap integer",
    "ALTER TABLE book_seg ADD COLUMN IF NOT EXISTS vol_bid double precision",
    "ALTER TABLE book_seg ADD COLUMN IF NOT EXISTS vol_ask double precision",
    # TIPO ERRADO EM BANCO QUE JÁ EXISTIA. `nivel_bid`/`nivel_ask` guardam o
    # preço médio ponderado por volume (ex.: 167532.47), mas a tabela antiga os
    # criou como `smallint`. O INSERT falhava com "smallint out of range" e o
    # livro agregado NUNCA gravava (medido 19/11: gravados.agregado=0 e o erro
    # subindo a cada lote). ADD COLUMN IF NOT EXISTS não conserta TIPO.
    "ALTER TABLE book_seg ALTER COLUMN nivel_bid TYPE double precision",
    "ALTER TABLE book_seg ALTER COLUMN nivel_ask TYPE double precision",
    # A DDL de `trade` abaixo e a MESMA de core/sql/01-schema.sql (colunas,
    # tipos e NOT NULL). Havia duas definicoes divergentes: esta criava
    # (ts, evento, pnl, borda_integer) enquanto o INSERT de `_grava` escrevia
    # (aberto_em, fechado_em, alvo, liq, duracao_s). Num banco criado por
    # initdb (01-schema.sql) o INSERT funcionava e a divergencia era invisivel;
    # num banco que so passou pelo DDL daqui, TODO lote com decisao falhava.
    # `idem sonans` de proposito: duas autorias da mesma tabela e a origem do
    # bug. Mexa nas duas juntas (AGENTS.md §5.4).
    """CREATE TABLE IF NOT EXISTS trade (
         id bigserial PRIMARY KEY,
         aberto_em timestamptz NOT NULL, fechado_em timestamptz,
         symbol text NOT NULL, modo text NOT NULL DEFAULT 'paper',
         direcao smallint NOT NULL, entrada double precision NOT NULL,
         saida double precision, alvo double precision, stop double precision,
         bruto double precision, liq double precision, motivo text,
         ticket bigint, duracao_s double precision)""",
]

DDL = ";\n".join(DDL_COMANDOS) + ";"

# ÍNDICES NATURAIS — FALTAVAM NO RUNTIME (07/12/2026 — medido)
#
#   `core/sql/01-schema.sql` declara `tick_natural_uidx` e `book_natural_uidx`,
#   mas esse arquivo só roda no `initdb` — e este volume já existia antes dele.
#   `DDL_COMANDOS` (o que roda a cada boot) tinha **zero** comandos `UNIQUE`.
#
#   MEDIDO em 07/12: `pg_indexes` com UNIQUE em tick/book/book_seg = 0 linhas,
#   e `tick` com 10.093 grupos duplicados por (symbol, time_msc).
#
#   A chave leva `t_recv_ns` de propósito: sem ela a UNIQUE descartaria negócio
#   legítimo (o MT5 carimba time_msc em milissegundos e há rajadas). Medido
#   hoje: (symbol, time_msc) -> 10.093 colisões; (+ t_recv_ns) -> 0.
#
#   Ficam SEPARADOS de `DDL_COMANDOS` porque a ordem importa: o índice só pode
#   ser criado DEPOIS da tabela existir, e uma falha aqui (dado velho
#   duplicado) não pode abortar a criação das tabelas.
#
#   Se a criação falhar por duplicata ANTIGA, o log grita (ver o bloco de
#   classificação de falhas em `_garante_schema`) — antes era `INFO` e
#   ninguém viu por meses.
def _classe_falha(msg: str) -> str:
    """Natureza da falha de DDL: 'ruido', 'aviso' ou 'erro' (07/12/2026).

    POR QUE ISSO EXISTE
        Tudo caía num `log.info("... ignorado ...")` com o comentário "tabela/
        index que já existe em hypertable é ruído". Não é. Medido no boot de
        07/12:

            DDL: 5 comando(s) ignorado(s): [21] deadlock detected; ...

        Deadlock NÃO é "já existe": é a transação perdendo a corrida por lock e
        o comando NÃO sendo aplicado. Em INFO, ninguém viu, e o schema ficou
        sem as colunas que o código pressupõe (comandos 21-23 eram ADD COLUMN
        em `book_seg`).

        O efeito colateral é pior que a falha: ERROR vira ruído, e as pessoas
        aprendem a ignorar o nível que mais importa.

    AS TRÊS CLASSES
        'erro'  -> deadlock/erro de concorrência: o DDL NÃO foi aplicado.
        'ruido' -> already exists / duplicate: idempotência de verdade.
        'aviso' -> qualquer outra: falhou por motivo que não sei explicar.
    """
    m = msg.lower()
    if "deadlock" in m:
        return "erro"
    if "already exists" in m or "duplicate" in m:
        return "ruido"
    return "aviso"


DDL_INDICES_UNICOS = [
    # `ts` ENTRA NA CHAVE POR EXIGÊNCIA DO TIMESCALEDB (07/12/2026 — medido)
    #   `tick` é hypertable particionada por `ts`. Criar UNIQUE sem a coluna de
    #   partição falha com:
    #     "cannot create a unique index without the column ts
    #      (used in partitioning)"
    #   Foi exatamente o erro do primeiro build desta correção — e o log ERROR
    #   novo foi quem o mostrou (antes seria um INFO mudo).
    #
    #   `ts` não enfraquece a chave: medido em 07/12, (symbol, time_msc,
    #   t_recv_ns) tem 0 colisões e (symbol, time_msc, t_recv_ns, ts) também
    #   tem 0 — `ts` é derivado de `t_recv_ns`, então não abre porta nova.
    #   E continua barrando a duplicata real, que compartilha os três primeiros.
    "CREATE UNIQUE INDEX IF NOT EXISTS tick_natural_uidx "
    "ON tick (symbol, time_msc, t_recv_ns, ts)",
    "CREATE UNIQUE INDEX IF NOT EXISTS book_natural_uidx "
    "ON book (symbol, ts, lado, nivel, preco)",
]


def _cria_indices_unicos(cur) -> list[tuple[int, str]]:
    """Cria os índices naturais depois das tabelas. Devolve as falhas.

    `IF NOT EXISTS` continua sendo usado, mas o custo real dele é o lock —
    e por isso o índice é criado uma vez e nas outras o comando é PULADO por
    `_indice_existe` antes de ser enviado (mesma razão do `_ja_aplicado`).
    """
    falhas: list[tuple[int, str]] = []
    for i, cmd in enumerate(DDL_INDICES_UNICOS):
        nome = cmd.split("IF NOT EXISTS")[1].split("ON")[0].strip()
        try:
            cur.execute(
                "SELECT 1 FROM pg_indexes WHERE schemaname = current_schema() "
                "AND indexname = %s", (nome,))
            if cur.fetchone() is not None:
                continue
            cur.execute("SAVEPOINT idx")
            cur.execute(cmd)
            cur.execute("RELEASE SAVEPOINT idx")
        except Exception as e:  # noqa: BLE001
            falhas.append((i, str(e).splitlines()[0][:120]))
            try:
                cur.execute("ROLLBACK TO SAVEPOINT idx")
            except Exception:  # noqa: BLE001
                pass
    return falhas


def _ja_aplicado(cur, cmd: str) -> bool:
    """A coluna que o comando quer adicionar já existe? (07/12/2026)

    POR QUE ISSO EXISTE
        `ADD COLUMN IF NOT EXISTS` pede `ACCESS EXCLUSIVE` ANTES de olhar se a
        coluna existe. Com `tick` em hypertable comprimida, esse lock entra numa
        fila e trava leitores em cascata — medido: 6 minutos sem gravar UM tick
        e o `psql` travando junto. Ver o comentário no laço de DDL em
        `_garante_schema`.

    CONSERVADOR DE PROPÓSITO
        Só devolve `True` para o padrão exato que sei reconhecer —
        `ALTER TABLE <t> ADD COLUMN IF NOT EXISTS <col> ...`. Qualquer outro
        comando (CREATE TABLE, CREATE INDEX, hypertable, tipo) devolve `False`
        e roda normalmente. Na dúvida, RODA: pular algo necessário corromperia
        o schema, e um lock a mais é menos ruim que uma coluna faltando.
    """
    import re

    m = re.match(
        r'\s*ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?([\w."]+)\s+'
        r'ADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?([\w"]+)',
        cmd, re.I)
    if not m:
        return False
    tabela = m.group(1).strip('"').split(".")[-1].strip('"')
    coluna = m.group(2).strip('"')
    try:
        cur.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = current_schema() "
            "AND table_name = %s AND column_name = %s",
            (tabela, coluna))
        return cur.fetchone() is not None
    except Exception:  # noqa: BLE001 — metadado falhou: roda o DDL
        return False


def dsn() -> str:
    """DATABASE_URL tem precedencia; `DSN` e o nome que o compose usa."""
    return (os.getenv("DATABASE_URL") or os.getenv("DSN") or DSN_PADRAO).strip()


def _sqlite(d):
    """O DSN estilo libpq (`host=db port=...`) e o formato do compose."""
    return str(d)


class Gravador:
    def __init__(self, simbolo, dsn_url=None, lote_seg=LOTE_SEG, lote_max=LOTE_MAX,
                 teto=TETO_LINHAS):
        self.simbolo = simbolo
        self.dsn = dsn_url or dsn()
        self.lote_seg = lote_seg
        self.lote_max = lote_max
        self.teto = teto
        self.arquivo = deque()
        self.decisao = deque()
        self.lock = threading.Lock()
        self.parar_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self.conn = None
        self.descartados = 0
        self.gravados = {"book": 0, "tick": 0, "agregado": 0, "decisao": 0}
        self.ultimo_erro: str | None = None
        self.ultimo_commit_ns = 0
        self._avisou_cheio = 0.0
        self._aberto = None   # round trip pendente (entrada sem saida)
        # Procedencia do dado: hash do codigo do coletor. Vai em CADA linha
        # gravada, para que um dia de dados saiba com que codigo foi gerado.
        from winbookcore.versao import versao_coletor
        self.versao = versao_coletor()

    # ------------------------------------------------------------ produtor
    def empurra_book(self, snap, simbolo=None):
        """10 linhas por snapshot: (ts,sym,lado,nivel,preco,volume,versao,...).

        A instrumentacao (t_recv/t_ponte/t_commit/rtt) e POR SNAPSHOT, repetida
        nas 10 linhas: e o mesmo instante de captura. Repetir e mais barato que
        normalizar depois e nao perde a informacao.

        `t_commit_ns`: se o domínio já trouxe um valor (>0), ele MANDA — quem
        mediu sabia o instante exato. Se veio 0 (coletor antigo ou caminho que
        não mede), cai no instante do empilhamento. Antes esta coluna gravava
        zero sempre porque o adaptador nunca preenchia o campo no domínio.
        """
        sym = simbolo or self.simbolo
        agora = time.perf_counter_ns()
        linhas = [(snap.ts, sym, l, i, p, v, self.versao,
                   getattr(snap, "t_recv_ns", 0),
                   getattr(snap, "t_ponte_ns", 0),
                   getattr(snap, "t_commit_ns", 0) or agora,
                   getattr(snap, "rtt_ponte_ns", 0))
                  for i, (l, p, v) in enumerate(snap.ladder)]
        self._empurra_arquivo(linhas)

    def empurra_tick(self, tk):
        agora = time.perf_counter_ns()
        self._empurra_arquivo([
            (tk.ts, tk.sym, tk.time_msc, tk.bid, tk.ask, tk.last, tk.volume,
             tk.lado, self.versao,
             getattr(tk, "t_recv_ns", 0),
             getattr(tk, "t_ponte_ns", 0),
             getattr(tk, "t_commit_ns", 0) or agora,
             getattr(tk, "rtt_ponte_ns", 0),
             getattr(tk, "flags_tick", 0))
        ])

    def empurra_agregado(self, a):
        self._empurra_arquivo([
            (datetime.fromtimestamp(a["ts"]), self.simbolo, a["bid"], a["ask"],
             a["mid"], a["nivel_bid"], a["nivel_ask"], a["vol_bid"], a["vol_ask"],
             a["n_snap"])
        ])

    def empurra_decisao(self, ev):
        """Evento de estrategia. Sem teto: ordem executada nao se descarta.

        Grava em `trade` com o schema de core/sql/01-schema.sql: a linha so e
        escrita na SAIDA (entrada tem `saida`/`liq` nulos e `fechado_em` nulo),
        porque a tabela representa um round trip, nao um evento solto.
        """
        with self.lock:
            self.decisao.append(ev)

    def _empurra_arquivo(self, linhas):
        with self.lock:
            self.arquivo.extend(linhas)
            excesso = len(self.arquivo) - self.teto
            if excesso > 0:
                for _ in range(excesso):
                    self.arquivo.popleft()
                self.descartados += excesso
                agora = time.time()
                if agora - self._avisou_cheio > 30:
                    self._avisou_cheio = agora
                    log.warning("buffer cheio: descartadas %d linhas (total %d)",
                                excesso, self.descartados)

    def _devolve_arquivo(self, arq):
        """Devolve ao buffer o lote que `_corta()` sacou, NA POSIÇÃO ORIGINAL.

        O DEFEITO QUE ISSO CORRIGE (05/12/2026)
            O rollback chamava `_empurra_arquivo(arq)`, que o faz `extend` no
            FIM. Mas essas linhas saíram do INÍCIO — devolvê-las ao fim põe os
            mais ANTIGOS atrás dos mais NOVOS:

                [1..10] saca 1-4 -> [5..10] rollback -> [5..10, 1..4]

            Duas consequências, ambas silenciosas:
              1. A fila deixa de ser FIFO. Quem assumir ordem temporal (a
                 fronteira de cobertura, um leitor futuro) avança sobre
                 registros ainda pendentes.
              2. Com o buffer perto do teto, o descarte por `popleft` come os
                 registros mais NOVOS que ficaram na frente — o contrário da
                 política documentada, que é descartar o mais ancião.

        POR QUE `extendleft(reversed(...))`
            `deque.extendleft` é LIFO: cada item vai para a esquerda. Reverter
            antes faz o último da lista virar o primeiro da fila, restaurando
            a ordem exata que o lote tinha antes de `_corta()`.

        MESMO LOCK DOS PRODUTORES
            `self.lock` é o lock que `_empurra_arquivo` e `_corta` usam. Um
            produtor que chegue durante a devolução espera, e os dois lotes
            não se intercalam. Sem isso, um `extend` concorrente poderia cair
            entre as duas metades do `extendleft`.

        TETO
            A devolução pode estourar o teto (o buffer cresceu enquanto o
            banco estava fora). O descarte é feito aqui com a MESMA regra do
            `_empurra_arquivo` — `popleft` do mais antigo — que só está certa
            porque a ordem foi restaurada antes.
        """
        if not arq:
            return
        with self.lock:
            self.arquivo.extendleft(reversed(arq))
            excesso = len(self.arquivo) - self.teto
            if excesso > 0:
                for _ in range(excesso):
                    self.arquivo.popleft()
                self.descartados += excesso
                agora = time.time()
                if agora - self._avisou_cheio > 30:
                    self._avisou_cheio = agora
                    log.warning("buffer cheio na devolucao: descartadas %d "
                                "linhas (total %d)", excesso, self.descartados)

    def tamanho(self):
        with self.lock:
            return len(self.arquivo), len(self.decisao)

    # ------------------------------------------------------------- conexao
    def _conecta(self):
        # PSYCOPG 3 (02/12/2026). `psycopg.connect` do pacote; API de cursor
        # é a mesma. `autocommit = False` mantido explícito: o gravador
        # controla a transação do lote com SAVEPOINT + commit, como antes.
        import psycopg

        self.conn = psycopg.connect(_sqlite(self.dsn))
        self.conn.autocommit = False
        # `synchronous_commit = off` — ESCOLHA DELIBERADA (07/12/2026)
        #
        #   Este banco é ARQUIVO de research, não barramento de ordens. A
        #   pergunta é o que se prefere perder num desastre:
        #
        #     synchronous_commit = on  -> perde 0 s no disco, mas cada commit
        #                                 espera o fsync. Sob I/O concorrente a
        #                                 cauda p99 sobe; medido 6,40 ms p99
        #                                 contra 2,76 p50.
        #     off                      -> perde até 3 x `wal_writer_delay`
        #                                 = 600 ms de tape num crash de energia.
        #
        #   A janela de 600 ms é o fim visível do incidente, não o meio: o
        #   gravador já bufferiza 0,1 s em RAM. E a alternativa — o buffer de
        #   200.000 linhas drenando sem freio — já custou um dia inteiro
        #   (ver o comentário do `ult` em `_loop`).
        #
        #   `pg_stat_activity` continua mostrando a sessão; só o fsync é
        #   diferido. Ligar `on` de volta é trocar 600 ms de dado por cauda.
        try:
            cur_sc = self.conn.cursor()
            cur_sc.execute("SET synchronous_commit = off")
            self.conn.commit()
            cur_sc.close()
        except Exception as e:  # noqa: BLE001
            # Não derruba a conexão: o banco pode não aceitar o SET (role
            # restrito). Gravar funciona igual, só com fsync.
            self.ultimo_erro = f"synchronous_commit off recusado: {str(e)[:120]}"
        cur = self.conn.cursor()
        falhas = []
        try:
            for i, cmd in enumerate(DDL_COMANDOS):
                try:
                    # PULA O DDL SE ELE NÃO TEM NADA A FAZER (07/12/2026 — medido)
                    #
                    #   `ADD COLUMN IF NOT EXISTS` NÃO é barato: o Postgres
                    #   resolve o `IF NOT EXISTS` DEPOIS de pedir
                    #   `ACCESS EXCLUSIVE` na tabela. Com `tick` em hypertable
                    #   comprimida (228 mil linhas, 4 chunks), o lock espera
                    #   leitores e a fila entra em cascata.
                    #
                    #   MEDIDO hoje, pregão aberto, ao religar o core:
                    #     pid 5826  ALTER TABLE tick ADD COLUMN IF NOT EXISTS
                    #               versao text          -> 5min24 esperando lock
                    #     pid 5925  SELECT count(*) FROM tick -> bloqueado
                    #     pid 5989/6205 leituras de book_seg  -> bloqueadas
                    #     resultado: o core não gravou UM tick e o psql travou
                    #                por 6 minutos. Tive que matar os backends.
                    #
                    #   A coluna já existe (o schema está estável desde 05/12).
                    #   Então o custo é 16 locks exclusivos por boot para não
                    #   mudar absolutamente nada.
                    #
                    #   Correção: consultar o catálogo primeiro. `information_
                    #   schema` só faz SELECT em metadado — não pede lock de
                    #   tabela. Se a coluna já está lá, o comando nem é enviado.
                    if _ja_aplicado(cur, cmd):
                        continue
                    cur.execute("SAVEPOINT ddl")
                    cur.execute(cmd)
                    cur.execute("RELEASE SAVEPOINT ddl")
                except Exception as e:  # noqa: BLE001
                    falhas.append((i, str(e).splitlines()[0][:90]))
                    try:
                        cur.execute("ROLLBACK TO SAVEPOINT ddl")
                    except Exception:  # noqa: BLE001
                        self.conn.rollback()
                        break
            self.conn.commit()
        finally:
            cur.close()
        # ÍNDICES NATURAIS, DEPOIS DO COMMIT DAS TABELAS (07/12/2026)
        #   Separado de propósito: se a criação do índice falhar por duplicata
        #   antiga, as TABELAS já estão commitadas e o core sobe. Perder a
        #   proteção é ruim; não subir é pior.
        falhas_idx = _cria_indices_unicos(self.conn.cursor())
        self.conn.commit()
        if falhas_idx:
            log.error("índices naturais NÃO criados (dado duplicado antigo?) — "
                      "a duplicata continua possível: %s",
                      "; ".join(f"[{i}] {m}" for i, m in falhas_idx))
        if falhas:
            # NEM TODA FALHA DE DDL É RUÍDO (07/12/2026 — medido)
            #
            #   Até hoje tudo caía num `log.info("... ignorado ...")` com o
            #   comentário "tabela/index que já existe em hypertable é ruído".
            #   Não é. Medido no boot de hoje:
            #
            #     DDL: 5 comando(s) ignorado(s): [21] deadlock detected;
            #                                     [22] deadlock detected; ...
            #
            #   comandos 21-23 = ADD COLUMN em `book_seg`. Deadlock NÃO é "já
            #   existe": é a transação perdendo a corrida por lock e o comando
            #   NÃO sendo aplicado. Logado como INFO, ninguém viu — e o schema
            #   ficou sem as colunas que o código pressupõe.
            #
            #   Pior: foi esse laço que travou o banco por 6 min hoje (ver o
            #   comentário em `_garante_schema`). Um deadlock repetido a cada
            #   boot é sintoma de concorrência, não de idempotência.
            #
            #   Regra: `already exists` / `duplicate` = INFO (é idempotência de
            #   verdade). Todo o resto = WARNING. Deadlock específico = ERROR,
            #   porque significa que o DDL NÃO foi aplicado.
            por_classe: dict[str, list[str]] = {"erro": [], "aviso": [], "ruido": []}
            for i, m in falhas:
                por_classe[_classe_falha(m)].append(f"[{i}] {m}")

            if por_classe["erro"]:
                log.error("DDL NÃO APLICADO — deadlock (concorrência): %s",
                          "; ".join(por_classe["erro"][:5]))
            if por_classe["aviso"]:
                log.warning("DDL falhou (não é idempotência): %s",
                            "; ".join(por_classe["aviso"][:5]))
            if por_classe["ruido"]:
                log.info("DDL: %d comando(s) já existiam: %s",
                         len(por_classe["ruido"]),
                         "; ".join(por_classe["ruido"][:3]))
        log.info("banco conectado: %s", _sem_senha(self.dsn))
        return self.conn

    def _derruba(self):
        try:
            if self.conn is not None:
                self.conn.close()
        except Exception:  # noqa: BLE001
            pass
        self.conn = None

    # ---------------------------------------------------------------- lote
    def _corta(self):
        """Saca ate lote_max linhas, preservando ordem e os dois canais."""
        with self.lock:
            n = min(len(self.arquivo), self.lote_max)
            arq = [self.arquivo.popleft() for _ in range(n)]
            decs = list(self.decisao)
            self.decisao.clear()
            pendente = len(self.arquivo)
        return arq, decs, pendente

    def _grava(self, arq, decs):  # noqa: PLR0912
        if not arq and not decs:
            return 0
        if self.conn is None:
            try:
                self._conecta()
            except Exception as e:  # noqa: BLE001
                self.ultimo_erro = str(e)[:200]
                # banco fora: devolve e tenta no proximo lote; a thread nao morre
                if decs:
                    with self.lock:
                        self.decisao.extendleft(reversed(decs))
                if arq:
                    self._devolve_arquivo(arq)
                return 0
        conn = self.conn
        if conn is None:
            raise RuntimeError("sem conexao com o banco")
        # Triagem por LARGURA da tupla: book=11 (7 + 4 de instrumentacao),
        # tick=14 (9 + 5), agregado=10. A versao foi acrescentada em 20/11/2026
        # e a instrumentacao de latencia no mesmo dia; se estes numeros mudarem
        # sem o SCHEMA mudar junto, a linha nao entra em nenhum grupo e some sem
        # erro — por isso `test_schema_completo` (core/tests/test_schema_insert.py)
        # confere largura da tupla contra numero de colunas do INSERT.
        livros = [r for r in arq if len(r) == 11]
        ticks = [r for r in arq if len(r) == 14]
        ags = [r for r in arq if len(r) == 10]

        # DEDUP ANTES DO COPY (04/12/2026 — achado N3)
        #
        #   `tick` e `book` ganharam UNIQUE natural (ver 01-schema.sql). Sem
        #   esta dedup, a duplicata de um re-poll chega ao COPY e o COPY
        #   INTEIRO falha — perdendo o lote todo, que é pior que duplicar.
        #
        #   Medido no banco antes do índice: book com 27.752 grupos
        #   duplicados por (symbol, ts) — o mesmo snapshot regravado na
        #   reconexão.
        #
        #   Por que não `ON CONFLICT DO NOTHING`: COPY não aceita, e trocar
        #   COPY por INSERT é a regressão que este arquivo já documentou
        #   (144 ms -> 395 ms com 3000 linhas). Dedup custa um `set` em
        #   memória; o passe de I/O continua o mesmo.
        #
        # AS CHAVES (posições na tupla, não nomes):
        #   book : 0=ts 1=symbol 2=lado 3=nivel 4=preco
        #          -> (symbol, ts, lado, nivel, preco)
        #   tick : 1=symbol 2=time_msc 8=t_recv_ns
        #          -> (symbol, time_msc, t_recv_ns)
        #
        # `preco` no book NÃO é enfeite: sem ele, um segundo snapshot no mesmo
        # microssegundo com preço diferente é tratado como duplicata e o dado
        # LEGÍTIMO se perde. Medido num Postgres de teste: 100.0 e 100.9 no
        # mesmo (symbol, ts, lado, nivel) colidiam.
        #
        # Posições vêm da ordem do INSERT em `SCHEMA` acima; o teste
        # `test_n3_dedup_banco.py` lê a chave DAQUI e a aplica sobre linhas
        # geradas por `Gravador.empurra_tick`.
        #
        # CORRIGIDO 05/12/2026: era `(1, 2, 8)`, e o índice 8 é `versao`.
        # `versao` é o hash do código do coletor — IGUAL em toda linha de uma
        # mesma execução. A chave (symbol, time_msc, versao) colapsava todos os
        # negócios do mesmo milissegundo num só. Medido: 3 linhas -> 1, com
        # t_recv_ns 111 e 222 distintos virando uma.
        #
        #   INSERT INTO tick (ts, symbol, time_msc, bid, ask, last, volume,
        #                     lado_inferido, versao, t_recv_ns, ...)
        #                     0    1       2         3    4    5     6
        #                     7              8       9
        #
        # `t_recv_ns` está no 9. É ele que distingue dois negócios no mesmo
        # milissegundo — o motivo de estar na chave natural.
        livros = _sem_repetidos(livros, (1, 0, 2, 3, 4))
        ticks = _sem_repetidos(ticks, (1, 2, 9))

        cur = conn.cursor()
        try:
            # COPY NO LUGAR DE execute_values (02/12/2026, migração psycopg3)
            #
            #   `execute_values` é do psycopg2.extras e NÃO existe no psycopg3.
            #   O substituto óbvio, `executemany`, foi medido e é 8,4x MAIS
            #   LENTO que o atual — migrar com ele seria regressão silenciosa
            #   numa thread que já escreve em lote.
            #
            #   Medido com 3000 linhas de book reais:
            #       psycopg2 execute_values   144,2 ms
            #       psycopg3 executemany      395,7 ms
            #       psycopg3 COPY              47,3 ms   <- 3x mais rapido
            #
            #   COPY também é o único caminho que escala com o lote: o custo
            #   do protocolo some, sobra o parse no servidor.
            #
            #   IMPORTANTE: COPY não aceita SAVEPOINT por linha, mas o
            #   savepoint por DECISÃO logo abaixo continua funcionando — COPY
            #   já terminou quando a decisão é gravada.
            for tabela, linhas in (("book", livros), ("tick", ticks),
                                   ("agregado", ags)):
                if linhas:
                    self._copia(cur, tabela, linhas)
            # DECISAO EM SAVEPOINT PROPRIO. Sem isto, uma decisao malformada
            # abortava a transacao inteira e levava junto os INSERTs de
            # book/tick/agregado do mesmo lote (que NAO sao devolvidos ao
            # buffer no rollback: `arq` ja foi consumido por `_corta()`).
            # O dado de arquivo e o dado caro; a decisao nao pode derrubar ele.
            for ev in decs:
                cur.execute("SAVEPOINT decisao")
                try:
                    self._grava_decisao(cur, ev)
                    cur.execute("RELEASE SAVEPOINT decisao")
                except Exception as e:  # noqa: BLE001
                    cur.execute("ROLLBACK TO SAVEPOINT decisao")
                    self.ultimo_erro = f"decisao descartada: {str(e)[:250]}"
                    log.error("decisao nao gravada (%s): %s",
                              ev.get("evento"), str(e)[:200])
            conn.commit()
            self.ultimo_commit_ns = time.time_ns()
            self.gravados["book"] += len(livros)
            self.gravados["tick"] += len(ticks)
            self.gravados["agregado"] += len(ags)
            self.gravados["decisao"] += len(decs)
            self.ultimo_erro = None
            return len(arq) + len(decs)
        except Exception as e:  # noqa: BLE001
            self.ultimo_erro = str(e)[:300]
            log.error("gravar falhou: %s", self.ultimo_erro)
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                self._derruba()
            # devolve ao buffer (o arquivo respeita o teto; decisao nunca perde)
            if decs:
                with self.lock:
                    self.decisao.extendleft(reversed(decs))
            if arq:
                self._devolve_arquivo(arq)
            return 0
        finally:
            cur.close()

    def _copia(self, cur, tabela: str, linhas) -> None:
        """COPY FROM STDIN das linhas do lote.

        `SCHEMA[tabela]` é um INSERT com `%s` por coluna; daqui só a lista de
        colunas é reaproveitada, extraída uma vez. Montar a string do COPY a
        partir do mesmo INSERT garante que coluna e ordem nunca divergem —
        foi essa divergência que já custou linhas sumindo sem erro.
        """
        colunas = _colunas_do_insert(SCHEMA[tabela])
        with cur.copy(f"COPY {_tabela_do_insert(SCHEMA[tabela], tabela)} "
                      f"({colunas}) FROM STDIN") as cp:
            for linha in linhas:
                cp.write_row(linha)

    def _grava_decisao(self, cur, ev):
        """Uma decisao. Roda dentro de savepoint chamado por `_grava`.

        `trade` e um ROUND TRIP (schema de core/sql/01-schema.sql): a abertura
        fica pendente em memoria em `self._aberto` ate a saida chegar, e so a
        saida escreve a linha.

        Ordem importa: `self._aberto` so e limpo DEPOIS do INSERT dar certo.
        Se a saida falhar, a abertura continua pendente para a proxima.
        """
        if ev.get("evento") == "entrada":
            self._aberto = {
                "aberto_em": datetime.fromtimestamp(ev.get("ts") or time.time()),
                "direcao": ev.get("direcao"),
                "entrada": ev.get("entrada"),
                "alvo": ev.get("alvo"),
                "stop": ev.get("stop"),
                "modo": ev.get("modo"),
            }
            return
        a = self._aberto or {}
        agora = datetime.fromtimestamp(ev.get("ts") or time.time())
        cur.execute(
            "INSERT INTO trade (aberto_em,fechado_em,symbol,modo,direcao,"
            "entrada,saida,alvo,stop,bruto,liq,motivo,duracao_s) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (a.get("aberto_em") or agora, agora,
             self.simbolo, ev.get("modo") or a.get("modo") or "paper",
             ev.get("direcao") if ev.get("direcao") is not None else a.get("direcao"),
             ev.get("entrada") if ev.get("entrada") is not None else a.get("entrada"),
             ev.get("saida"), a.get("alvo"), a.get("stop"),
             ev.get("bruto"), ev.get("pnl"), ev.get("motivo"),
             ev.get("dur")))
        self._aberto = None

    # --------------------------------------------------------------- ciclo
    def _loop(self):
        ult = time.time()
        while not self.parar_ev.is_set():
            self.parar_ev.wait(0.05)
            agora = time.time()
            with self.lock:
                n_arq, n_dec = len(self.arquivo), len(self.decisao)
            tem_lote = (n_arq or n_dec) and (agora - ult >= self.lote_seg
                                             or n_arq + n_dec >= self.lote_max)
            # `ult` DEPOIS DA GRAVAÇÃO — MAS NÃO PELO MOTIVO QUE EU PENSEI
            #   (07/12/2026). A auditoria chamou isto de "defeito A1": `ult`
            #   antes do `_grava` drenaria o buffer em loop quente. MEDI os
            #   dois arranjos lado a lado com gravação de 200 ms e produtor
            #   de 2.500 linhas/s:
            #
            #       ult antes   -> gravacoes=8 cortes=9 cortadas=900
            #       ult depois  -> gravacoes=8 cortes=9 cortadas=900
            #
            #   IDÊNTICOS. O laço está BLOQUEADO dentro do `_grava` durante a
            #   gravação — não há "volta" para tirar outro lote enquanto ela
            #   corre. O A1 não existe, e o teste que escrevi para prová-lo
            #   passava nos dois códigos (removido, para não virar teatro).
            #
            #   O `finally` fica por outro motivo, real e menor: se `_grava`
            #   LEVANTAR, `ult` avança de qualquer forma e o laço não entra
            #   em ciclo de exceção a cada 50 ms. É higiene, não conserto de
            #   perda de dado.
            if tem_lote:
                arq, decs, _ = self._corta()
                try:
                    self._grava(arq, decs)
                finally:
                    ult = time.time()
            elif not n_arq and not n_dec and self.conn is None:
                # banco fora e nada a gravar: tenta de tempos em tempos
                if agora - ult >= 15:
                    ult = agora
                    try:
                        self._conecta()
                    except Exception as e:  # noqa: BLE001
                        self.ultimo_erro = str(e)[:200]
        # drain final no shutdown
        #
        # UMA TENTATIVA POR LOTE, NAO UM REPIQUE INFINITO.
        # `_corta()` saca as linhas antes de `_grava()`; com o banco fora,
        # `_grava()` devolve tudo ao buffer e o `while True` encontra as mesmas
        # linhas outra vez — laco infinito, `parar()` estoura o prazo e o
        # processo so morre no SIGKILL. Medido em 18/11/2026: `parar()` levava
        # 10 s (prazo) e ainda assim "nao terminava".
        # Com o banco fora, o arquivo nao tem para onde ir: desiste e registra.
        # A fila de DECISAO continua sem descarte (politica do arquivo).
        arq, decs, _ = self._corta()
        if arq or decs:
            if self.conn is None:
                try:
                    self._conecta()
                except Exception as e:  # noqa: BLE001
                    self.ultimo_erro = str(e)[:200]
                    log.warning("drain final sem banco: %d linha(s) de arquivo "
                                "nao gravada(s)", len(arq))
                    if decs:
                        with self.lock:
                            self.decisao.extendleft(reversed(decs))
                    return
            self._grava(arq, decs)

    def iniciar(self):
        if self._thread is not None:
            return self
        try:
            self._conecta()
        except Exception as e:  # noqa: BLE001
            # banco fora NAO impede o sinal: segue em buffer
            self.ultimo_erro = str(e)[:200]
            log.warning("banco indisponivel no start (segue em buffer): %s",
                        self.ultimo_erro)
        self.parar_ev.clear()
        self._thread = threading.Thread(target=self._loop, name="gravador", daemon=False)
        self._thread.start()
        return self

    def parar(self, prazo=5.0):
        self.parar_ev.set()
        viva = False
        if self._thread is not None:
            self._thread.join(timeout=prazo)
            viva = self._thread.is_alive()
            if viva:
                # DESISTIU DE ESPERAR (05/12/2026, auditoria de lifecycle)
                #   A referencia NAO pode ser apagada aqui. `daemon=False`
                #   significa que esta thread segura o processo: perdido o
                #   ponteiro, ninguem mais faz `join` e o container so morre
                #   no SIGKILL — perdendo o drain e o dado do buffer.
                #   Manter a referencia deixa o proximo `parar()` (ou o
                #   `finally` do chamador) tentar de novo, e deixa
                #   `is_alive()` visivel de fora.
                log.error("gravador nao terminou em %.1fs — thread segue viva "
                          "(referencia mantida para novo join)", prazo)
            else:
                self._thread = None
        if viva:
            # NAO DERRUBA A CONEXAO POR BAIXO DA THREAD (05/12/2026)
            #   `_derruba()` fecha o socket. Com a thread ainda dentro de um
            #   `COPY`, isso a faz terminar no meio do lote por erro de
            #   conexao — o sintoma errado para o problema errado, e um lote
            #   parcial e pior que um lote atrasado. Quem fecha e o proximo
            #   `parar()` que conseguir encerrar, ou o processo ao sair.
            log.error("conexao mantida aberta: a thread ainda pode estar "
                      "gravando (fechar agora trocaria atraso por erro)")
            return
        self._derruba()

    def stats(self):
        arq, dec = self.tamanho()
        return {
            "buffer": arq,
            "decisoes": dec,
            "descartados": self.descartados,
            "gravados": dict(self.gravados),
            "erro": self.ultimo_erro,
            "conectado": self.conn is not None,
        }


def _sem_senha(d):
    import re
    return re.sub(r"password=\S+", "password=***", re.sub(r"://[^:/]+:[^@]+@", "://***@", d))


def ler_mids_do_dia(dsn_url=None, simbolo=None, limite=200_000):
    """SELECT unico no start para o zigzag ter base. FORA do loop de decisao.

    Mesma query do aquecimento do estrategia.js; aqui ela roda uma vez.
    Devolve [] quando o banco esta fora — o core sobe sem ele.
    """
    try:
        # PSYCOPG 3 (02/12/2026). Leitura pura: `autocommit=True` evita
        # segurar snapshot durante o SELECT longo do aquecimento.
        import psycopg
        conn = psycopg.connect(dsn_url or dsn(), autocommit=True)
        try:
            with conn.cursor() as cur:
                sql = """
                  WITH s AS (
                    SELECT ts, max(CASE WHEN lado=2 THEN preco END) bid,
                               min(CASE WHEN lado=1 THEN preco END) ask
                    FROM book WHERE ts >= current_date GROUP BY ts
                  )
                  SELECT (bid+ask)/2.0 FROM s
                  WHERE bid IS NOT NULL AND ask IS NOT NULL ORDER BY ts DESC LIMIT %s
                """
                cur.execute(sql, (limite,))
                mids = [float(r[0]) for r in cur.fetchall() if r[0] is not None]
            return list(reversed(mids))
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001
        log.warning("sem historico para aquecer: %s", str(e)[:150])
        return []
