"""Auditoria da coleta AO VIVO — rodar nos primeiros minutos do pregão.

POR QUE ESTE SCRIPT
    Tudo o que foi construído nas Fases 1–4 depende de dado que o histórico
    NÃO tem:
      - `flags_tick` é 0 em 100% dos 513 mil ticks antigos, então a agressão
        é inferência, não medição;
      - rajadas no mesmo `time_msc` eram perdidas pelo coletor antigo, e não
        há como saber quanto se perdeu;
      - a instrumentação de latência foi ligada agora e nunca rodou em
        mercado real.

    Este script responde, em segundos, se o coletor NOVO está realmente
    produzindo o dado que os motores esperam. Roda contra o banco; não
    precisa do app.

UM TESTE POR PROMESSA
    1. flags_tick > 0            -> a agressão é MEDIDA, não inferida
    2. time_msc repetido         -> rajadas não são mais perdidas
    3. rtt/commit preenchidos    -> a latência é medível
    4. JSON microestrutura       -> o WS publica o motor

CORES DO RESULTADO
    OK    funcionando
    FALHA o contrato foi quebrado — investigar antes de coletar
    AVISO ainda não há dado (ex.: pouco tempo de coleta)

USO
    env -u PYTHONPATH python scripts/auditar_coleta_ao_vivo.py
    env -u PYTHONPATH python scripts/auditar_coleta_ao_vivo.py --minutos 10
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "core", "python"))

SYM_PADRAO = "WINZ26"
DSN_PADRAO = "postgresql://postgres:wbl_local_570402@127.0.0.1:5435/mercado"

TICK_FLAG_BUY = 32
TICK_FLAG_SELL = 64


def _conecta():
    import psycopg2
    dsn = (os.getenv("WBL_RESEARCH_DSN") or os.getenv("DATABASE_URL")
           or DSN_PADRAO)
    return psycopg2.connect(dsn)


def _p(v):
    return "OK   " if v else "FALHA"


def _pct(dados, p):
    if not dados:
        return None
    d = sorted(dados)
    i = min(int(len(d) * p), len(d) - 1)
    return d[i]


def check_flags(cur, sym, desde):
    """1. flags_tick > 0 e distribuição dos bits."""
    cur.execute("""
        select count(*) n,
               count(*) filter (where flags_tick is not null and flags_tick > 0) com_flag,
               count(*) filter (where flags_tick & 32 > 0) buy,
               count(*) filter (where flags_tick & 64 > 0) sell,
               count(*) filter (where (flags_tick & 96) = 96) cross,
               count(*) filter (where (flags_tick & 96) = 0) sem_agressor
        from tick where symbol=%s and ts >= %s""", (sym, desde))
    n, com_flag, buy, sell, cross, sem = cur.fetchone()
    print(f"\n1. FLAGS DE AGRESSÃO")
    print(f"   ticks: {n or 0}")
    if not n:
        print(f"   AVISO sem tick desde {desde:%H:%M:%S}")
        return None
    pct = 100.0 * (com_flag or 0) / n
    print(f"   com flag  : {com_flag or 0} ({pct:.1f}%)  {_p(pct >= 90)}")
    print(f"   BUY (32)  : {buy or 0}")
    print(f"   SELL (64) : {sell or 0}")
    print(f"   cross (96): {cross or 0}   (leilão/direto — lado deve ser 0)")
    print(f"   sem 96    : {sem or 0}   (fallback por preço)")
    if pct < 90:
        print("   -> o servidor não está mandando flag de agressor em quase "
              "tudo; a agressão continua sendo INFERIDA.")
    return pct >= 90


def check_rajada(cur, sym, desde):
    """2. Existe mais de um negócio no mesmo time_msc?"""
    cur.execute("""
        select time_msc, count(*) n from tick
        where symbol=%s and ts >= %s and time_msc is not null
        group by 1 having count(*) > 1
        order by n desc limit 5""", (sym, desde))
    top = cur.fetchall()
    cur.execute("""
        select count(*) from (
          select time_msc from tick where symbol=%s and ts >= %s
          and time_msc is not null group by 1 having count(*) > 1) x""",
                (sym, desde))
    n_ms = cur.fetchone()[0] or 0
    print(f"\n2. RAJADAS NO MESMO time_msc")
    print(f"   time_msc com >1 negócio: {n_ms}  {_p(n_ms > 0)}")
    if top:
        print(f"   maiores rajadas: " +
              ", ".join(f"{ms}ms={n}x" for ms, n in top))
        print("   -> o CursorFita está capturando múltiplos negócios por ms.")
    else:
        print("   AVISO nenhuma rajada ainda. Ou o mercado está parado, ou o")
        print("         coletor está no caminho antigo (symbol_info_tick).")
    return n_ms > 0


def check_latencia(cur, sym, desde):
    """3. rtt_ponte_ns e t_commit_ns - t_recv_ns preenchidos."""
    cur.execute("""
        select rtt_ponte_ns,
               (t_commit_ns - t_recv_ns) as commit_delta
        from tick
        where symbol=%s and ts >= %s
          and rtt_ponte_ns is not null and rtt_ponte_ns > 0""", (sym, desde))
    rows = cur.fetchall()
    print(f"\n3. INSTRUMENTAÇÃO DE LATÊNCIA")
    if not rows:
        print("   AVISO nenhuma linha com rtt_ponte_ns > 0")
        print("         -> o coletor em execução ainda é o ANTIGO.")
        return False
    rtt = [r[0] for r in rows]
    com = [r[1] for r in rows if r[1] is not None]
    print(f"   linhas medidas: {len(rows)}  {_p(len(rows) > 0)}")
    for nome, dados in (("rtt_ponte_ns", rtt), ("commit-recv", com)):
        if not dados:
            continue
        p50, p95, p99 = _pct(dados, .5), _pct(dados, .95), _pct(dados, .99)
        if p50 is None or p95 is None or p99 is None:
            continue
        print(f"   {nome:<14} p50={p50/1e6:>8.2f} ms  "
              f"p95={p95/1e6:>8.2f} ms  p99={p99/1e6:>8.2f} ms  "
              f"max={max(dados)/1e6:>8.2f} ms")
    # RTT acima de 500 ms sugere ponte degradada
    p95 = _pct(rtt, .95)
    ruim = bool(p95 is not None and p95 > 500e6)
    if ruim:
        print("   -> p95 acima de 500 ms: ponte lenta, investigar Wine/CPU.")
    return True


def check_book(cur, sym, desde):
    """Book chegando? Foi o que matou 19/11."""
    cur.execute("""
        select count(distinct date_trunc('second', ts)) from book
        where symbol=%s and ts >= %s""", (sym, desde))
    nb = cur.fetchone()[0] or 0
    cur.execute("""
        select count(distinct date_trunc('second', ts)) from tick
        where symbol=%s and ts >= %s""", (sym, desde))
    nt = cur.fetchone()[0] or 0
    print(f"\n4. BOOK E TICK SIMULTÂNEOS")
    print(f"   segundos com book: {nb} | com tick: {nt}")
    if nb and nt:
        ratio = min(nb, nt) / max(nb, nt)
        print(f"   proporção: {ratio*100:.0f}%  {_p(ratio >= 0.8)}")
        return ratio >= 0.8
    print("   AVISO um dos dois fluxos está vazio")
    return False


def check_ws(porta=8765, timeout=3.0):
    """5. O JSON microestrutura está no frame do WebSocket?"""
    print(f"\n5. PAYLOAD DO WEBSOCKET (:{porta})")
    try:
        import asyncio
        import websockets
    except ImportError:
        print("   AVISO biblioteca `websockets` ausente; pulando.")
        return None

    async def _le():
        uri = f"ws://127.0.0.1:{porta}"
        async with websockets.connect(uri, open_timeout=timeout) as ws:
            msg = await asyncio.wait_for(ws.recv(), timeout=timeout)
            return json.loads(msg)

    try:
        frame = asyncio.run(_le())
    except Exception as e:  # noqa: BLE001
        print(f"   AVISO não consegui ler o WS: {str(e)[:100]}")
        return None

    dados = frame.get("dados", frame)
    m = dados.get("microestrutura")
    if not m:
        print("   FALHA frame sem a chave 'microestrutura'")
        return False
    esperados = {"poc", "vah", "val", "delta_total", "poc_d1", "vah_d1",
                 "val_d1", "poc_d1_virgem", "microprice", "book_skew",
                 "ofi_1s", "ofi_5s", "absorcao", "exaustao"}
    faltando = esperados - set(m)
    print(f"   microestrutura presente  {_p(not faltando)}")
    if faltando:
        print(f"   campos faltando: {sorted(faltando)}")
    print(f"   POC={m.get('poc')}  VAH={m.get('vah')}  VAL={m.get('val')}")
    print(f"   microprice={m.get('microprice')}  skew={m.get('book_skew')}")
    print(f"   ofi_1s={m.get('ofi_1s')}  ofi_5s={m.get('ofi_5s')}")
    print(f"   absorcao={m.get('absorcao')}  exaustao={m.get('exaustao')}")
    return not faltando


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--simbolo", default=SYM_PADRAO)
    ap.add_argument("--minutos", type=int, default=15,
                    help="janela para trás a auditar")
    ap.add_argument("--ws-porta", type=int, default=8765)
    a = ap.parse_args()

    desde = datetime.now() - timedelta(minutes=a.minutos)
    print("=" * 66)
    print(f"AUDITORIA DA COLETA — {a.simbolo}")
    print(f"janela: últimos {a.minutos} min (desde {desde:%H:%M:%S})")
    print("=" * 66)

    cur = _conecta().cursor()
    r = {}
    r["flags"] = check_flags(cur, a.simbolo, desde)
    r["rajada"] = check_rajada(cur, a.simbolo, desde)
    r["latencia"] = check_latencia(cur, a.simbolo, desde)
    r["book"] = check_book(cur, a.simbolo, desde)
    r["ws"] = check_ws(a.ws_porta)

    print("\n" + "=" * 66)
    falhas = [k for k, v in r.items() if v is False]
    avisos = [k for k, v in r.items() if v is None]
    if not falhas:
        print("RESULTADO: nenhum contrato quebrado.")
    else:
        print(f"RESULTADO: {len(falhas)} contrato(s) FALHANDO: {', '.join(falhas)}")
    if avisos:
        print(f"           sem dado suficiente: {', '.join(avisos)}")
    return 0 if not falhas else 1


if __name__ == "__main__":
    raise SystemExit(main())
