from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "bridge"))

import server  # noqa: E402

def _limpa_gate():
    with server._GATE_MUTEX:
        server._GATE_DONO.clear()
        server._GATE_POSSE_INI.clear()
        server._GATE_PRECLUSO.clear()
        server._GATE_TRABALHOS.clear()
        server._GATE_CURTAS_EM_ESPERA = 0
        server._GATE_EM_USO = False
        server._GATE_COND.notify_all()
    server._GATE_ATIVO[0] = True
    server._GATE_ESPERAS[:] = [0, 0]

def _servico():
    return server.MT5Service.__new__(server.MT5Service)

def test_segunda_chamada_recebe_ocupado_em_vez_de_esperar():
    _limpa_gate()
    demora = 1.5
    teto = 0.2
    saida = {}

    def _lenta():
        if not server._obter_gate(5.0, "lenta"):
            saida["lenta"] = "nao_pegou"
            return
        try:
            time.sleep(demora)
            saida["lenta"] = "ok"
        finally:
            server._soltar_gate()

    t = threading.Thread(target=_lenta)
    t.start()
    time.sleep(0.05)

    t0 = time.perf_counter()
    pegou = server._obter_gate(teto, "concorrente")
    dt = time.perf_counter() - t0

    t.join(timeout=demora + 2)
    try:
        if pegou:
            server._soltar_gate()
    except RuntimeError:
        pass

    assert not pegou, (
        f"a 2ª chamada PEGOU o gate e esperou {dt * 1000:.0f} ms — é o "
        "empilhamento do incidente: threads presas atrás do lock invisível "
        "do MT5 dentro de serve_all()")
    assert dt < demora / 2, (
        f"a 2ª chamada demorou {dt:.2f}s (≈ a 1ª, {demora}s): ela ESPEROU em "
        "vez de receber 'ocupado'")

def test_gate_e_reentrante_no_mesmo_dono():
    _limpa_gate()
    try:
        assert server._obter_gate(0.1, "externo")
        assert server._obter_gate(0.1, "externo")
        t0 = time.perf_counter()
        assert server._obter_gate(0.1, "interno"), (
            "a reentrada no MESMO thread falhou: deadlock no caminho do grid")
        assert time.perf_counter() - t0 < 0.05
        assert server._GATE_DONO.get(threading.get_ident()) == 3, (
            f"contagem de reentrada errada: {server._GATE_DONO}")
        server._soltar_gate()
        assert server._GATE_DONO.get(threading.get_ident()) == 2, (
            "uma devolução liberou o lock com duas tomadas vivas")
        livre = []

        def _tenta():
            livre.append(server._obter_gate(0.05, "outro"))
            if livre[-1]:
                server._soltar_gate()

        t = threading.Thread(target=_tenta)
        t.start()
        t.join(timeout=1.0)
        assert livre == [False], (
            "o gate ficou livre para OUTRO thread enquanto o dono ainda o "
            "detinha — duas chamadas concorrentes no MT5 é o defeito")
    finally:
        while threading.get_ident() in server._GATE_DONO:
            server._soltar_gate()

def test_ping_nao_passa_pelo_gate():
    _limpa_gate()
    pronto = threading.Event()
    soltar = threading.Event()

    def _ocupa():
        server._obter_gate(1.0, "ocupa")
        pronto.set()
        soltar.wait(2.0)
        server._soltar_gate()

    t = threading.Thread(target=_ocupa)
    t.start()
    pronto.wait(1.0)
    try:
        t0 = time.perf_counter()
        r = _servico().exposed_ping()
        dt = time.perf_counter() - t0
        assert r == "pong"
        assert dt < 0.05, (
            f"`ping` levou {dt * 1000:.0f} ms com o MT5 ocupado — o gate "
            "pegou o handshake de saúde e a ponte fica sem sinal de vida")
    finally:
        soltar.set()
        t.join(timeout=3)

def test_ocupado_e_json_e_nao_excecao():
    r = server._ocupado("exposed_copy_ticks_from")
    assert isinstance(r, str), (
        f"a recusa devolveu {type(r).__name__} — exceto JSON, o RPyC "
        "manda netref e o cliente quebra")
    d = json.loads(r)
    assert d.get("servidor_ocupado") is True, d
    assert "ocupado" in d["erro"], d

def test_handler_decorado_nao_espera_alem_do_teto():
    _limpa_gate()
    pronto = threading.Event()
    soltar = threading.Event()

    def _ocupa():
        if not server._obter_gate(1.0, "ocupa"):
            caixa_erro.append("ocupante nao pegou o gate")
            pronto.set()
            return
        pronto.set()
        soltar.wait(3.0)
        server._soltar_gate()

    caixa_erro = []

    t = threading.Thread(target=_ocupa)
    t.start()
    pronto.wait(1.0)

    original = server.TETO_ESPERA_S
    server.TETO_ESPERA_S = 0.15
    caixa = {}

    def _chama():
        try:
            caixa["r"] = _servico().exposed_symbol_info_tick("WINZ26")
        except Exception as exc:  # noqa: BLE001
            caixa["exc"] = exc

    chamador = threading.Thread(target=_chama)
    try:
        t0 = time.perf_counter()
        chamador.start()
        chamador.join(timeout=3.0)
        dt = time.perf_counter() - t0
        assert not chamador.is_alive(), (
            f"o handler continuou preso {dt:.1f}s — é o `serve_all` do incidente")
        assert "exc" not in caixa, f"o handler levantou {caixa['exc']!r}"
        r = caixa["r"]
    finally:
        server.TETO_ESPERA_S = original
        soltar.set()
        t.join(timeout=3)

    assert isinstance(r, str), f"devolveu {type(r).__name__}, não JSON"
    d = json.loads(r)
    assert d.get("servidor_ocupado") is True, (
        f"o handler decorado devolveu {d} em {dt:.2f}s — pegou o MT5 sem "
        "esperar pela vez nem recusar (é o `serve_all` preso do incidente)")
    assert dt < 1.0, f"o handler esperou {dt:.2f}s: o teto não mordeu"

def test_trabalho_longo_nao_sequestra_o_coletor():
    _limpa_gate()
    pronto, parar = threading.Event(), threading.Event()
    resultado = {}

    def varredura():
        if not server._obter_gate(server.TETO_TRABALHO_S, "varredura", trabalho=True):
            resultado["varredura"] = "nao_pegou"
            pronto.set()
            return
        pronto.set()
        parar.wait(5.0)
        server._soltar_gate()

    t = threading.Thread(target=varredura)
    t.start()
    pronto.wait(2.0)
    try:
        assert resultado.get("varredura") != "nao_pegou"
        time.sleep(server.PRECLUSAO_S + 0.15)

        t0 = time.perf_counter()
        pegou_curto = server._obter_gate(0.15, "coletor", trabalho=False)
        dt_curto = time.perf_counter() - t0
        if pegou_curto:
            server._soltar_gate()
        assert not pegou_curto
        assert 0.10 < dt_curto < 0.6, (
            f"o pedido curto levou {dt_curto:.2f}s — ou foi recusado sem "
            "esperar a vez, ou ficou atrás da varredura (é o coletor perdendo "
            "dado durante a auditoria)")

        t0 = time.perf_counter()
        pegou_trab = server._obter_gate(server.TETO_TRABALHO_S, "outra-varredura",
                                        trabalho=True)
        dt_trab = time.perf_counter() - t0
        if pegou_trab:
            server._soltar_gate()
        assert not pegou_trab, "trabalho concorrente entrou no MT5 junto"
        assert dt_trab < 0.05, (
            f"o trabalho concorrente esperou {dt_trab:.2f}s — o teto de 15 s "
            "pegou, não a preclusão: é o empilhamento do incidente")
    finally:
        parar.set()
        t.join(timeout=5)

def test_coletor_sozinho_nao_paga_pelo_gate():
    _limpa_gate()
    n = 300
    lat = []
    for _ in range(n):
        t0 = time.perf_counter()
        assert server._obter_gate(server.TETO_ESPERA_S, "coletor")
        try:
            time.sleep(0.001)
        finally:
            server._soltar_gate()
        lat.append((time.perf_counter() - t0) * 1000)
    lat.sort()
    med = lat[len(lat) // 2]
    assert med < 1.6, (
        f"o gate custou {med:.2f} ms numa chamada de 1 ms — ele está "
        "esperando alguém, não isolando")

def test_conexao_real_encerra_apos_ocupado():  # noqa: PLR0915
    import rpyc
    from rpyc.utils.server import ThreadedServer

    _limpa_gate()
    assert server.Connection is not None, "rpyc indisponível"

    import types
    dormiu = []

    def _lento(*a, **kw):
        dormiu.append(time.perf_counter())
        time.sleep(1.5)
        raise RuntimeError("nunca chega aqui com o gate ligado")

    falso = types.ModuleType("MetaTrader5")
    falso.symbol_info_tick = _lento
    antigo = sys.modules.get("MetaTrader5")
    sys.modules["MetaTrader5"] = falso

    original_conn = server._Conn
    original_teto = server.TETO_ESPERA_S
    servidor = None
    ocupante = None
    soltar = threading.Event()
    try:
        servidor = ThreadedServer(
            server.MT5Service, hostname="127.0.0.1", port=0,
            protocol_config={"allow_exposed_attrs": True,
                             "allow_public_attrs": False,
                             "allow_pickle": False},
            listener_timeout=0.1,
        )
        server._Conn = server._ConnectionComDreno
        server.TETO_ESPERA_S = 0.2
        from rpyc.lib import spawn_waitready
        spawn_waitready(servidor._listen, servidor.start)
        porta = servidor.port

        def _ocupa():
            if not server._obter_gate(1.0, "ocupante"):
                caixa_erro.append("ocupante nao pegou o gate")
                pronto.set()
                return
            pronto.set()
            soltar.wait(5.0)
            server._soltar_gate()

        caixa_erro = []

        pronto = threading.Event()
        ocupante = threading.Thread(target=_ocupa)
        ocupante.start()
        pronto.wait(1.0)

        conn = rpyc.connect("127.0.0.1", porta, config={
            "sync_request_timeout": 5.0,
            "allow_exposed_attrs": True,
            "allow_public_attrs": False,
            "allow_pickle": False,
        })
        try:
            t0 = time.perf_counter()
            r = conn.root.exposed_symbol_info_tick("WINZ26")
            dt = time.perf_counter() - t0
        finally:
            conn.close()

        assert isinstance(r, str), f"devolveu {type(r).__name__}"
        d = json.loads(r)
        assert d.get("servidor_ocupado") is True, (
            f"o servidor respondeu {d} em {dt:.2f}s — sem o gate, o handler "
            "entrou no MT5 e prendeu a thread de serve_all")
        assert dt < 1.5, f"levou {dt:.2f}s: esperou o MT5 em vez de recusar"
        assert not dormiu, (
            "o handler ENTROU no MT5 com o gate ocupado em outro thread — "
            "é a chamada concorrente que empilha no lock invisível do MT5")

        limite = time.time() + 3.0
        while time.time() < limite and servidor.clients:
            time.sleep(0.05)
        assert not servidor.clients, (
            f"o servidor ainda segura {len(servidor.clients)} socket(s) depois "
            "de responder 'ocupado' — é o CLOSE-WAIT com Recv-Q>0 do incidente")
    finally:
        server._Conn = original_conn
        server.TETO_ESPERA_S = original_teto
        if antigo is None:
            sys.modules.pop("MetaTrader5", None)
        else:
            sys.modules["MetaTrader5"] = antigo
        soltar.set()
        if ocupante is not None:
            ocupante.join(timeout=3)
        if servidor is not None:
            try:
                servidor.close()
            except Exception:  # noqa: BLE001
                pass
