"""Pipeline completo com ponte falsa + Postgres real.

Prova o desenho de ponta a ponta SEM MT5 aberto:

    ponte RPyC falsa --> Coletor (2 threads) --> Estado --> SessaoA9
                                                        --> ServidorWS (cliente Python)
                                                        --> Gravador --> Postgres

O que NAO prova: o MT5 de verdade (ver tests/test_integracao.py, que roda
quando a ponte real esta viva). O que prova: todo o codigo do core, incluindo
serializacao RPyC e escrita no banco.

    cd core && python -m pytest tests/test_pipeline.py -q -s
"""
import asyncio
import json
import os
import sys
import time

import pytest

# MARCADO `lento` (03/12/2026) — medido em --durations=50.
#   Este arquivo consome tempo por ESPERA (sleep/timeout/subprocesso)
#   ou por laço O(n^2) provando a mesma propriedade muitas vezes.
#   Continua rodando por padrão; o marker só permite a suíte rápida:
#       pytest -m "not lento"
pytestmark = pytest.mark.lento

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "python"))
sys.path.insert(0, AQUI)

from ponte_falsa import PonteFalsa  # noqa: E402
from winbookcore.banco import Gravador  # noqa: E402
from winbookcore.adaptadores.coletor import Coletor  # noqa: E402
# SessaoA9 é o sucessor do MotorA9 (removido em 01/12/2026).
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.servidor_ws import ServidorWS, valida_modo  # noqa: E402

SIMB = "WINZ26"


def _porta_livre():
    """Porta efemera: portas fixas colidiam entre arquivos de teste em paralelo
    e com execucoes anteriores que ainda nao morreram (OSError: Address in use)."""
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def porta_fake():
    return _porta_livre()


@pytest.fixture(scope="module")
def ponte(porta_fake):
    p = PonteFalsa(porta=porta_fake, preco=172_000.0).iniciar()
    yield p
    p.parar()


@pytest.fixture
def coletor(ponte, porta_fake):
    c = Coletor(SIMB, "127.0.0.1", porta_fake)
    c.prepara()
    c.iniciar()
    yield c
    c.parar()


# --------------------------------------------------------------- coletor
def test_coletor_le_book_de_10_niveis_da_ponte(coletor):
    t0 = time.time()
    while coletor.estado.snapshot is None and time.time() - t0 < 3:
        time.sleep(0.02)
    snap = coletor.estado.snapshot
    assert snap is not None
    assert len(snap.ladder) == 10
    assert snap.bid < snap.ask
    assert snap.mid == (snap.bid + snap.ask) / 2
    # `estado.ladder` saiu (02/12): fonte única é o snapshot.
    assert len(coletor.estado.snapshot.ladder_por_nivel()) == 10
    print(f"\n[coletor] primeiro snapshot em {(time.time()-t0)*1000:.0f} ms, mid {snap.mid}")


def test_coletor_pollea_a_cerca_de_100ms(coletor):
    time.sleep(1.2)
    n = coletor.estado.n_snap
    # 1,2 s a 10 Hz = ~12; aceita folga larga (maquina carregada)
    assert 5 <= n <= 30, f"{n} snapshots em 1,2 s"
    st = coletor.estado.stats()
    print(f"\n[coletor] {n} snaps em 1,2 s | lat med {st['lat_med']} ms p95 {st['lat_p95']} ms")
    assert st["n_tick"] >= 1


def test_latencia_do_estado_em_memoria_e_microssegundos(coletor):
    """O ponto do desenho: estrategia le da memoria, nao do banco."""
    time.sleep(0.5)
    motor = SessaoA9(SIMB)
    motor.ligar("paper")
    t0 = time.perf_counter()
    for _ in range(200):
        snap = coletor.estado.snapshot
        motor.empurra(snap.mid)
    us = (time.perf_counter() - t0) / 200 * 1e6
    print(f"\n[latencia] {us:.1f} us por leitura de mid da memoria")
    assert us < 500, f"leitura levou {us:.0f} us"


def test_estrategia_enxerga_zonas_do_dado_vivo(coletor):
    time.sleep(1.5)
    motor = SessaoA9(SIMB)
    motor.ligar("paper")
    for _ in range(100):
        snap = coletor.estado.snapshot
        if snap:
            motor.empurra(snap.mid)
            motor.passo()
        time.sleep(0.01)
    e = motor.estado()
    assert e["mid"] is not None
    assert isinstance(e["zonas"], list)
    assert e["pernadas"] >= 0
    print(f"\n[estrategia] mid {e['mid']} zonas {len(e['zonas'])} pernadas {e['pernadas']}")


# ------------------------------------------------------------------- WS
def test_ws_entrega_estado_e_aceita_comandos(coletor):
    from winbookcore.cliente_ws import sessao

    async def cenario():
        motor = SessaoA9(SIMB)

        def provedor():
            snap = coletor.estado.snapshot
            e = motor.estado()
            if snap:
                motor.empurra(snap.mid)
            return {
                "ts": snap.ts.timestamp() if snap else time.time(),
                "mid": snap.mid if snap else None,
                # Usa o `snap` já capturado acima. Reler `estado.snapshot` aqui
                # era o padrão de leitura dupla que a remoção de
                # `estado.ladder` foi feita para eliminar: dois instantes
                # diferentes no mesmo dict.
                "ladder": ([[l, p, v] for (l, p), v in
                            snap.ladder_por_nivel().items()]
                           if snap else []),
                "zonas": e["zonas"], "pernadas": e["pernadas"],
                "alvo": e["alvo"], "stop": e["stop"], "posicao": e["posicao"],
                "trades": e["trades"], "stats": e["stats"], "sigma": e["sigma"],
            }

        def cmd(msg):
            ok, modo, motivo = valida_modo(msg)
            if not ok:
                return {"ok": False, "msg": motivo}
            return motor.ligar(modo, msg.get("confirmacao")) if msg.get("cmd") == "ligar" else motor.parar()

        porta = _porta_livre()
        srv = ServidorWS(provedor, cmd, host="127.0.0.1", porta=porta)
        await srv.iniciar()
        try:
            out = {"estados": [], "acks": []}
            async with await sessao(f"ws://127.0.0.1:{porta}") as ws:
                for _ in range(4):
                    m = json.loads(await asyncio.wait_for(ws.recv(), 5))
                    if m.get("tipo") == "estado":
                        out["estados"].append(m["dados"])
                await ws.send(json.dumps({"cmd": "ligar", "modo": "real"}))
                out["acks"].append(json.loads(await asyncio.wait_for(ws.recv(), 5)))
                await ws.send(json.dumps({"cmd": "ligar", "modo": "real",
                                          "confirmacao": "CONFIRMO"}))
                out["acks"].append(json.loads(await asyncio.wait_for(ws.recv(), 5)))
            return out
        finally:
            await srv.parar()

    out = asyncio.run(cenario())
    assert out["estados"], "nenhum estado recebido"
    d = out["estados"][-1]
    for campo in ("ts", "mid", "ladder", "zonas", "pernadas", "alvo", "stop",
                  "posicao", "trades", "stats", "sigma"):
        assert campo in d, campo
    assert len(d["ladder"]) == 10
    assert all(len(x) == 3 for x in d["ladder"])
    assert isinstance(d["pernadas"], int)
    assert isinstance(d["ts"], float)
    # servidor RECUSA real sem confirmacao e aceita com CONFIRMO
    assert out["acks"][0]["ok"] is False, out["acks"][0]
    assert out["acks"][1]["ok"] is True, out["acks"][1]
    print(f"\n[ws] {len(out['estados'])} estados, ladder {len(d['ladder'])}; "
          f"real sem confirmacao -> {out['acks'][0]['msg']}")


def test_ws_push_tem_cadencia_de_100ms(coletor):
    from winbookcore.cliente_ws import sessao

    async def cenario():
        def provedor():
            snap = coletor.estado.snapshot
            return {"ts": time.time(), "mid": snap.mid if snap else None,
                    "ladder": [], "zonas": [], "pernadas": 0, "alvo": None,
                    "stop": None, "posicao": None, "trades": [], "stats": {},
                    "sigma": None}

        porta = _porta_livre()
        srv = ServidorWS(provedor, lambda m: {"ok": True}, host="127.0.0.1", porta=porta)
        await srv.iniciar()
        try:
            stamps = []
            async with await sessao(f"ws://127.0.0.1:{porta}") as ws:
                t0 = time.time()
                while time.time() - t0 < 1.0:
                    await asyncio.wait_for(ws.recv(), 2)
                    stamps.append(time.time())
            return stamps
        finally:
            await srv.parar()

    stamps = asyncio.run(cenario())
    assert len(stamps) >= 5, f"so {len(stamps)} frames em 1 s"
    gaps = [(b - a) * 1000 for a, b in zip(stamps, stamps[1:])]
    med = sorted(gaps)[len(gaps) // 2]
    print(f"\n[ws] {len(stamps)} frames/s, gap mediano {med:.0f} ms")
    assert 70 <= med <= 160, f"cadencia fora do alvo: {med:.0f} ms"


# ---------------------------------------------------------------- banco
@pytest.fixture
def dsn():
    d = os.getenv("DATABASE_URL") or os.getenv("DSN")
    if not d:
        pytest.skip("sem DATABASE_URL/DSN")
    return d


def test_gravador_grava_lote_e_conta(coletor, dsn):
    import psycopg2

    marca = f"PIPE_{int(time.time()*1000)}"
    g = Gravador(SIMB, dsn_url=dsn, lote_seg=0.5)
    g.iniciar()
    try:
        time.sleep(0.2)
        for _ in range(5):
            snap = coletor.estado.snapshot
            if snap:
                g.empurra_book(snap, simbolo=marca)
            time.sleep(0.15)
        time.sleep(1.2)
    finally:
        g.parar()

    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*), count(distinct ts), count(distinct nivel) "
                        "FROM book WHERE symbol=%s", (marca,))
            n, snaps, niveis = cur.fetchone()
            cur.execute("DELETE FROM book WHERE symbol=%s", (marca,))
        conn.commit()
    finally:
        conn.close()
    assert n > 0, "nada gravado"
    assert n % 10 == 0, f"{n} linhas nao e multiplo de 10"
    assert niveis <= 10
    assert snaps >= 1
    print(f"\n[banco] {n} linhas de book, {snaps} snapshots, {niveis} niveis - apagadas")


def test_gravador_nao_bloqueia_quando_banco_cai(dsn):
    """Banco ruim: produtor nao pode travar. Buffer tem teto e descarta."""
    from winbookcore.dominio.mercado import Snapshot
    from datetime import datetime

    g = Gravador(SIMB, dsn_url="postgresql://x:y@127.0.0.1:1/nada", lote_seg=0.2)
    g.iniciar()
    try:
        t0 = time.perf_counter()
        for _ in range(2000):
            g.empurra_book(Snapshot(datetime.now(), time.time_ns(), 100, 105,
                                    [(2, 100, 1), (1, 105, 1)]))
        dur = time.perf_counter() - t0
        st = g.stats()
        assert dur < 2.0, f"produtor bloqueou: {dur:.2f}s"
        assert st["erro"] is not None          # banco certamente falhou
        assert st["conectado"] is False or st["erro"]
        print(f"\n[banco-off] 2000 snapshots em {dur*1000:.0f} ms, erro registrado")
    finally:
        g.parar()


def test_buffer_respeita_teto():
    """Teto de linhas: o mais antigo sai, o contador registra o descarte."""
    from winbookcore.dominio.mercado import Snapshot
    from datetime import datetime

    g = Gravador(SIMB, dsn_url="postgresql://x:y@127.0.0.1:1/nada", teto=50)
    snap = Snapshot(datetime.now(), time.time_ns(), 100, 105,
                    [(2, 100, 1), (1, 105, 1)])
    for _ in range(100):
        g.empurra_book(snap)
    arq, _ = g.tamanho()
    assert arq == 50, arq
    assert g.descartados == 150, g.descartados


# ------------------------------------------------- regressao: lote perdido
def test_lote_unico_nao_e_perdido(dsn):
    """REGRESSAO: `_corta()` sacava o lote antes de decidir gravar.

    Com uma unica linha e intervalo de lote ainda nao vencido, `tem_lote` era
    False e a linha ja tinha saido do buffer — sumia sem erro, sem descarte.
    Medido antes do fix: 1 linha enviada, buffer 0, gravados 0, banco 0.
    """
    import psycopg2
    from datetime import datetime

    marca = f"REG_LOTE_{int(time.time()*1000)}"
    g = Gravador(marca, dsn_url=dsn, lote_seg=0.5)
    g.iniciar()
    try:
        g.empurra_agregado({"ts": int(time.time()) - 5, "bid": 1.0, "ask": 2.0,
                            "mid": 1.5, "nivel_bid": 3.0, "nivel_ask": 4.0,
                            "vol_bid": 5, "vol_ask": 6, "n_snap": 7})
        time.sleep(1.5)
        assert g.stats()["gravados"]["agregado"] == 1, g.stats()
    finally:
        g.parar()

    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM book_seg WHERE symbol=%s", (marca,))
            n = cur.fetchone()[0]
            cur.execute("DELETE FROM book_seg WHERE symbol=%s", (marca,))
        conn.commit()
    finally:
        conn.close()
    assert n == 1, f"linha unica sumiu: {n} no banco"
