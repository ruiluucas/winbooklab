"""Smoke: o `main.py` SOBE de verdade contra a ponte falsa e serve o WS.

POR QUE ISTO NÃO É REDUNDANTE COM OS OUTROS TESTES
    Os testes de unidade passam com dublês; este sobe o processo real, com
    `main.py`, `infra.wiring`, o coletor de verdade e o servidor WebSocket de
    verdade. Foi ele que pegou o bug `Tick.sym` — a entidade de domínio chama
    o campo `symbol`, e o gravador legado lia `.sym`. Nenhum teste de camada
    isolaria isso, porque só aparece na COSTURA (adaptador ↔ código provado).

    cd core && python -m pytest tests/test_boot.py -q -s
"""
import asyncio
import json
import os
import socket
import subprocess
import sys
import time

import pytest

AQUI = os.path.dirname(__file__)
CORE = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)

from ponte_falsa import PonteFalsa  # noqa: E402

pytest.importorskip("websockets")
import websockets  # noqa: E402


def _porta_livre() -> int:
    """Porta efêmera do SO: dois testes em paralelo não brigam pelo mesmo número."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


PORTA_PONTE = _porta_livre()
PORTA_WS = _porta_livre()

pytestmark = pytest.mark.skipif(
    not os.path.exists(os.path.join(CORE, "main.py")), reason="sem main.py")


def _livre(porta):
    try:
        with socket.create_connection(("127.0.0.1", porta), 0.2):
            return False
    except OSError:
        return True


@pytest.mark.skipif(not _livre(PORTA_PONTE), reason=f"porta {PORTA_PONTE} ocupada")
@pytest.mark.skipif(not _livre(PORTA_WS), reason=f"porta {PORTA_WS} ocupada")
def test_main_sobe_serve_estado_e_nao_morre_com_banco_fora():
    """Processo real: ponte falsa + sem DSN (banco fora) + WS servindo."""
    ponte = PonteFalsa(porta=PORTA_PONTE, preco=172_000.0).iniciar()
    env = dict(os.environ,
               MT5_HOST="127.0.0.1", MT5_PORT=str(PORTA_PONTE),
               WBL_WS_HOST="127.0.0.1", WBL_WS_PORT_CONTAINER=str(PORTA_WS),
               LOG_LEVEL="INFO")
    # banco fora de propósito: o desenho diz que o sinal continua sem ele
    env.pop("DATABASE_URL", None)
    env.pop("DSN", None)
    env["DSN"] = "host=127.0.0.1 port=1 dbname=nada user=x password=x"

    log = open("/tmp/wbl_boot_test.log", "w")
    proc = subprocess.Popen([sys.executable, "main.py"], cwd=CORE, env=env,
                            stdout=log, stderr=subprocess.STDOUT)
    try:
        t0 = time.time()
        while time.time() - t0 < 30:
            if proc.poll() is not None:
                pytest.fail("core morreu cedo:\n" + open("/tmp/wbl_boot_test.log").read()[-2000:])
            if not _livre(PORTA_WS):
                break
            time.sleep(0.3)
        assert not _livre(PORTA_WS), "WS nao abriu em 30 s"

        async def cenario():
            out = {"estados": [], "acks": [], "pong": False}
            async with websockets.connect(f"ws://127.0.0.1:{PORTA_WS}") as ws:
                for _ in range(6):
                    m = json.loads(await asyncio.wait_for(ws.recv(), 10))
                    if m.get("tipo") == "estado":
                        out["estados"].append(m["dados"])
                await ws.send(json.dumps({"cmd": "ligar", "modo": "real"}))
                out["acks"].append(json.loads(await asyncio.wait_for(ws.recv(), 10)))
                await ws.send(json.dumps({"cmd": "ping"}))
                for _ in range(3):
                    m = json.loads(await asyncio.wait_for(ws.recv(), 10))
                    if m.get("tipo") == "pong":
                        out["pong"] = True
                        break
            return out

        out = asyncio.run(cenario())
        assert out["estados"], "nenhum estado no WS"
        d = out["estados"][-1]
        for campo in ("ts", "mid", "ladder", "zonas", "pernadas", "alvo", "stop",
                      "posicao", "trades", "stats", "sigma"):
            assert campo in d, f"campo {campo} ausente no contrato"
        assert d["mid"] is not None, "coletor nao entregou mid"
        assert len(d["ladder"]) == 10, f"ladder {len(d['ladder'])} niveis"
        assert isinstance(d["ts"], float) and isinstance(d["pernadas"], int)
        assert out["acks"][0]["ok"] is False, "servidor aceitou real sem CONFIRMO"
        assert out["pong"], "ping nao respondeu pong"
        # e o processo continua vivo apesar do banco fora
        assert proc.poll() is None, "core morreu com o banco fora"
        print(f"\n[boot] mid={d['mid']} ladder={len(d['ladder'])} "
              f"pernadas={d['pernadas']} modo={d['modo']}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        log.close()
        ponte.parar()
    assert proc.returncode in (0, -15, 143), f"shutdown sujo: {proc.returncode}"
