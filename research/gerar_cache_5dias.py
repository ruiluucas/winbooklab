from __future__ import annotations

"""Cache unico (parquet) dos 5 pregoes do WINZ26 (08,09,10,11,14/12/2026).

SOMENTE DADO BRUTO/LIMPO. Nao calcula retorno, PnL, IS, beta_CKS nem
qualquer relacao com estrategia. O unico calculo derivado e' a mascara de
lacunas > GAP_ALERTA_S (sanitizacao.py) e o lado_valido das flags.

Fonte: TimescaleDB `mercado` em 127.0.0.1:5435 (senha em .env, DB_PASSWORD).
1 conexao sequencial por dia, leitura por cursor por streaming (fetchmany),
sem carregar o dia inteiro na memoria de uma vez.

--------------------------------------------------------------------------------
SCHEMA DO PARQUET (research/cache/win_YYYYMMDD.parquet), 1 arquivo por dia
  O arquivo tem DOIS ROW GROUPS, um por objeto de dados, com o schema
  UNIFICADO (a uniao das colunas; as colunas do outro grupo ficam NULL):
    row group 0 -> TICKS      (n_ticks linhas)
    row group 1 -> SNAPSHOTS  (n_snaps linhas)
  Leia pelo indice do grupo (`pq.ParquetFile(p).read_row_group(0/1)`) e
  fique com as colunas listadas em FileMetaData:
    schema_ticks  = nomes do grupo 0
    schema_snaps  = nomes do grupo 1
  `read_row_group(i).schema` mostra todas as colunas (uniao); as NULL do
  outro grupo estao vazias e devem ser ignoradas. Nao ha coluna de
  alinhamento tick->snap: alinhe por tempo com ts_ns (int64, ns desde a
  epoch UTC) + searchsorted.

  GRUPO 0 -- TICKS (colunas, ordem exata):
    ts_ns         int64   -- ts do tick em ns desde a epoch UTC (monotonico
                             nao-decrescente, ORDER BY ts do banco)
    last          float64 -- preco do ultimo negocio (raw, sem filtro)
    vol           float64 -- volume do tick (raw)
    flags_tick    int32   -- flags MT5/B3 (bit 8=LAST,16=VOLUME,32=BUY,64=SELL)
    lado_valido   bool    -- (flags_tick & 96) IN (32, 64): lado inferivel
                             pelas flags sem usar o preco
    bid           float64 -- bid do tick (raw; sentinela -1.0 onde NULL)
    ask           float64 -- ask do tick (raw; sentinela -1.0 onde NULL)

  GRUPO 1 -- SNAPSHOTS L2 (colunas, ordem exata):
    ts_ns         int64   -- ts do snapshot em ns UTC (monotonico nao-decrescente)
    n_linhas      int16   -- linhas do snapshot no banco: 20 (normal) ou 19
                             (4 snapshots ruins: 3 em 10/12, 1 em 14/12)
    bid_px_0..bid_px_9   float64 (10 col) -- preco BID nivel 0..9,
                             preco DECRESCENTE; nivel 0 = melhor bid
    bid_qty_0..bid_qty_9 float64 (10 col) -- volume BID nivel 0..9
    ask_px_0..ask_px_9   float64 (10 col) -- preco ASK nivel 0..9,
                             preco CRESCENTE; nivel 0 = melhor ask
                             (no banco: lado=1, nivel=10+k)
    ask_qty_0..ask_qty_9 float64 (10 col) -- volume ASK nivel 0..9
    gap_apos      bool    -- True se o intervalo ATE o proximo snapshot e'
                             > GAP_ALERTA_S (3.0 s) entre ticks; ultimo
                             snapshot sempre False. Mascara de lacunas:
                             gap de tick (t_a, t_b) marca o snapshot cujo
                             ts cai em [t_a, t_b) -- o ultimo antes da lacuna.
    gap_antes     bool    -- True se o intervalo DESDE o snapshot anterior e'
                             > GAP_ALERTA_S; primeiro snapshot sempre False.
    nivel_ausente int32   -- bitmask: bit k (0..9) = nivel BID k sem linha no
                             banco; bit k+10 = nivel ASK k sem linha; 0 nos
                             snapshots de 20 linhas.

  Onde o banco nao tem a linha (n_linhas==19), preco e volume do nivel
  ausente ficam 0.0 (mesma convencao de D._book_arrays) e o bit do nivel
  fica em nivel_ausente.

  Metadados do arquivo (FileMetaData, dict string->string):
    dia, symbol, n_ticks, n_snaps, gap_alerta_s, grupo_0, grupo_1,
    schema_ticks, schema_snaps, origem, recorte.

  Sem recorte de janela: o parquet guarda o dia INTEIRO como no banco.
  O recorte (SOD_LO/SOD_HI etc.) e' responsabilidade do consumidor.

--------------------------------------------------------------------------------
Uso: env -u PYTHONPATH .venv/bin/python research/gerar_cache_5dias.py [--forca]
Saida: research/cache/win_YYYYMMDD.parquet (5 arquivos) e
       research/cache/validacao_cache.json (contagens vs saude_coleta).
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import sanitizacao as S  # noqa: E402

CACHE = os.path.join(RAIZ, "research", "cache")
VALIDACAO = os.path.join(CACHE, "validacao_cache.json")
DIAS = S.DIAS_PADRAO
LOTE = 4096
TZ_B3 = dt.timezone(dt.timedelta(hours=-3))
NS = 1_000_000_000

# Contagens de referencia em research/saude_coleta_2026-12-21.md (08..14/12).
ESPERADO = {
    "2026-12-08": {"ticks": 1438634, "snaps": 231444, "nao20": 0},
    "2026-12-09": {"ticks": 1170347, "snaps": 228062, "nao20": 0},
    "2026-12-10": {"ticks": 1078694, "snaps": 153330, "nao20": 3},
    "2026-12-11": {"ticks": 671167, "snaps": 148614, "nao20": 0},
    "2026-12-14": {"ticks": 739005, "snaps": 189413, "nao20": 1},
}


def caminho(dia: str) -> str:
    return os.path.join(CACHE, "win_%s.parquet" % dia.replace("-", ""))


def _corte(dia: str) -> tuple[dt.datetime, dt.datetime]:
    base = dt.datetime.strptime(dia, "%Y-%m-%d").replace(tzinfo=TZ_B3)
    return base, base + dt.timedelta(days=1)


def _ns_epoch(ts: dt.datetime) -> int:
    """Epoch ns UTC de datetime tz-aware, em inteiros (sem float)."""
    d = ts - dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
    return (d.days * 86400 + d.seconds) * NS + d.microseconds * 1000


def _sentinelas(vals) -> list[float]:
    return [-1.0 if v is None else float(v) for v in vals]


def _num(v, default: float = 0.0) -> float:
    return default if v is None else float(v)


def _nomes_ticks() -> list[str]:
    return ["ts_ns", "last", "vol", "flags_tick", "lado_valido", "bid", "ask"]


def _nomes_snaps() -> list[str]:
    nomes = ["ts_ns", "n_linhas"]
    for lado in ("bid", "ask"):
        nomes += [f"{lado}_px_{k}" for k in range(10)]
        nomes += [f"{lado}_qty_{k}" for k in range(10)]
    return nomes + ["gap_apos", "gap_antes", "nivel_ausente"]


def _tipos() -> dict[str, pa.DataType]:
    t: dict[str, pa.DataType] = {
        "ts_ns": pa.int64(), "last": pa.float64(), "vol": pa.float64(),
        "flags_tick": pa.int32(), "lado_valido": pa.bool_(),
        "bid": pa.float64(), "ask": pa.float64(),
        "n_linhas": pa.int16(), "gap_apos": pa.bool_(),
        "gap_antes": pa.bool_(), "nivel_ausente": pa.int32()}
    for lado in ("bid", "ask"):
        for campo in ("px", "qty"):
            for k in range(10):
                t[f"{lado}_{campo}_{k}"] = pa.float64()
    return t


def schema_unico() -> pa.Schema:
    """Schema unificado dos 2 grupos (colunas em ordem: ticks + snaps)."""
    t = _tipos()
    nomes = _nomes_ticks() + [n for n in _nomes_snaps() if n != "ts_ns"]
    return pa.schema([(n, t[n]) for n in nomes])


def schema_ticks() -> pa.Schema:
    t = _tipos()
    return pa.schema([(n, t[n]) for n in _nomes_ticks()])


def schema_snaps() -> pa.Schema:
    t = _tipos()
    return pa.schema([(n, t[n]) for n in _nomes_snaps()])


def _lado_valido(flags: np.ndarray) -> np.ndarray:
    """(flags & 96) IN (32, 64) -> lado inferivel pelas flags."""
    f = flags.astype(np.int32) & (S.TICK_FLAG_BUY | S.TICK_FLAG_SELL)
    return (f == S.TICK_FLAG_BUY) | (f == S.TICK_FLAG_SELL)


def _monta_ticks(blocos: dict[str, list]) -> pa.Table:
    flags = np.asarray(blocos["flg"], dtype=np.int32)
    dados = {
        "ts_ns": np.asarray(blocos["ts"], dtype=np.int64),
        "last": np.asarray(blocos["last"], dtype=np.float64),
        "vol": np.asarray(blocos["vol"], dtype=np.float64),
        "flags_tick": flags,
        "lado_valido": _lado_valido(flags),
        "bid": np.asarray(blocos["bid"], dtype=np.float64),
        "ask": np.asarray(blocos["ask"], dtype=np.float64),
    }
    return pa.table({k: dados[k] for k in _nomes_ticks()})


def le_ticks_stream(cur, dia: str, lote: int = LOTE) -> pa.Table:
    """Ticks do dia por streaming (fetchmany) e ORDER BY ts."""
    ini, fim = _corte(dia)
    cur.execute("""
        SELECT ts, last, volume, flags_tick, bid, ask
        FROM tick
        WHERE ts >= %s AND ts < %s
        ORDER BY ts
    """, (ini, fim))
    b = {"ts": [], "last": [], "vol": [], "flg": [], "bid": [], "ask": []}
    while True:
        rows = cur.fetchmany(lote)
        if not rows:
            break
        b["ts"] += [_ns_epoch(r[0]) for r in rows]
        b["last"] += [_num(r[1]) for r in rows]
        b["vol"] += [_num(r[2]) for r in rows]
        b["flg"] += [int(r[3] or 0) for r in rows]
        b["bid"] += _sentinelas(r[4] for r in rows)
        b["ask"] += _sentinelas(r[5] for r in rows)
    return _monta_ticks(b)


def _preenche_no_molde(mat: np.ndarray, lado: int, nivel: int,
                       preco: float, qtd: float) -> None:
    """Escreve um nivel no molde (40,): 0..9 bid_px, 10..19 bid_qty,
    20..29 ask_px, 30..39 ask_qty."""
    k = int(nivel)
    if lado == 2 and 0 <= k < 10:
        col = k
    elif lado == 1 and 10 <= k < 20:
        col = 20 + (k - 10)
    else:
        return
    mat[col] = float(preco)
    mat[col + 10] = float(qtd)


def le_book_stream(cur, dia: str) -> pa.Table:
    """Snapshots do book por streaming (fetchmany); vetor denso (n, 40)."""
    ini, fim = _corte(dia)
    cur.execute("""
        SELECT ts, lado, nivel, preco, volume
        FROM book
        WHERE ts >= %s AND ts < %s
        ORDER BY ts, lado, nivel
    """, (ini, fim))
    bts: list[int] = []
    nlin: list[int] = []
    mats: list[np.ndarray] = []
    atual: np.ndarray | None = None
    n_atual, t_atual = 0, -1
    while True:
        rows = cur.fetchmany(LOTE * 5)
        if not rows:
            break
        for ts, lado, nivel, preco, qtd in rows:
            t = _ns_epoch(ts)
            if t != t_atual:
                if atual is not None:
                    bts.append(t_atual)
                    nlin.append(n_atual)
                    mats.append(atual)
                atual = np.zeros(40, dtype=np.float64)
                n_atual, t_atual = 0, t
            n_atual += 1
            _preenche_no_molde(atual, int(lado), int(nivel),
                               _num(preco), _num(qtd))
    if atual is not None:
        bts.append(t_atual)
        nlin.append(n_atual)
        mats.append(atual)
    return monta_snaps(np.asarray(bts, dtype=np.int64),
                       np.asarray(nlin, dtype=np.int16),
                       np.asarray(mats, dtype=np.float64).reshape(-1, 40))


def _gaps(bts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mascaras gap_apos (ate o proximo) e gap_antes (desde o anterior)."""
    n = len(bts)
    depois = np.zeros(n, dtype=bool)
    antes = np.zeros(n, dtype=bool)
    if n > 1:
        grande = (np.diff(bts) / float(NS)) > S.GAP_ALERTA_S
        depois[:-1] = grande
        antes[1:] = grande
    return depois, antes


def _mascara_ausente(nlin: np.ndarray, mats: np.ndarray) -> np.ndarray:
    """Bitmask (n,) int32 dos niveis sem linha; 0 nos snapshots de 20 linhas.

    Layout de `mats` (40 colunas): 0..9 bid_px, 10..19 bid_qty,
    20..29 ask_px, 30..39 ask_qty. Nivel k (0..9) = BID k, bit k;
    nivel k+10 = ASK k, bit k+10. Um nivel conta como sem linha quando
    preco e qty do mesmo nivel sao ambos 0.0.
    """
    out = np.zeros(len(nlin), dtype=np.int32)
    for i in np.where(nlin != 20)[0]:
        vazio = mats[i] == 0.0
        mask = 0
        for k in range(10):
            if vazio[k] and vazio[10 + k]:
                mask |= 1 << k
            if vazio[20 + k] and vazio[30 + k]:
                mask |= 1 << (k + 10)
        out[i] = mask
    return out


def monta_snaps(bts: np.ndarray, nlin: np.ndarray, mats: np.ndarray) -> pa.Table:
    """Vetor denso (n, 40) -> tabela do grupo snapshots + gaps."""
    dados = {"ts_ns": bts, "n_linhas": nlin}
    for j, nome in enumerate(_nomes_snaps()[2:-3]):
        dados[nome] = mats[:, j]
    depois, antes = _gaps(bts)
    dados["gap_apos"] = depois
    dados["gap_antes"] = antes
    dados["nivel_ausente"] = _mascara_ausente(nlin, mats)
    return pa.table({k: dados[k] for k in _nomes_snaps()})


def _meta(dia: str, n_tk: int, n_sn: int) -> dict[str, str]:
    return {
        "dia": dia, "symbol": "WINZ26",
        "n_ticks": str(n_tk), "n_snaps": str(n_sn),
        "gap_alerta_s": str(S.GAP_ALERTA_S),
        "grupo_0": "ticks", "grupo_1": "snapshots",
        "schema_ticks": ",".join(_nomes_ticks()),
        "schema_snaps": ",".join(_nomes_snaps()),
        "origem": "mercado@127.0.0.1:5435",
        "recorte": "nenhum (dia inteiro; janela e' do consumidor)",
    }


def _pada(tab: pa.Table, schema: pa.Schema) -> pa.Table:
    """Preenche com NULL as colunas ausentes para o schema unificado."""
    cols = {f.name: (tab[f.name] if f.name in tab.schema.names
                     else pa.nulls(tab.num_rows, type=f.type))
            for f in schema}
    return pa.table(cols, schema=schema)


def _escreve(alvo: str, dia: str, ticks: pa.Table, snaps: pa.Table) -> None:
    """Parquet com 2 row groups (schema unificado) e metadados do dia.

    Um row group por objeto: writer.write_table(..., row_group_size=N) com
    N=n_linhas do bloco (sem o padrao 1 MiB que fragmentaria grupo > 1 MiB).
    """
    schema = schema_unico().with_metadata(_meta(
        dia, ticks.num_rows, snaps.num_rows))
    tk = _pada(ticks, schema)
    sn = _pada(snaps, schema)
    with pq.ParquetWriter(alvo, schema, compression="zstd") as w:
        w.write_table(tk, row_group_size=max(tk.num_rows, 1))
        w.write_table(sn, row_group_size=max(sn.num_rows, 1))


def _le_grupo(pf: pq.ParquetFile, i: int, nomes: list[str]) -> pa.Table:
    t = pf.read_row_group(i)
    return t.select([n for n in nomes if n in t.schema.names])


def valida_arquivo(alvo: str, dia: str) -> dict:
    """Rele o parquet e confere contagens/ordem/gaps contra ESPERADO.

    Le por `read_row_groups` (row groups contiguos do dia) e pega so as
    colunas do grupo (as do outro grupo sao NULL no schema unificado).
    """
    pf = pq.ParquetFile(alvo)
    meta = pf.schema_arrow.metadata or {}
    n_rg = pf.num_row_groups
    g0 = pf.read_row_group(0).select(_nomes_ticks())
    g1 = pf.read_row_group(n_rg - 1).select(_nomes_snaps())
    tk, sn = g0.column("ts_ns").to_numpy(), g1.column("ts_ns").to_numpy()
    nl = g1.column("n_linhas").to_numpy()
    gaps = g1.column("gap_apos").to_numpy(zero_copy_only=False)
    exp = ESPERADO[dia]
    return {
        "dia": dia, "n_ticks": g0.num_rows, "n_snaps": g1.num_rows,
        "esperado_ticks": exp["ticks"], "esperado_snaps": exp["snaps"],
        "bate_ticks": g0.num_rows == exp["ticks"],
        "bate_snaps": g1.num_rows == exp["snaps"],
        "snaps_nao20": int((nl != 20).sum()),
        "esperado_nao20": exp["nao20"],
        "ts_ticks_mono": bool(np.all(np.diff(tk) >= 0)),
        "ts_snaps_mono": bool(np.all(np.diff(sn) >= 0)),
        "gap_apos": int(np.sum(gaps.astype(bool))),
        "bytes": os.path.getsize(alvo),
        "meta_grupos": [meta.get(b"grupo_0", b"").decode(),
                        meta.get(b"grupo_1", b"").decode()],
    }


def gera_dia(dia: str, con, forca: bool = False) -> dict:
    """Gera (ou reaproveita) o parquet do dia; devolve status em dict."""
    alvo = caminho(dia)
    if os.path.exists(alvo) and not forca:
        info = valida_arquivo(alvo, dia)
        info["reaproveitado"] = True
        return info
    cur = con.cursor()
    t0 = time.time()
    ticks = le_ticks_stream(cur, dia)
    snaps = le_book_stream(cur, dia)
    cur.close()
    os.makedirs(CACHE, exist_ok=True)
    _escreve(alvo, dia, ticks, snaps)
    info = valida_arquivo(alvo, dia)
    info["reaproveitado"] = False
    info["t_ger_s"] = round(time.time() - t0, 1)
    return info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--forca", action="store_true", help="regerar tudo")
    ap.add_argument("--dias", nargs="*", default=None)
    args = ap.parse_args(argv)
    dias = list(args.dias or DIAS)
    os.makedirs(CACHE, exist_ok=True)
    t0 = time.time()
    resultado = []
    import psycopg2
    con = psycopg2.connect(S._dsn())
    for dia in dias:
        info = gera_dia(dia, con, forca=args.forca)
        resultado.append(info)
        tag = "reuso" if info["reaproveitado"] else "gerado"
        print(f"{dia}: {tag} ticks={info['n_ticks']} snaps={info['n_snaps']} "
              f"nao20={info['snaps_nao20']} mono={info['ts_ticks_mono']}/"
              f"{info['ts_snaps_mono']} gaps={info['gap_apos']} "
              f"MB={info['bytes'] / 1e6:.1f}", flush=True)
    con.close()
    total_s = round(time.time() - t0, 1)
    with open(VALIDACAO, "w") as fh:
        json.dump({"tempo_s": total_s, "dias": resultado}, fh,
                  ensure_ascii=False, indent=1)
    ok = all(x["bate_ticks"] and x["bate_snaps"] for x in resultado)
    print(f"validacao: {'OK' if ok else 'DIVERGENCIA'}  tempo={total_s}s "
          f"-> {VALIDACAO}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
