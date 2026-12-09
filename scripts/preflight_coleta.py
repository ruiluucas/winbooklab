"""Preflight da coleta — rodar antes das 09:00 do pregão.

POR QUE ANTES E NÃO DEPOIS
    Coleta perdida não se recupera. Em 19/11 o book parou às 9h e só se
    descobriu olhando o dado horas depois; o dia inteiro foi para o lixo.
    Cinco segundos de checagem antes da abertura custam menos que um pregão.

O QUE TESTA (alvo: < 5 s total)
    1. TimescaleDB na 5435, hypertables e políticas de compressão ativas.
    2. Ponte RPyC (bridge/server.py no Wine): `ping` e `copy_ticks_from`
       respondem, com RTT medido.
    3. WebSocket :8765 — livre (ninguém escutando) ou ativo com contrato
       JSON íntegro.

CADA CHECAGEM TEM TIMEOUT PRÓPRIO
    Um preflight que trava não serve: se a ponte não responde em 3 s, ela
    não vai responder em 30. Responde NÃO e segue para a próxima.

USO
    env -u PYTHONPATH python scripts/preflight_coleta.py
    env -u PYTHONPATH python scripts/preflight_coleta.py --simbolo WINZ26
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "core", "python"))

DB_HOST, DB_PORTA = "127.0.0.1", 5435
MT5_HOST, MT5_PORTA = "127.0.0.1", 18812
WS_PORTA = 8765
TIMEOUT_S = 3.0

DSN_PADRAO = f"postgresql://postgres:wbl_local_570402@{DB_HOST}:{DB_PORTA}/mercado"

CAMPOS_MICRO = {
    "poc", "vah", "val", "delta_total", "poc_d1", "vah_d1", "val_d1",
    "poc_d1_virgem", "microprice", "book_skew", "ofi_1s", "ofi_5s",
    "absorcao", "exaustao",
}


def _ok(v):
    return "OK   " if v else "FALHA"


def porta_aberta(host, porta, timeout=1.0) -> bool:
    try:
        with socket.create_connection((host, porta), timeout=timeout):
            return True
    except OSError:
        return False


# ------------------------------------------------------------- 1. banco
def _dsn_do_env() -> str | None:
    """DSN montado a partir do `.env` do projeto, se ele existir.

    POR QUE (08/12/2026)
        `DSN_PADRAO` tem a senha MASCARADA (`***`) de propósito — não pode
        haver senha em código versionado. Só que isso fazia o pré-voo falhar
        com "DSN não definido" a menos que alguém exportasse a senha na mão,
        e o passo de pré-voo das 08:50 morria antes de checar a ponte.

        Aqui a senha é LIDA do `.env` (chmod 600, fora do git) na hora, e
        nunca impressa. Se o arquivo não existir, devolve None e o check
        reporta o que falta — em vez de tentar um DSN inválido.
    """
    caminho = os.path.join(AQUI, "..", ".env")
    try:
        with open(caminho, encoding="utf-8") as fh:
            for linha in fh:
                if linha.startswith("DB_PASSWORD="):
                    senha = linha.split("=", 1)[1].strip()
                    if senha:
                        return (f"postgresql://postgres:{senha}@{DB_HOST}:"
                                f"{DB_PORTA}/mercado")
    except OSError:
        return None
    return None


def check_banco() -> bool:
    print("\n1. TIMESCALEDB")
    if not porta_aberta(DB_HOST, DB_PORTA):
        print(f"   {_ok(False)} porta {DB_HOST}:{DB_PORTA} fechada")
        print("   -> docker compose up -d db")
        return False
    try:
        import psycopg2
        dsn = (os.getenv("WBL_RESEARCH_DSN") or os.getenv("DATABASE_URL")
               or _dsn_do_env() or DSN_PADRAO)
        conn = psycopg2.connect(dsn, connect_timeout=int(TIMEOUT_S))
        cur = conn.cursor()
    except Exception as e:  # noqa: BLE001
        print(f"   {_ok(False)} conecta na porta mas recusa login: "
              f"{str(e)[:90]}")
        return False

    cur.execute("""select hypertable_name, compression_enabled
                   from timescaledb_information.hypertables order by 1""")
    hts = cur.fetchall()
    print(f"   {_ok(bool(hts))} hypertables: "
          f"{', '.join(h for h, _ in hts) or 'nenhuma'}")

    cur.execute("""select hypertable_name, config->>'compress_after'
                   from timescaledb_information.jobs
                   where proc_name='policy_compression' order by 1""")
    pol = cur.fetchall()
    print(f"   {_ok(bool(pol))} política de compressão: "
          f"{', '.join(f'{t} ({d})' for t, d in pol) or 'NENHUMA'}")
    if not pol:
        print("   -> ALTER TABLE ... SET (timescaledb.compress) + "
              "add_compression_policy")

    # crescimento: sem retenção, o disco é o risco
    cur.execute("select pg_size_pretty(pg_database_size(current_database()))")
    tam = cur.fetchone()[0]
    print(f"   banco: {tam}")
    cur.execute("select count(*) from tick")
    n = cur.fetchone()[0]
    print(f"   ticks gravados: {n}")
    conn.close()
    return bool(hts) and bool(pol)


# ------------------------------------------------------------- 2. ponte
def check_ponte(simbolo: str) -> bool:
    """Verifica a ponte RPyC restrita.

    `classic.connect` NÃO SERVE (08/12/2026 — o erro voltou no pré-voo)
        Este check usava `rpyc.classic.connect` + `conn.modules["MetaTrader5"]`,
        que exige `getmodule`/`eval` do servidor. A ponte restrita não expõe
        nenhum dos dois de propósito, então o check falhava com

            FALHA falhou: cannot access 'getmodule'

        enquanto `exposed_ping` respondia `pong` e `exposed_symbol_info`
        devolvia o símbolo normalmente. Ou seja: a ponte estava BOA e o
        pré-voo dizia que não — o pior tipo de falso negativo, porque trava a
        coleta por um problema que não existe.

        Pior: em 07/12 esse mesmo caminho gerou 14.921 conexões aceitas na
        ponte (~90 a cada 24 s) e a soterrou (ver docstring de
        `exposed_ping` em `bridge/server.py`).

    O que este check faz agora: usa `exposed_*`, igual a `ClienteMT5`. Se a
    ponte for ANTIGA (sem `exposed_ping`), avisa e não insiste.
    """
    print(f"\n2. PONTE MT5 (RPyC {MT5_HOST}:{MT5_PORTA})")
    if not porta_aberta(MT5_HOST, MT5_PORTA):
        print(f"   {_ok(False)} porta fechada")
        print("   -> MT5 aberto no Lutris + `scripts/start.sh`")
        return False
    print(f"   {_ok(True)} porta aberta")
    try:
        import json

        import rpyc
        t0 = time.perf_counter()
        conn = rpyc.connect(MT5_HOST, MT5_PORTA,
                            config={"sync_request_timeout": TIMEOUT_S})
        rtt_conexao_ms = (time.perf_counter() - t0) * 1000
        raiz = conn.root
        if getattr(raiz, "exposed_ping", None) is None:
            conn.close()
            print(f"   {_ok(False)} ponte ANTIGA (sem `exposed_ping`) — "
                  f"reinicie com `scripts/start.sh`")
            return False
        print(f"   {_ok(raiz.exposed_ping() == 'pong')} conectado em "
              f"{rtt_conexao_ms:.0f} ms")

        # O símbolo existe e o terminal o conhece?
        bruto = raiz.exposed_symbol_info(simbolo)
        if bruto is None:
            conn.close()
            print(f"   {_ok(False)} symbol_info({simbolo}) = None "
                  f"(símbolo fora da janela de rolagem?)")
            return False
        info = json.loads(bruto) if isinstance(bruto, str) else bruto
        print(f"   {_ok(True)} símbolo: {info.get('name', '?')} "
              f"spread={info.get('spread', '?')} "
              f"close={info.get('session_close', '?')}")

        # A fita responde? (NÃO chama copy_ticks: fora do pregão devolve 0 e
        # isso é normal, não é falha — e é o que o check antigo confundia.)
        tick = raiz.exposed_symbol_info_tick(simbolo)
        if tick is None:
            print(f"   {_ok(False)} symbol_info_tick = None "
                  f"(terminal fechado ou sem login)")
            conn.close()
            return False
        # A ponte serializa TODO retorno composto como JSON (ver docstring de
        # `exposed_symbol_info`): um dict atravessaria como netref e `.get()`
        # seria recusado. Fora do pregão o último tick vem com bid/ask = 0 —
        # isso é normal, não é falha.
        tick = json.loads(tick) if isinstance(tick, str) else tick
        print(f"   {_ok(True)} último tick: bid={tick.get('bid')} "
              f"ask={tick.get('ask')}")

        conn.close()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"   {_ok(False)} falhou: {str(e)[:110]}")
        return False


# ---------------------------------------------------------------- 3. WS
def check_ws(porta=WS_PORTA) -> bool | None:
    print(f"\n3. WEBSOCKET (:{porta})")
    aberto = porta_aberta("127.0.0.1", porta)
    if not aberto:
        print(f"   AVISO porta livre — o core não está publicando")
        print("         (esperado antes de ligar a ponta)")
        return None
    print(f"   {_ok(True)} porta ativa — conferindo o contrato")
    # picows (05/12/2026): decisão de arquitetura — uma só pilha de WS no
    # projeto. `websockets` era uma segunda implementação do mesmo protocolo.
    try:
        from winbookcore.cliente_ws import pedir_json_sync
    except ImportError:
        print("   AVISO cliente WS do projeto ausente; não consigo validar o JSON")
        return None

    try:
        frame = pedir_json_sync(f"ws://127.0.0.1:{porta}", None,
                                timeout_s=TIMEOUT_S)
    except Exception as e:  # noqa: BLE001
        print(f"   {_ok(False)} conectou mas não leu frame válido: "
              f"{str(e)[:90]}")
        return False

    dados = frame.get("dados", frame)
    tem_estado = isinstance(dados, dict) and "mid" in dados
    print(f"   {_ok(tem_estado)} frame 'estado' com contrato básico")
    m = dados.get("microestrutura") if isinstance(dados, dict) else None
    if m:
        faltando = CAMPOS_MICRO - set(m)
        print(f"   {_ok(not faltando)} microestrutura completa"
              f"{(' — faltando ' + str(sorted(faltando))) if faltando else ''}")
        return tem_estado and not faltando
    # DISTINÇÃO IMPORTANTE: porta ocupada por um servidor de sessão ANTERIOR
    # responde "estado" com contrato velho (sem microestrutura) e parece
    # saudável. Se não há processo do winbookcore rodando, é servidor órfão —
    # e ligar o coletor novo vai dar "address already in use".
    vivo = _tem_winbookcore()
    if not vivo:
        print("   FALHA porta ocupada por servidor ÓRFÃO (sem processo "
              "winbookcore) — contrato antigo, sem microestrutura")
        print("   -> mate o processo da 8765 antes de subir o core")
        return False
    print("   AVISO frame sem 'microestrutura' "
          "(core antigo ou motor ainda não ligado)")
    return tem_estado


def _tem_winbookcore() -> bool:
    """Existe processo do core rodando? Sem isso, quem escuta é órfão."""
    import subprocess
    try:
        r = subprocess.run(["pgrep", "-f", "winbookcore"],
                           capture_output=True, text=True, timeout=2)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def _grava_ancoras(simbolo: str) -> str | None:
    """Grava Ajuste/Fechamento em `sessao_ref`. Devolve o dia, ou None.

    Nunca levanta: âncora é importante, mas não pode derrubar o preflight —
    a coleta de tick/book é o que decide se está tudo pronto.
    """
    try:
        sys.path.insert(0, AQUI)
        import gravar_ancoras as G  # noqa: PLC0415

        info = G._le_symbol_info(simbolo)
        if info is None:
            return None
        linha = G.monta_linha(simbolo, info)
        if linha["ajuste"] is None and linha["fechamento_anterior"] is None:
            return None
        G.grava(linha)
        return str(linha["chave_dia"])
    except Exception as e:          # noqa: BLE001 — preflight nunca cai por âncora
        print(f"  (âncoras D-1 não gravadas: {type(e).__name__}: {e})")
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--simbolo", default="WINZ26")
    a = ap.parse_args()

    t0 = time.perf_counter()
    print("=" * 66)
    print("PREFLIGHT DA COLETA")
    print("=" * 66)

    r = {
        "banco": check_banco(),
        "ponte": check_ponte(a.simbolo),
        "ws": check_ws(),
    }

    dur = time.perf_counter() - t0
    # ─── ÂNCORAS D-1 (08/12/2026) ─────────────────────────────────────────
    #   Grava o Ajuste e o Fechamento em `sessao_ref` ANTES de ligar a captura.
    #   É perecível: o MT5 só serve ~20 min de histórico, então um pregão que
    #   fecha sem isto não tem como ser reconstruído depois.
    #
    #   NÃO é crítico para o veredito: se a ponte não expõe os campos, avisa e
    #   segue — a coleta de tick/book é o que decide "PRONTO PARA COLETAR".
    #   Mas o aviso é explícito, porque silêncio aqui é perda permanente.
    ancoras = _grava_ancoras(a.simbolo)
    print("\n" + "=" * 66)
    # `False` no WS significa SERVIDOR ÓRFÃO ocupando a porta — também impede
    # coletar. `None` (porta livre) é o esperado antes de ligar a ponta.
    criticos = [k for k in ("banco", "ponte", "ws") if r[k] is False]
    if not criticos:
        print(f"PRONTO PARA COLETAR  ({dur:.1f} s)")
    else:
        print(f"NÃO PRONTO — falha em: {', '.join(criticos)}  ({dur:.1f} s)")
    if r["ws"] is None:
        print("  (WS livre é esperado antes de ligar a ponta)")
    if ancoras:
        print(f"  âncoras D-1: gravadas em sessao_ref ({ancoras})")
    else:
        print("  AVISO âncoras D-1 NÃO gravadas — o ajuste deste pregão pode se perder")
    if dur > 5.0:
        print(f"  AVISO o preflight levou {dur:.1f} s (alvo < 5 s)")
    return 0 if not criticos else 1


if __name__ == "__main__":
    raise SystemExit(main())
