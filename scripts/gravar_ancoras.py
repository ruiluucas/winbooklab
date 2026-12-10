from __future__ import annotations

import datetime
import json
import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)
    sys.path.insert(0, os.path.join(RAIZ, "core/python"))

FUSO_BRT = datetime.timezone(datetime.timedelta(hours=-3))

DDL = """CREATE TABLE IF NOT EXISTS sessao_ref (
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
     PRIMARY KEY (symbol, chave_dia))"""

def _conecta():
    import psycopg
    dsn = os.environ.get("DSN")
    if not dsn:
        dsn = os.environ.get("WBL_RESEARCH_DSN") or os.environ.get("DATABASE_URL")
    if not dsn:
        dsn = _dsn_do_env()
    if not dsn:
        raise SystemExit(
            "DSN não definido. Ex.: DSN='host=127.0.0.1 port=5435 "
            "dbname=mercado user=postgres password=...'")
    return psycopg.connect(dsn)

def _dsn_do_env() -> str | None:
    caminho = os.path.join(RAIZ, ".env")
    try:
        with open(caminho, encoding="utf-8") as fh:
            for linha in fh:
                if linha.startswith("DB_PASSWORD="):
                    senha = linha.split("=", 1)[1].strip()
                    if senha:
                        return ("postgresql://postgres:" + senha
                                + "@127.0.0.1:5435/mercado")
    except OSError:
        return None
    return None

def _le_symbol_info(simbolo: str, host="127.0.0.1", porta=18812):
    try:
        import rpyc
    except ImportError:
        return None
    try:
        conn = rpyc.connect(host, porta, config={"sync_request_timeout": 30})
    except OSError:
        return None
    try:
        bruto = conn.root.exposed_symbol_info(simbolo)
    finally:
        conn.close()
    if bruto is None:
        return None
    return json.loads(bruto) if isinstance(bruto, str) else bruto

def _num(info: dict, chave: str):
    if info is None or chave not in info:
        return None
    v = info[chave]
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None

def monta_linha(simbolo: str, info: dict, dia: datetime.date | None = None) -> dict:
    dia = dia or datetime.datetime.now(FUSO_BRT).date()
    return {
        "symbol": simbolo,
        "chave_dia": dia,
        "ajuste": _num(info, "session_price_settlement"),
        "fechamento_anterior": _num(info, "session_close"),
        "abertura": _num(info, "session_open"),
        "limite_min": _num(info, "session_price_limit_min"),
        "limite_max": _num(info, "session_price_limit_max"),
        "volume_sessao": _num(info, "session_volume"),
        "origem": "symbol_info",
    }

def grava(linha: dict) -> bool:
    with _conecta() as con, con.cursor() as cur:
        cur.execute(DDL)
        cur.execute("""
            INSERT INTO sessao_ref (
                symbol, chave_dia, ajuste, fechamento_anterior, abertura,
                limite_min, limite_max, volume_sessao, coletado_em, origem)
            VALUES (%(symbol)s, %(chave_dia)s, %(ajuste)s,
                    %(fechamento_anterior)s, %(abertura)s, %(limite_min)s,
                    %(limite_max)s, %(volume_sessao)s, now(), %(origem)s)
            ON CONFLICT (symbol, chave_dia) DO UPDATE SET
                ajuste               = EXCLUDED.ajuste,
                fechamento_anterior  = EXCLUDED.fechamento_anterior,
                abertura             = EXCLUDED.abertura,
                limite_min           = EXCLUDED.limite_min,
                limite_max           = EXCLUDED.limite_max,
                volume_sessao        = EXCLUDED.volume_sessao,
                coletado_em          = now(),
                origem               = EXCLUDED.origem
        """, linha)
    return True

def ultimas(n: int = 10) -> list[dict]:
    with _conecta() as con, con.cursor() as cur:
        cur.execute(DDL)
        cur.execute("""
            SELECT symbol, chave_dia, ajuste, fechamento_anterior, abertura,
                   limite_min, limite_max, coletado_em, origem
            FROM sessao_ref ORDER BY chave_dia DESC LIMIT %s""", (n,))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

def principal() -> int:
    simbolo = os.environ.get("WBL_SIMBOLO", "WINZ26")
    print(f"lendo symbol_info({simbolo}) pela ponte…", flush=True)
    info = _le_symbol_info(simbolo)
    if info is None:
        print("  ponte não respondeu (ou não expõe symbol_info).")
        print("  Nada gravado. As âncoras do pregão corrente seguem ausentes.")
        return 2

    linha = monta_linha(simbolo, info)
    print(f"  ajuste               = {linha['ajuste']}")
    print(f"  fechamento anterior  = {linha['fechamento_anterior']}")
    print(f"  abertura             = {linha['abertura']}")
    print(f"  limites              = {linha['limite_min']} … {linha['limite_max']}")

    if linha["ajuste"] is None and linha["fechamento_anterior"] is None:
        print("  ATENÇÃO: a ponte respondeu mas SEM os campos de sessão.")
        print("  Provável ponte antiga — reiniciar a ponte carrega o código novo.")
        return 3

    grava(linha)
    print(f"  gravado em sessao_ref para {linha['chave_dia']}")
    return 0

if __name__ == "__main__":
    raise SystemExit(principal())
