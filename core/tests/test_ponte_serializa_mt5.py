"""A ponte SERIALIZA o MT5 explicitamente e recusa rápido em vez de empilhar.

POR QUE (07/12/2026 — incidente medido, ver docs/arquitetura/BUGS.md B2)
    O `ThreadedServer` do rpyc 6.0.2 faz, por conexão aceita:

        spawn(self._authenticate_and_serve_client, sock)
            -> self._serve_client(...) -> conn.serve_all()      # BLOQUEIA
        finally:
            sock.shutdown(SHUT_RDWR); closing(sock)             # só se retornar

    O `serve_all` executa o handler NA THREAD DA CONEXÃO. Uma chamada presa
    dentro do MT5 (`copy_ticks_range` varrendo 30 min) impede o retorno, o
    `finally` não roda, o socket do servidor fica em CLOSE-WAIT e a fila de
    recebimento enche.

    MEDIDO: `ping` em 0,00 s, `symbol_info_tick` estourando 30-90 s, 9 de 9
    CLOSE-WAIT com dono=bridge e `Recv-Q > 0`, 86 CLOSE-WAIT ao todo, captura
    parada 16+4+3 min. O paralelismo de threads não comprava nada porque o
    MT5 é estado de MÓDULO — serializa sozinho, de forma invisível.

O QUE ESTES TESTES PROVAM (e o que eles MORRERIAM no código antigo)
    1. `test_segunda_chamada_recebe_ocupado_em_vez_de_esperar`
       Duas chamadas concorrentes, a primeira trava o MT5 por 1,5 s. Sem o
       gate, a segunda fica presa o mesmo tempo (comportamento do
       `ThreadedServer` antigo: ambas dentro do mesmo lock invisível). Com o
       gate, ela volta em ~`TETO` com `servidor_ocupado`.
    2. `test_gate_e_reentrante_no_mesmo_dono`
       Um handler que chama outro handler (grid do rpyc reentra) não pode
       deadlockar. `threading.Lock` puro morreria aqui.
    3. `test_ping_nao_passa_pelo_gate`
       `ping` continua respondendo enquanto o MT5 está ocupado — é a ÚNICA
       evidência de que a ponte está viva. (Medido no incidente: 0,00 s.)
    4. `test_ocupado_e_json_e_nao_excecao`
       Erro é dado: o cliente precisa distinguir "ocupado" de "caído". Um
       `TimeoutError` derruba a conexão e dispara reconexão em loop.
    5. `test_conexao_real_encerra_apos_ocupado` (boca de verdade)
       Sobe um `ThreadedServer` REAL em porta efêmera com a conexão patcheada
       (`_ConnectionComDreno`), segura o gate noutra thread e chama pelo
       cliente RPyC: o servidor tem de responder `servidor_ocupado` e FECHAR
       o socket. No código antigo o cliente estoura com timeout.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "bridge"))

import server  # noqa: E402


# ---------------------------------------------------------------- utilidades
def _limpa_gate():
    """Estado limpo entre testes — o gate é de MÓDULO (o rpyc instancia por chamada)."""
    # O gate é `Condition` + estado; zerar pode deixar o gate tomado se o
    # teste anterior morreu no meio. Libera o que estiver tomado.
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


# ------------------------------------------------------------------- testes
def test_segunda_chamada_recebe_ocupado_em_vez_de_esperar():
    """MORDE: no código antigo a 2ª chamada espera o mesmo 1,5 s da 1ª."""
    _limpa_gate()
    demora = 1.5
    teto = 0.2
    saida = {}

    def _lenta():
        # Simula o handler de dados tomado pelo MT5.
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
    time.sleep(0.05)  # garante que a lenta pegou o gate primeiro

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
    """Um handler que reentra (grid do rpyc) não pode deadlockar.

    `threading.Lock` puro morreria aqui — é o motivo de o gate ser por DONO.
    """
    _limpa_gate()
    try:
        assert server._obter_gate(0.1, "externo")
        assert server._obter_gate(0.1, "externo")  # 2 tomadas no mesmo thread
        t0 = time.perf_counter()
        # Reentrada: 3ª tomada no MESMO thread, sem bloquear.
        assert server._obter_gate(0.1, "interno"), (
            "a reentrada no MESMO thread falhou: deadlock no caminho do grid")
        assert time.perf_counter() - t0 < 0.05
        assert server._GATE_DONO.get(threading.get_ident()) == 3, (
            f"contagem de reentrada errada: {server._GATE_DONO}")
        # Uma liberação NÃO pode devolver o lock: ainda há duas tomadas vivas.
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
    """`ping` responde na hora mesmo com o MT5 ocupado — é o sinal de vida."""
    _limpa_gate()
    # Ocupa o gate noutra thread e segura.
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
    """'ocupado' é DADO. Exceção derruba a conexão e vira reconexão em loop."""
    r = server._ocupado("exposed_copy_ticks_from")
    assert isinstance(r, str), (
        f"a recusa devolveu {type(r).__name__} — exceto JSON, o RPyC "
        "manda netref e o cliente quebra")
    d = json.loads(r)
    assert d.get("servidor_ocupado") is True, d
    assert "ocupado" in d["erro"], d


def test_handler_decorado_nao_espera_alem_do_teto():
    """MORDE no código antigo: o handler decorado ANTES bloqueava sem teto.

    Usa `exposed_symbol_info_tick` com um MT5 falso que dorme 1,5 s e um
    `TETO_ESPERA_S` de 0,15 s. Sem o gate, o handler chama o MT5 e volta em
    1,5 s; com o gate e o MT5 ocupado, volta em ~0,15 s com `servidor_ocupado`.
    """
    _limpa_gate()
    pronto = threading.Event()
    soltar = threading.Event()

    def _ocupa():
        # Contrato: devolve False se não pegou — então NÃO se solta (soltar
        # sem ter pego liberaria o lock de outro thread).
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

    # O handler tem de rodar NOUTRA thread: o gate é reentrante por dono, e
    # chamar da MESMA thread do ocupante (ou do pytest) herda o gate.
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
    """MORDE: a varredura de intervalo não pode segurar o coletor.

    É o incidente de 07/12 na forma mínima: `copy_ticks_range` (trabalho,
    teto 15 s) rodando por segundos enquanto o coletor (curto, teto 5 s)
    precisa do MT5.

    Comportamento antigo: o coletor fica na FILA atrás da varredura — medido
    16 min de pregão perdidos.
    Preclusão (`PRECLUSAO_S`): o pedido de TRABALHO concorrente é recusado,
    mas o de COLETA nunca.
    """
    _limpa_gate()
    pronto, parar = threading.Event(), threading.Event()
    resultado = {}

    def varredura():
        if not server._obter_gate(server.TETO_TRABALHO_S, "varredura", trabalho=True):
            resultado["varredura"] = "nao_pegou"
            pronto.set()
            return
        pronto.set()
        parar.wait(5.0)          # segura o gate por muito mais que PRECLUSAO_S
        server._soltar_gate()

    t = threading.Thread(target=varredura)
    t.start()
    pronto.wait(2.0)
    try:
        assert resultado.get("varredura") != "nao_pegou"
        # Passa de PRECLUSAO_S: a varredura está "presa há tempo".
        time.sleep(server.PRECLUSAO_S + 0.15)

        # 1) Pedido CURTO (coletor) espera a sua vez com TETO — nunca é
        #    precluído. Aqui o teto é 0,15 s; com uma varredura presa, ele
        #    tem de ser cortado no TETO, não depois.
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

        # 2) Pedido de TRABALHO concorrente é RECUSADO na hora (precluido),
        #    em vez de esperar os 15 s do teto. É a diferença entre o
        #    incidente (fila) e o comportamento seguro (recusa declarada).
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
    """Custo do gate no caminho quente é ruído, não 2x.

    MEDIDO (07/12/2026) numa conexão só: mediana 10,0 ms -> 9,7 ms. O limite
    de 1,6x é folgado para máquina carregada, mas reprova qualquer coisa que
    transforme o gate em serialização de verdade no caminho do coletor.
    """
    _limpa_gate()
    n = 300
    lat = []
    for _ in range(n):
        t0 = time.perf_counter()
        assert server._obter_gate(server.TETO_ESPERA_S, "coletor")
        try:
            time.sleep(0.001)   # o trabalho em si (1 ms, arbitrário)
        finally:
            server._soltar_gate()
        lat.append((time.perf_counter() - t0) * 1000)
    lat.sort()
    med = lat[len(lat) // 2]
    assert med < 1.6, (
        f"o gate custou {med:.2f} ms numa chamada de 1 ms — ele está "
        "esperando alguém, não isolando")


def test_conexao_real_encerra_apos_ocupado():  # noqa: PLR0915
    """BOCA DE VERDADE: servidor RPyC real respondendo 'ocupado' e FECHANDO.

    Sobe um `ThreadedServer` em porta efêmera com a conexão patcheada. Segura
    o gate noutra thread e chama `exposed_symbol_info_tick` pelo cliente.

    O QUE TEM DE ACONTECER (e que o código antigo NÃO faz)
        Com o código antigo (medido neste mesmo roteiro, em 07/12/2026):
            TimeoutError: result expired   em 0,50 s
            sockets no servidor: 1 -> 2    (nenhum socket liberado)
        Com o gate: resposta JSON `servidor_ocupado` em ~`TETO`, e o servidor
        cai para ZERO sockets — o dreno levantou `EOFError`, o `serve_all`
        retornou e o `finally` do `_authenticate_and_serve_client` fechou.

    POR QUE A ASSERÇÃO É `len(clients) == 0`
        O `Connection.__init__` do rpyc copia `server.clients` NO ACEITE, então
        o registro do servidor nunca contém a conexão viva; um socket ali é
        exatamente o que o servidor AINDA segura. Esperar `<= 1` passaria nos
        dois mundos e não morderia.
    """
    import rpyc
    from rpyc.utils.server import ThreadedServer

    _limpa_gate()
    assert server.Connection is not None, "rpyc indisponível"

    # MT5 falso: dorme, para simular a varredura presa.
    #   Tem de estar em `sys.modules` porque o handler roda numa THREAD do
    #   servidor (`import MetaTrader5` acontece lá dentro).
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

        # O socket do servidor tem de ter sido fechado (dreno). Sem ele, o
        # `serve_all` continua rodando e `clients` mantém o socket.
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
