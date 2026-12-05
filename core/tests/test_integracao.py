"""Integracao contra a ponte RPyC real (MT5 aberto).

NAO e parte do suite padrao: exige `MT5_HOST`/`MT5_PORT` apontando para uma
ponte viva. O conftest salta se a ponte nao responder — teste que "passa" sem
dado e pior que teste que falta.

    MT5_HOST=127.0.0.1 MT5_PORT=18812 \\
    DATABASE_URL=postgresql://postgres:mercado_local@127.0.0.1:5435/mercado \\
    python -m pytest tests/test_integracao.py -q -s

O que prova:
    1. `ClienteMT5.book()` le 10 niveis com a semantica do v5 (lado 2 bid
       descendente, lado 1 ask ascendente, bid < ask);
    2. o coletor popula `Estado` e a estrategia enxerga o mid em < 500 ms;
    3. o servidor WS entrega `tipo:"estado"` valido no formato do contrato.js;
    4. o gravador grava book/tick/agregado no Postgres e as linhas contam.
"""
import asyncio
import json
import os
import sys
import time

import pytest

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "python"))

from winbookcore.adaptadores.coletor import Coletor  # noqa: E402
# SessaoA9 é o sucessor do MotorA9 (removido em 01/12/2026).
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.mt5_cliente import ClienteMT5, ErroPonte  # noqa: E402

SIMB = os.getenv("WBL_SIMBOLO", "WINZ26")
HOST = os.getenv("MT5_HOST", "127.0.0.1")
PORTA = int(os.getenv("MT5_PORT", "18812"))
DSN_T = os.getenv("DATABASE_URL") or os.getenv("DSN", "")


def _ponte_ok():
    try:
        c = ClienteMT5(HOST, PORTA, SIMB, com_book=True, timeout=15)
        c.conectar()
        ok = c.book() is not None
        c.fechar()
        return ok
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _ponte_ok(),
    reason=f"ponte MT5 {HOST}:{PORTA} nao responde (MT5 fechado ou sem IPC)")

#: Estes testes falam com a PONTE REAL, em modo `SlaveService`/`Service`.
#: Durante o pregão o `wbl-core` já está conectado nela: duas conexões
#: concorrentes disputam os mesmos handles do MT5 dentro do Wine e o book
#: volta vazio de forma intermitente (medido 23/11/2026: passam isolados,
#: falham na suíte completa com o core rodando).
#:
#: Rodar só com o core parado:
#:     pytest tests/test_integracao.py -m integracao
integracao = pytest.mark.integracao

# PONTE REAL EM CONCORRÊNCIA (23/11/2026)
#   `test_coletor_popula_estado_e_motor_ve_mid` e `test_ws_entrega_estado_valido`
#   abrem um `Coletor` próprio contra a 18812 enquanto o `wbl-core` já está
#   conectado. O MT5 dentro do Wine não atende duas conexões confiáveis ao
#   mesmo tempo: o book volta vazio e o teste falha sem que haja bug.
#   Marcados como `integracao` (ver pytest.ini) para não poluir a suíte.
pytestmark = [pytestmark, integracao]


# ------------------------------------------------------------------ book
def test_book_tem_10_niveis_com_semantica_do_v5():
    c = ClienteMT5(HOST, PORTA, SIMB, com_book=True)
    c.conectar()
    try:
        r = c.book()
        assert r is not None, "book devolveu None"
        bid, ask, ladder = r
        bids = [x for x in ladder if x[0] == 2]
        asks = [x for x in ladder if x[0] == 1]
        assert len(bids) == 5 and len(asks) == 5, f"esperado 5+5, veio {len(bids)}+{len(asks)}"
        assert len(ladder) == 10
        # bid vem do MELHOR para o PIOR (descendente)
        assert bids == sorted(bids, key=lambda t: -t[1])
        # ask do melhor para o pior (ascendente)
        assert asks == sorted(asks, key=lambda t: t[1])
        assert bid == bids[0][1]
        assert ask == asks[0][1]
        assert bid < ask, f"book cruzado: bid={bid} ask={ask}"
        assert all(isinstance(p, int) for _, p, _ in ladder)
        assert all(isinstance(v, int) for _, _, v in ladder)
    finally:
        c.fechar()


def test_tick_tem_campos_do_v5():
    c = ClienteMT5(HOST, PORTA, SIMB)
    c.conectar()
    try:
        t = c.tick()
        assert t is not None
        assert t.time_msc > 0
        assert t.bid > 0 and t.ask >= t.bid
    finally:
        c.fechar()


# --------------------------------------------------------------- coletor
def test_coletor_popula_estado_e_motor_ve_mid():
    """O ponto do desenho: estrategia le MEMORIA, nao banco."""
    col = Coletor(SIMB, HOST, PORTA)
    col.prepara()
    motor = SessaoA9(SIMB)
    motor.ligar("paper")
    col.iniciar()
    try:
        t0 = time.time()
        while time.time() - t0 < 3:
            snap = col.estado.snapshot
            if snap is not None:
                break
            time.sleep(0.02)
        assert col.estado.snapshot is not None, "nenhum snapshot em 3 s"

        lat_ms = (time.time() - t0) * 1000
        # a estrategia consome o snapshot corrente em < 500 ms (alvo do desenho)
        motor.empurra(col.estado.snapshot.mid)
        assert motor.ultimo_mid is not None
        assert lat_ms < 500, f"primeiro snapshot levou {lat_ms:.0f} ms"

        time.sleep(1.0)
        st = col.estado.stats()
        assert st["n_snap"] >= 3, f"so {st['n_snap']} snapshots em ~1,5 s"
        assert col.estado.snapshot.ladder, "ladder vazio"
        # `estado.ladder` saiu (02/12): a fonte única é o próprio snapshot.
        assert len(col.estado.snapshot.ladder_por_nivel()) == 10
        print(f"\n[coletor] {st['n_snap']} snaps, lat med {st['lat_med']} ms "
              f"p95 {st['lat_p95']} ms, mid {col.estado.snapshot.mid}")
    finally:
        col.parar()


# ---------------------------------------------------------- websocket
def test_ws_entrega_estado_valido():
    """Consome o WS com cliente Python e valida o envelope do contrato.js."""
    from winbookcore.cliente_ws import sessao
    from winbookcore.servidor_ws import ServidorWS

    async def cenario():
        col = Coletor(SIMB, HOST, PORTA)
        await asyncio.to_thread(col.prepara)
        col.iniciar()
        motor = SessaoA9(SIMB)
        motor.ligar("paper")

        def provedor():
            snap = col.estado.snapshot
            e = motor.estado()
            if snap is not None:
                motor.empurra(snap.mid)
            return {
                "ts": snap.ts.timestamp() if snap else time.time(),
                "mid": snap.mid if snap else None,
                "ladder": [[l_, p, v]
                           for (l_, p), v in col.estado.snapshot
                           .ladder_por_nivel().items()],
                "zonas": e["zonas"], "pernadas": e["pernadas"],
                "alvo": e["alvo"], "stop": e["stop"], "posicao": e["posicao"],
                "trades": e["trades"], "stats": e["stats"], "sigma": e["sigma"],
            }

        servidor = ServidorWS(provedor, lambda m: {"ok": True}, host="127.0.0.1", porta=8799)
        await servidor.iniciar()
        try:
            recebidos = []
            async with await sessao("ws://127.0.0.1:8799") as ws:
                for _ in range(3):
                    recebidos.append(json.loads(await asyncio.wait_for(ws.recv(), 5)))
                await ws.send(json.dumps({"cmd": "ping"}))
                recebidos.append(json.loads(await asyncio.wait_for(ws.recv(), 5)))
            return recebidos
        finally:
            await servidor.parar()
            await asyncio.to_thread(col.parar)

    msgs = asyncio.run(cenario())
    estados = [m for m in msgs if m.get("tipo") == "estado"]
    assert estados, f"nenhum estado recebido: {msgs}"
    # o PRIMEIRO estado pode chegar antes do primeiro snapshot (mid None):
    # é o handler do WS mandando o que tem na hora da conexão. O contrato
    # está nos campos; o dado vivo é o do último.
    d = [e["dados"] for e in estados if e["dados"].get("mid") is not None][-1]
    for campo in ("ts", "mid", "ladder", "zonas", "pernadas", "alvo", "stop",
                  "posicao", "trades", "stats", "sigma"):
        assert campo in d, f"campo {campo} ausente no contrato"
    assert isinstance(d["ts"], (int, float))
    assert d["mid"] is not None
    assert len(d["ladder"]) == 10
    assert all(len(item) == 3 for item in d["ladder"])
    assert isinstance(d["pernadas"], int)
    assert any(m.get("tipo") == "pong" for m in msgs), "ping nao respondeu pong"
    print(f"\n[ws] {len(estados)} estados, ladder {len(d['ladder'])} niveis, "
          f"mid {d['mid']}, pernadas {d['pernadas']}")


# ----------------------------------------------------------------- banco
@pytest.mark.skipif(not DSN_T, reason="sem DATABASE_URL/DSN para testar o banco")
def test_gravador_persiste_lote_no_postgres():
    import psycopg2
    from winbookcore.banco import Gravador
    from winbookcore.dominio.mercado import Snapshot, Tick

    marca = f"TESTE_INTEG_{int(time.time())}"
    g = Gravador(SIMB, dsn_url=DSN_T, lote_seg=0.5)
    c = ClienteMT5(HOST, PORTA, SIMB, com_book=True)
    c.conectar()
    try:
        g.iniciar()
        for _ in range(3):
            r = c.book()
            if r:
                bid, ask, ladder = r
                from datetime import datetime
                g.empurra_book(Snapshot(datetime.now(), time.time_ns(), bid, ask, ladder),
                               simbolo=marca)
            time.sleep(0.2)
        t = c.tick()
        if t:
            from datetime import datetime
            # PELO ADAPTADOR, como em produção. `banco.Gravador.empurra_tick`
            # lê `tk.sym`, e a entidade de domínio chama `symbol` — a tradução
            # é justamente o trabalho de `_tick_como_gravador`. O teste chamava
            # o Gravador direto com a entidade e morria em
            # `AttributeError: 'Tick' object has no attribute 'sym'`.
            from winbookcore.adaptadores.postgres import _tick_como_gravador
            g.empurra_tick(_tick_como_gravador(
                Tick(datetime.now(), marca, int(t.time_msc), float(t.bid),
                     float(t.ask), float(t.last), float(t.volume_real),
                     0, time.time_ns())))
        time.sleep(1.5)
    finally:
        g.parar()
        c.fechar()

    conn = psycopg2.connect(DSN_T)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*), count(distinct ts) FROM book WHERE symbol=%s", (marca,))
            n_book, snaps = cur.fetchone()
            cur.execute("SELECT count(*) FROM tick WHERE symbol=%s", (marca,))
            n_tick = cur.fetchone()[0]
            cur.execute("DELETE FROM book WHERE symbol=%s", (marca,))
            cur.execute("DELETE FROM tick WHERE symbol=%s", (marca,))
        conn.commit()
    finally:
        conn.close()
    assert n_book == 30, f"esperado 30 linhas de book (3 snaps x 10), veio {n_book}"
    assert snaps == 3, f"esperado 3 timestamps, veio {snaps}"
    assert n_tick >= 1, "nenhum tick gravado"
    print(f"\n[banco] book={n_book} linhas em {snaps} snaps, tick={n_tick}")


# ------------------------------------------------------ seguranca de ordem
def test_real_sem_variavel_nao_envia_ordem():
    """Duas travas: modo real confirmado E MT5_ALLOW_TRADING=1."""
    if os.environ.get("MT5_ALLOW_TRADING") == "1":
        pytest.skip("MT5_ALLOW_TRADING=1 no ambiente; nao testar recusa")
    c = ClienteMT5(HOST, PORTA, SIMB)
    c.conectar()
    try:
        with pytest.raises(ErroPonte, match="MT5_ALLOW_TRADING"):
            c.envia_ordem("entrada", 1, 1, 100_000)
    finally:
        c.fechar()
