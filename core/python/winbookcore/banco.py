from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from datetime import datetime

log = logging.getLogger("core.banco")

DSN_PADRAO = "postgresql://postgres:senha@db:5432/mercado"
LOTE_SEG = 0.1
LOTE_MAX = 500
TETO_LINHAS = 200_000

def _tabela_do_insert(insert: str, fallback: str) -> str:
    import re
    m = re.search(r"INSERT\s+INTO\s+(\w+)", insert, re.IGNORECASE)
    return m.group(1) if m else fallback

def _colunas_do_insert(insert: str) -> str:
    import re
    m = re.search(r"\(([^)]+)\)\s*VALUES", insert, re.IGNORECASE)
    if not m:
        raise ValueError(f"INSERT sem lista de colunas: {insert[:60]}")
    return m.group(1)

def _sem_repetidos(linhas: list, chave: tuple[int, ...]) -> list:
    vistos = set()
    saida = []
    for r in linhas:
        try:
            k = tuple(r[i] for i in chave)
        except (IndexError, TypeError):
            saida.append(r)
            continue
        if k in vistos:
            continue
        vistos.add(k)
        saida.append(r)
    return saida

SCHEMA = {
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
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS t_ponte_ns bigint",
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS t_commit_ns bigint",
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS rtt_ponte_ns bigint",
    "ALTER TABLE tick ADD COLUMN IF NOT EXISTS flags_tick integer",
    "ALTER TABLE book ADD COLUMN IF NOT EXISTS t_recv_ns bigint",
    "ALTER TABLE book ADD COLUMN IF NOT EXISTS t_ponte_ns bigint",
    "ALTER TABLE book ADD COLUMN IF NOT EXISTS t_commit_ns bigint",
    "ALTER TABLE book ADD COLUMN IF NOT EXISTS rtt_ponte_ns bigint",
    """CREATE TABLE IF NOT EXISTS cobertura (
         symbol text NOT NULL PRIMARY KEY,
         ultimo_s bigint NOT NULL,
         atualizado_em timestamptz NOT NULL DEFAULT now(),
         versao text)""",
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
    """CREATE TABLE IF NOT EXISTS book_seg (
         ts timestamptz NOT NULL, symbol text NOT NULL, bid double precision,
         ask double precision, mid double precision, nivel_bid double precision,
         nivel_ask double precision, vol_bid double precision,
         vol_ask double precision, n_snap integer)""",
    "CREATE INDEX IF NOT EXISTS book_seg_sym_ts_idx ON book_seg (symbol, ts DESC)",
    "ALTER TABLE book_seg ADD COLUMN IF NOT EXISTS n_snap integer",
    "ALTER TABLE book_seg ADD COLUMN IF NOT EXISTS vol_bid double precision",
    "ALTER TABLE book_seg ADD COLUMN IF NOT EXISTS vol_ask double precision",
    "ALTER TABLE book_seg ALTER COLUMN nivel_bid TYPE double precision",
    "ALTER TABLE book_seg ALTER COLUMN nivel_ask TYPE double precision",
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

def _classe_falha(msg: str) -> str:
    m = msg.lower()
    if "deadlock" in m:
        return "erro"
    if "already exists" in m or "duplicate" in m:
        return "ruido"
    return "aviso"

DDL_INDICES_UNICOS = [
    "CREATE UNIQUE INDEX IF NOT EXISTS tick_natural_uidx "
    "ON tick (symbol, time_msc, t_recv_ns, ts)",
    "CREATE UNIQUE INDEX IF NOT EXISTS book_natural_uidx "
    "ON book (symbol, ts, lado, nivel, preco)",
]

def _cria_indices_unicos(cur) -> list[tuple[int, str]]:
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
    return (os.getenv("DATABASE_URL") or os.getenv("DSN") or DSN_PADRAO).strip()

def _sqlite(d):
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
        self._aberto = None
        from winbookcore.versao import versao_coletor
        self.versao = versao_coletor()

    def empurra_book(self, snap, simbolo=None):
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

    def _conecta(self):
        import psycopg

        self.conn = psycopg.connect(_sqlite(self.dsn))
        self.conn.autocommit = False
        try:
            cur_sc = self.conn.cursor()
            cur_sc.execute("SET synchronous_commit = off")
            self.conn.commit()
            cur_sc.close()
        except Exception as e:  # noqa: BLE001
            self.ultimo_erro = f"synchronous_commit off recusado: {str(e)[:120]}"
        cur = self.conn.cursor()
        falhas = []
        try:
            for i, cmd in enumerate(DDL_COMANDOS):
                try:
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
        falhas_idx = _cria_indices_unicos(self.conn.cursor())
        self.conn.commit()
        if falhas_idx:
            log.error("índices naturais NÃO criados (dado duplicado antigo?) — "
                      "a duplicata continua possível: %s",
                      "; ".join(f"[{i}] {m}" for i, m in falhas_idx))
        if falhas:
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

    def _corta(self):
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
                if decs:
                    with self.lock:
                        self.decisao.extendleft(reversed(decs))
                if arq:
                    self._devolve_arquivo(arq)
                return 0
        conn = self.conn
        if conn is None:
            raise RuntimeError("sem conexao com o banco")
        livros = [r for r in arq if len(r) == 11]
        ticks = [r for r in arq if len(r) == 14]
        ags = [r for r in arq if len(r) == 10]

        livros = _sem_repetidos(livros, (1, 0, 2, 3, 4))
        ticks = _sem_repetidos(ticks, (1, 2, 9))

        cur = conn.cursor()
        try:
            for tabela, linhas in (("book", livros), ("tick", ticks),
                                   ("agregado", ags)):
                if linhas:
                    self._copia(cur, tabela, linhas)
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
            if decs:
                with self.lock:
                    self.decisao.extendleft(reversed(decs))
            if arq:
                self._devolve_arquivo(arq)
            return 0
        finally:
            cur.close()

    def _copia(self, cur, tabela: str, linhas) -> None:
        colunas = _colunas_do_insert(SCHEMA[tabela])
        with cur.copy(f"COPY {_tabela_do_insert(SCHEMA[tabela], tabela)} "
                      f"({colunas}) FROM STDIN") as cp:
            for linha in linhas:
                cp.write_row(linha)

    def _grava_decisao(self, cur, ev):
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

    def _loop(self):
        ult = time.time()
        while not self.parar_ev.is_set():
            self.parar_ev.wait(0.05)
            agora = time.time()
            with self.lock:
                n_arq, n_dec = len(self.arquivo), len(self.decisao)
            tem_lote = (n_arq or n_dec) and (agora - ult >= self.lote_seg
                                             or n_arq + n_dec >= self.lote_max)
            if tem_lote:
                arq, decs, _ = self._corta()
                try:
                    self._grava(arq, decs)
                finally:
                    ult = time.time()
            elif not n_arq and not n_dec and self.conn is None:
                if agora - ult >= 15:
                    ult = agora
                    try:
                        self._conecta()
                    except Exception as e:  # noqa: BLE001
                        self.ultimo_erro = str(e)[:200]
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
                log.error("gravador nao terminou em %.1fs — thread segue viva "
                          "(referencia mantida para novo join)", prazo)
            else:
                self._thread = None
        if viva:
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
    try:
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
