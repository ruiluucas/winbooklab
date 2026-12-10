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

pytest.importorskip("picows")
from winbookcore.cliente_ws import sessao  # noqa: E402

_entregues: set[int] = set()

def _porta_livre() -> int:
    for _tentativa in range(40):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            porta = s.getsockname()[1]
        if porta in _entregues:
            continue
        try:
            with socket.socket() as chk:
                chk.bind(("127.0.0.1", porta))
            _entregues.add(porta)
            return porta
        except OSError:
            continue
    raise RuntimeError("não achei porta livre em 40 tentativas")

PORTA_PONTE = _porta_livre()
PORTA_WS = _porta_livre()

pytestmark = [
    pytest.mark.lento,
    pytest.mark.skipif(
        not os.path.exists(os.path.join(CORE, "main.py")), reason="sem main.py"),
]

def _livre(porta):
    try:
        with socket.create_connection(("127.0.0.1", porta), 0.2):
            return False
    except OSError:
        return True

@pytest.mark.skipif(not _livre(PORTA_PONTE), reason=f"porta {PORTA_PONTE} ocupada")
@pytest.mark.skipif(not _livre(PORTA_WS), reason=f"porta {PORTA_WS} ocupada")
def test_main_sobe_serve_estado_e_nao_morre_com_banco_fora():
    ponte = PonteFalsa(porta=PORTA_PONTE, preco=172_000.0).iniciar()
    env = dict(os.environ,
               MT5_HOST="127.0.0.1", MT5_PORT=str(PORTA_PONTE),
               WBL_WS_HOST="127.0.0.1", WBL_WS_PORT_CONTAINER=str(PORTA_WS),
               LOG_LEVEL="INFO",
               WBL_FILTRO_SESSAO="aberto")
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
            async with await sessao(f"ws://127.0.0.1:{PORTA_WS}") as ws:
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
                      "posicao", "trades", "stats", "sigma", "ponte"):
            assert campo in d, f"campo {campo} ausente no contrato"
        assert d["mid"] is not None, "coletor nao entregou mid"
        assert d["ponte"] is True, d.get("ponte")
        assert d["ativo"] is True
        assert d["modo"] == "paper", d.get("modo")
        assert len(d["ladder"]) == 10, f"ladder {len(d['ladder'])} niveis"
        assert isinstance(d["ts"], float) and isinstance(d["pernadas"], int)
        assert out["acks"][0]["ok"] is False, "servidor aceitou real sem CONFIRMO"
        assert out["pong"], "ping nao respondeu pong"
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

PORTA_PONTE2 = _porta_livre()
PORTA_WS2 = _porta_livre()
PORTA_PONTE3 = _porta_livre()

def _amb_as_ponte(flag: str | None = None) -> dict:
    env = dict(os.environ,
               WBL_FILTRO_SESSAO="aberto",
               MT5_HOST="127.0.0.1", MT5_PORT=str(PORTA_PONTE3),
               WBL_WS_HOST="127.0.0.1", WBL_WS_PORT_CONTAINER=str(PORTA_WS2),
               WBL_CHECAGEM_LEITURA_S="1.0",
               LOG_LEVEL="DEBUG")
    if flag:
        env["WBL_TESTE_FLAG_PONTE"] = flag
    env.pop("WBL_BOOT_MODO", None)
    env.pop("MT5_ALLOW_TRADING", None)
    env.pop("DATABASE_URL", None)
    env["DSN"] = "host=127.0.0.1 port=1 dbname=nada user=x password=x"
    return env

def _estado_ate(ws_send, condicao, limite=20.0):
    async def corpo():
        ultimo = None
        async with await sessao(f"ws://127.0.0.1:{PORTA_WS2}") as ws:
            t0 = time.time()
            while time.time() - t0 < limite:
                m = json.loads(await asyncio.wait_for(ws.recv(), limite))
                if m.get("tipo") == "estado":
                    ultimo = m["dados"]
                    if condicao(ultimo):
                        return ultimo
            return ultimo
    return asyncio.run(corpo())

@pytest.mark.skipif(not _livre(PORTA_PONTE2), reason=f"porta {PORTA_PONTE2} ocupada")
@pytest.mark.skipif(not _livre(PORTA_WS2), reason=f"porta {PORTA_WS2} ocupada")
def test_ligar_e_parar_abrem_e_fecham_a_ponta(tmp_path):  # noqa: PLR0915
    flag = str(tmp_path / "mt5-subindo")
    open(flag, "w").close()
    env = _amb_as_ponte(flag=flag)
    ponte = PonteFalsa(porta=PORTA_PONTE3, preco=175_000.0, flag=flag).iniciar()
    log = open("/tmp/wbl_boot_ligar.log", "w")
    proc = subprocess.Popen([sys.executable, "main.py"], cwd=CORE, env=env,
                            stdout=log, stderr=subprocess.STDOUT)
    try:
        t0 = time.time()
        while time.time() - t0 < 30 and _livre(PORTA_WS2):
            if proc.poll() is not None:
                pytest.fail("core morreu cedo:\n" + open("/tmp/wbl_boot_ligar.log").read()[-2000:])
            time.sleep(0.2)
        assert not _livre(PORTA_WS2), "WS nao abriu em 30 s"

        def comando(cmd, condicao, limite=20.0):
            return asyncio.run(_comando(cmd, condicao, limite))

        async def _comando(cmd, condicao, limite):
            async with await sessao(f"ws://127.0.0.1:{PORTA_WS2}") as ws:
                await ws.send(json.dumps(cmd))
                ack = None
                t0 = time.time()
                while time.time() - t0 < limite:
                    m = json.loads(await asyncio.wait_for(ws.recv(), limite))
                    if m.get("tipo") == "ack":
                        ack = m
                    elif m.get("tipo") == "estado" and ack is not None \
                            and condicao(m["dados"]):
                        return ack, m["dados"]
                return ack, None

        d = _estado_ate(None, lambda x: x["ponte"] is False and bool(x.get("ponte_erro")))
        assert d is not None and d["ativo"] is False, d

        ack, d = comando({"cmd": "ligar", "modo": "paper"},
                         lambda x: bool(x.get("ponte_erro")) and x["ponte"] is False)
        assert ack and ack["ok"] is False, ack
        assert "ponte fora" in ack["msg"], ack
        assert d is not None, d
        assert d["ponte_erro"], "o motivo da falha não chegou no painel"
        assert d["ativo"] is False

        time.sleep(2.0)
        os.remove(flag)
        d = _estado_ate(None, lambda x: x["ponte"] is True and x["mid"] is not None,
                        limite=45.0)
        assert d is not None and d["ponte"] is True, "o pedido do operador não foi honrado"
        assert d["ativo"] is True, "religou a ponta mas não reautorizou a regra"
        assert d["ponte_erro"] is None, d["ponte_erro"]
        mid_ligado = d["mid"]

        ponte.mt5.recusando = True
        ack, d = comando({"cmd": "parar"}, lambda x: x["ponte"] is False)
        assert ack and ack["ok"] is True, ack
        assert d is not None, "o push nunca mostrou ponte=desligada"
        assert d["ponte_erro"] is None, (
            "ack de parar saiu com erro de ponte de outra thread: " + str(d["ponte_erro"]))
        assert d["ativo"] is False
        mid_parado = d["mid"]
        assert isinstance(mid_parado, float)

        time.sleep(2.5)
        d = _estado_ate(None, lambda x: False, limite=0.5)
        assert d["ponte"] is False, "o operador desligou e o core religou"
        assert d["mid"] == mid_parado, "mid andou com a ponta desligada"
        assert d["ponte_erro"] is None, d["ponte_erro"]

        ponte.mt5.recusando = False
        ack, d = comando({"cmd": "ligar", "modo": "paper"},
                         lambda x: x["ponte"] is True and x["mid"] not in (None, mid_parado))
        assert ack and ack["ok"] is True, ack
        assert d is not None, "a leitura não voltou depois de ligar"
        assert d["ativo"] is True
        assert d["mid"] != mid_parado, "mid não andou depois de religar"
        assert d["mid"] != mid_ligado
        print(f"\n[boot ligar/parar] mid parado {mid_parado} -> religado {d['mid']}")
        assert proc.poll() is None
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        log.close()
        print("\n[boot ligar/parar] log:\n" + open("/tmp/wbl_boot_ligar.log").read()[-1500:])
        if ponte is not None:
            ponte.parar()
    assert proc.returncode in (0, -15, 143), f"shutdown sujo: {proc.returncode}"
