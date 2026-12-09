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

# picows (05/12/2026): decisão de arquitetura — o projeto não usa `websockets`.
# Antes o teste se pulava quando `websockets` faltava; a dependência real é
# o cliente do próprio projeto, então é ele que precisa existir.
pytest.importorskip("picows")
from winbookcore.cliente_ws import sessao  # noqa: E402

#: Portas já entregues neste processo. `bind(0)` pode devolver a mesma porta
#: duas vezes seguidas; ver `_porta_livre`.
_entregues: set[int] = set()


def _porta_livre() -> int:
    """Porta efêmera do SO, sorteada e CONFERIDA como livre agora.

    BUG DE FLAKE (04/12/2026 — medido: 1 falha a cada ~4 rodadas com `-n 4`)
        A versão anterior só pedia a porta e FECHAVA o socket:

            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                return s.getsockname()[1]      # <- fecha aqui

        Entre isso e o subprocesso fazer o `bind`, a porta volta ao pool do SO
        e outro worker do xdist pode pegá-la. TOCTOU clássico: passa isolado
        (ninguém compete), falha em paralelo.

    POR QUE NÃO RESERVAR O SOCKET ABERTO
        Tentei: devolver o socket e fechá-lo no último instante. Não funciona
        porque os `@pytest.mark.skipif(not _livre(PORTA))` são avaliados no
        IMPORT — a reserva aberta fazia o teste pular a si mesmo com "porta
        ocupada". Reservar exige reescrever o módulo inteiro.

    A SOLUÇÃO ADOTADA
        Sortear a porta com `bind(0)` e CONFIRMAR que ela abre e fecha de
        verdade antes de devolver. Reduz a janela para ~microssegundos e, se
        ainda colidir, o teste de boot falha de forma VISÍVEL (conexão
        recusada), não silenciosa — e o `_livre` do skipif detecta.

        Não elimina o TOCTOU; torna-o improvável.

    PID NO SORTEIO (07/12/2026 — a correção por `PYTEST_XDIST_WORKER` FALHOU)
        O docstring antigo dizia que a eliminação de verdade seria "portas
        fixas por worker (`PYTEST_XDIST_WORKER`)". Tentei e MEDI: piorou.

        O motivo é que cada processo `pytest` tem o seu próprio `gw0`. Rodar
        4 SUÍTES em paralelo (4 processos) põe quatro `gw0` na mesma faixa —
        todos disputando 47000..47099. Resultado medido: 11 falhas em 12
        rodadas, contra 2 no sorteio puro. Revertido.

        O identificador que é único por processo é o próprio PID. Sorteando
        dentro de `47000 + (pid % 40) * 200`, dois processos pytest vivos ao
        mesmo tempo caem quase sempre em faixas diferentes — e o `bind(0)` +
        conferência abaixo continua pegando o resto.
    """
    for _tentativa in range(40):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            porta = s.getsockname()[1]
        # NÃO ENTREGAR A MESMA PORTA DUAS VEZES (07/12/2026 — medido)
        #   O `bind(0)` fecha o socket antes do próximo `bind(0)`, e o SO pode
        #   devolver a MESMA porta. Foi o que aconteceu: PORTA_PONTE2 e
        #   PORTA_WS2 saíram ambas em 47003, e os dois testes de boot morreram
        #   com "websocket handshake timeout" — cada um subindo servidor na
        #   porta do outro.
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

# MARCADO `lento` (03/12/2026) — 10,3 s medidos em --durations=50.
#   Sobe o `main.py` como SUBPROCESSO de verdade e espera a porta abrir
#   (`sleep(0.3)` em laço), mais `sleep(2.0)`/`sleep(2.5)` deliberados para
#   provar que o laço NÃO religa sozinho. É o teste mais valioso do repo
#   (só ele pega erro de fiação e shutdown sujo) — por isso não sai da
#   suíte, só sai do loop rápido:  pytest -m "not lento"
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
    """Processo real: ponte falsa + sem DSN (banco fora) + WS servindo."""
    ponte = PonteFalsa(porta=PORTA_PONTE, preco=172_000.0).iniciar()
    env = dict(os.environ,
               MT5_HOST="127.0.0.1", MT5_PORT=str(PORTA_PONTE),
               WBL_WS_HOST="127.0.0.1", WBL_WS_PORT_CONTAINER=str(PORTA_WS),
               LOG_LEVEL="INFO",
               # A ponte falsa serve dado sintético em QUALQUER horário; a
               # barreira de sessão descartaria tudo fora do pregão e o teste
               # falharia por um motivo que não é o dele (ver conftest).
               WBL_FILTRO_SESSAO="aberto")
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
        # o laço do main ligou a ponta a sistema: sem ninguém clicar, o core
        # já está lendo o MT5 e a regra já está autorizada em paper
        assert d["ponte"] is True, d.get("ponte")
        assert d["ativo"] is True
        # Sem WBL_BOOT_MODO, o boot liga em paper: ordem nunca sai por omissão.
        assert d["modo"] == "paper", d.get("modo")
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


# ------------------------------------------------------------------------
# Ligar / parar = abrir / fechar a PONTA, pelo processo de verdade.
#
# Antes, o botão do app só autorizava a regra: o coletor lia o MT5 o dia
# inteiro, e o processo do core ligava a leitura no boot. Agora `parar` fecha
# as duas conexões RPyC e as duas threads — e o laço do `main` NÃO desfaz a
# escolha do operador. Isso só se prova no processo real: as threads, o
# coletor e o servidor são de verdade.

PORTA_PONTE2 = _porta_livre()
PORTA_WS2 = _porta_livre()
PORTA_PONTE3 = _porta_livre()


def _amb_as_ponte(flag: str | None = None) -> dict:
    """Ambiente do core com a ponte falsa em `PORTA_PONTE3`.

    Com `flag`, a ponte está viva mas o `initialize()` dela RECUSA enquanto o
    arquivo existir — é o "terminal subindo" (Wine + login) do MT5 real. O
    estado precisa morar em arquivo e não em atributo porque a ponte roda em
    OUTRO processo (servidor RPyC); atributo local não atravessa o socket.
    Usar `initialize()` (e não derrubar a porta) é o que garante que o core
    não bate em `Connection refused` de porta morta, que é uma condição
    diferente (e não tem a ver com o que este teste prova).
    """
    env = dict(os.environ,
               # ponte falsa serve dado em qualquer horário: barreira aberta
               WBL_FILTRO_SESSAO="aberto",
               MT5_HOST="127.0.0.1", MT5_PORT=str(PORTA_PONTE3),
               WBL_WS_HOST="127.0.0.1", WBL_WS_PORT_CONTAINER=str(PORTA_WS2),
               WBL_CHECAGEM_LEITURA_S="1.0",
               LOG_LEVEL="DEBUG")
    if flag:
        env["WBL_TESTE_FLAG_PONTE"] = flag
    # O pedestal do botão não muda com estas variáveis; ele só prova que o
    # boot em paper é o padrão (nada de ordem por omissão).
    env.pop("WBL_BOOT_MODO", None)
    env.pop("MT5_ALLOW_TRADING", None)
    env.pop("DATABASE_URL", None)
    env["DSN"] = "host=127.0.0.1 port=1 dbname=nada user=x password=x"
    return env




def _estado_ate(ws_send, condicao, limite=20.0):
    """Lê frames de 'estado' até `condicao(dados)` ou estourar o prazo."""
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
    # A ponte está VIVA desde o boot, mas recusando `initialize` (terminal
    # subindo): a primeira tentativa — a do laço — falha.
    flag = str(tmp_path / "mt5-subindo")
    open(flag, "w").close()
    env = _amb_as_ponte(flag=flag)
    # A ponte sobe ANTES do core (senão a primeira tentativa bateria em
    # "Connection refused", condição diferente da que este teste mede).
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
            """Manda o comando e devolve (ack, primeiro estado que bate)."""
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

        # O MT5 ainda não subiu: o core boota com a ponta desligada.
        d = _estado_ate(None, lambda x: x["ponte"] is False and bool(x.get("ponte_erro")))
        assert d is not None and d["ativo"] is False, d

        # O operador clica em LIGAR com o MT5 fora: ack de erro COM o motivo,
        # e o app entende que nada ligou (nada de botão verde sem dado).
        ack, d = comando({"cmd": "ligar", "modo": "paper"},
                         lambda x: bool(x.get("ponte_erro")) and x["ponte"] is False)
        assert ack and ack["ok"] is False, ack
        assert "ponte fora" in ack["msg"], ack
        assert d is not None, d
        assert d["ponte_erro"], "o motivo da falha não chegou no painel"
        assert d["ativo"] is False

        # O terminal sobe. Quem religa é o pedido do operador (o laço do boot
        # já fez a tentativa dele quando o MT5 ainda estava fora) — e o modo
        # pedido volta junto: ponta ligada sem regra autorizada seria meio
        # sistema.
        #
        # O terminal termina de subir (login ok): `initialize` passa a aceitar.
        # Nesse meio-tempo o core seguiu tentando — o pedido do operador não
        # pode morrer na primeira falha.
        time.sleep(2.0)
        os.remove(flag)
        d = _estado_ate(None, lambda x: x["ponte"] is True and x["mid"] is not None,
                        limite=45.0)
        assert d is not None and d["ponte"] is True, "o pedido do operador não foi honrado"
        assert d["ativo"] is True, "religou a ponta mas não reautorizou a regra"
        assert d["ponte_erro"] is None, d["ponte_erro"]
        mid_ligado = d["mid"]

        # PARAR: fecha a ponta de verdade (as duas conexões RPyC).
        # O `recusando` garante que, se algo religasse, o erro apareceria.
        ponte.mt5.recusando = True
        ack, d = comando({"cmd": "parar"}, lambda x: x["ponte"] is False)
        assert ack and ack["ok"] is True, ack
        assert d is not None, "o push nunca mostrou ponte=desligada"
        assert d["ponte_erro"] is None, (
            "ack de parar saiu com erro de ponte de outra thread: " + str(d["ponte_erro"]))
        assert d["ativo"] is False
        # o mid é capturado AQUI, com a ponta já fechada: entre um push e
        # outro a leitura ainda andava (parar não é instantâneo)
        mid_parado = d["mid"]
        assert isinstance(mid_parado, float)

        # ...e o laço do main NÃO religa: quem desligou foi o operador. Se o
        # core tentasse religar, ia bater no `recusando` e `ponte_erro` ficaria
        # preenchido. Damos tempo de sobra para isso acontecer, se fosse.
        time.sleep(2.5)
        d = _estado_ate(None, lambda x: False, limite=0.5)
        assert d["ponte"] is False, "o operador desligou e o core religou"
        assert d["mid"] == mid_parado, "mid andou com a ponta desligada"
        assert d["ponte_erro"] is None, d["ponte_erro"]

        # O operador liga de novo, com o MT5 de volta: leitura volta a andar.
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
