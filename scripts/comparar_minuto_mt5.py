from __future__ import annotations

import calendar
import json
import os
import sys
from datetime import datetime

COUNT_MAX = 200_000
TICK_FLAGS_TRADE = 2

def minutos_brt(quando: datetime) -> tuple[int, int]:
    ini = calendar.timegm(quando.timetuple())
    return ini, ini + 60

def _val(t, nome: str, idx: int, default=0.0):
    if isinstance(t, dict):
        return t.get(nome, default)
    try:
        return t[idx]
    except (IndexError, TypeError):
        return default

def do_mt5(raiz, simbolo: str, ini: int, fim: int) -> dict:
    bruto = raiz.exposed_copy_ticks_from(simbolo, ini, COUNT_MAX,
                                         TICK_FLAGS_TRADE)
    ticks = json.loads(bruto) if isinstance(bruto, str) else (bruto or [])

    dentro, fora = [], 0
    for t in ticks:
        ms = int(_val(t, "time_msc", 5, 0) or 0)
        if ms == 0:
            ms = int(_val(t, "time", 0, 0) or 0) * 1000
        if ini * 1000 <= ms < fim * 1000:
            dentro.append(t)
        else:
            fora += 1

    truncou = False
    if len(ticks) >= COUNT_MAX and dentro:
        ultimo_ms = int(_val(dentro[-1], "time_msc", 5, 0) or 0)
        truncou = ultimo_ms < fim * 1000 - 1

    return {
        "registros": len(dentro),
        "msc_distintos": len({int(_val(t, "time_msc", 5, 0) or 0)
                              for t in dentro}),
        "volume_real": sum(float(_val(t, "volume_real", 7, 0) or 0)
                           for t in dentro),
        "recebidos": len(ticks),
        "fora_do_minuto": fora,
        "truncou": truncou,
    }

def do_banco(dsn: str, simbolo: str, ini: int, fim: int) -> dict | None:
    if not dsn:
        return None
    try:
        import psycopg
    except ImportError:
        return {"erro": "psycopg ausente"}

    sql = """
        SELECT count(*) AS registros,
               count(DISTINCT time_msc) AS msc_distintos,
               coalesce(sum(volume), 0) AS volume_soma,
               string_agg(DISTINCT versao, ',') AS versoes
        FROM tick
        WHERE symbol = %s AND time_msc >= %s AND time_msc < %s
    """
    try:
        with psycopg.connect(dsn, connect_timeout=10) as cn, cn.cursor() as cur:
            cur.execute(sql, (simbolo, ini * 1000, fim * 1000))
            r, m, v, vs = cur.fetchone()
            return {"registros": r, "msc_distintos": m,
                    "volume_soma": float(v or 0), "versoes": vs}
    except Exception as e:  # noqa: BLE001
        return {"erro": f"{type(e).__name__}: {e}"}

def _dsn_do_env() -> str:
    caminho = os.environ.get("WBL_ENV", ".env")
    if not os.path.exists(caminho):
        return ""
    senha = ""
    for linha in open(caminho, encoding="utf-8", errors="replace"):
        if linha.startswith("DB_PASSWORD="):
            senha = linha.split("=", 1)[1].strip()
    if not senha:
        return ""
    return ("host=127.0.0.1 port=5435 dbname=mercado user=postgres "
            f"password={senha}")

def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print('uso: comparar_minuto_mt5.py "2026-12-04 11:32" [SIMBOLO] [DSN]')
        return 2

    quando = datetime.strptime(argv[1], "%Y-%m-%d %H:%M")
    simbolo = argv[2] if len(argv) > 2 else "WINZ26"
    dsn = argv[3] if len(argv) > 3 else _dsn_do_env()

    ini, fim = minutos_brt(quando)
    print(f"minuto BRT : {quando:%d/%m %H:%M}")
    print(f"epoch MT5  : {ini} .. {fim}  "
          f"({datetime.utcfromtimestamp(ini):%d/%m %H:%M:%S} UTC)")

    try:
        import rpyc
    except ImportError:
        print("rpyc ausente — rode de dentro do wbl-core.")
        return 1
    try:
        conn = rpyc.connect("127.0.0.1", 18812,
                            config={"sync_request_timeout": 120})
    except OSError as e:
        print(f"PONTE FORA ({e}). MT5 aberto? Fim de semana nao responde.")
        return 3

    try:
        mt5 = do_mt5(conn.root, simbolo, ini, fim)
    except Exception as e:  # noqa: BLE001
        print(f"MT5 falhou: {type(e).__name__}: {e}")
        return 4
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass

    bd = do_banco(dsn, simbolo, ini, fim)

    print(f"\nsimbolo    : {simbolo}")
    print(f"{'':22} {'MT5':>12} {'BANCO':>12} {'dif':>12}")
    print("-" * 60)
    if bd and "erro" not in bd:
        for rot, km, kb in (("registros", "registros", "registros"),
                            ("time_msc distintos", "msc_distintos", "msc_distintos"),
                            ("volume_real / soma", "volume_real", "volume_soma")):
            a, b = mt5[km], bd[kb]
            print(f"{rot:<22} {a:>12,.0f} {b:>12,.0f} {a - b:>+12,.0f}")
        print(f"\nversao no banco: {bd['versoes']}")
    else:
        print(f"MT5: {mt5['registros']} registros, {mt5['msc_distintos']} "
              f"time_msc, volume_real {mt5['volume_real']:,.0f}")
        if bd:
            print(f"banco: indisponivel ({bd.get('erro')})")

    print(f"\nticks recebidos do MT5 : {mt5['recebidos']}")
    print(f"fora do minuto         : {mt5['fora_do_minuto']}  (descartados)")
    if mt5["truncou"]:
        print(f"\n!! TRUNCADO: a resposta veio cheia ({COUNT_MAX}) e o ultimo "
              f"tick ainda esta dentro do minuto. Existe mais dado depois — "
              f"este numero e um PISO, nao o total.")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
