import os
import sys
import time

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "python"))

from datetime import datetime  # noqa: E402

from winbookcore.banco import Gravador  # noqa: E402

DSN_MORTO = "host=127.0.0.1 port=1 dbname=nada user=x password=x"

class _Snap:
    ts = datetime(2026, 11, 18, 10, 0, 0)
    ladder = [(2, 172_300, 10), (1, 172_305, 12)]

def test_gravador_parar_termina_com_banco_fora_e_buffer_cheio():
    g = Gravador("WINZ26", dsn_url=DSN_MORTO, lote_seg=0.05)
    g.iniciar()
    try:
        for _ in range(3):
            g.empurra_book(_Snap())
        time.sleep(0.3)
        t0 = time.time()
        g.parar(prazo=8)
        gasto = time.time() - t0
    finally:
        if g._thread is not None:
            g._thread.join(timeout=1)

    assert gasto < 8, f"parar() gastou {gasto:.1f}s (thread nao terminou)"
    assert g._thread is None, "thread do gravador continuou viva"

def test_gravador_parar_termina_com_buffer_vazio():
    g = Gravador("WINZ26", dsn_url=DSN_MORTO, lote_seg=0.05)
    g.iniciar()
    time.sleep(0.2)
    t0 = time.time()
    g.parar(prazo=8)
    assert time.time() - t0 < 8
    assert g._thread is None

def test_gravador_decide_nao_descarta_fila_de_decisao():
    g = Gravador("WINZ26", dsn_url=DSN_MORTO, lote_seg=0.05)
    g.iniciar()
    g.empurra_decisao({"evento": "saida", "direcao": 1, "pnl": 10.0, "ts": 1.0})
    time.sleep(0.2)
    g.parar(prazo=8)
    assert g.descartados == 0
