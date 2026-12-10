from __future__ import annotations

import inspect
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "bridge"))

def _metodo():
    import server
    return getattr(server.MT5Service, "exposed_copy_ticks_range", None)

def test_metodo_existe_e_aceita_intervalo():
    m = _metodo()
    assert m is not None, (
        "a ponte não expõe `copy_ticks_range` — sem ela, todo minuto denso é "
        "inauditável (copy_ticks_from trunca em 1000)")
    params = list(inspect.signature(m).parameters)
    assert len(params) == 6, f"assinatura inesperada: {params}"
    assert "symbol" in params[1], params
    assert "flags" in params[4], params
    assert "permitir_ao_vivo" in params[5], (
        "falta a guarda `permitir_ao_vivo` — sem ela a varredura trava a "
        "ponte durante o pregão (16 min perdidos em 07/12)")

def test_guarda_recusa_quando_ha_captura_no_core():
    import os
    import socket
    import threading

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    PORTA = 18765
    srv.bind(("127.0.0.1", PORTA))
    srv.listen(1)
    parar = threading.Event()

    def _aceita():
        try:
            srv.settimeout(2.0)
            con, _ = srv.accept()
            parar.wait(3.0)
            con.close()
        except OSError:
            pass

    t = threading.Thread(target=_aceita, daemon=True)
    t.start()
    try:
        import server
        os.environ["WBL_PORTA_CORE"] = str(PORTA)
        obj = server.MT5Service.__new__(server.MT5Service)
        saida = obj.exposed_copy_ticks_range("WINZ26", 0, 60, 2)
        import json as _json
        d = _json.loads(saida)
        assert isinstance(d, dict) and "erro" in d, (
            "aceitou rodar com a captura ao vivo — é o caminho que travou a "
            "ponte em 07/12 e custou 16 min de pregão")
        assert "ao vivo" in d["erro"], d
    finally:
        parar.set()
        srv.close()
        t.join(timeout=2)
        os.environ.pop("WBL_PORTA_CORE", None)

def test_nao_tem_parametro_de_teto():
    m = _metodo()
    assert m is not None, "método ausente"
    params = list(inspect.signature(m).parameters)
    assert not any("count" in p for p in params), (
        f"`copy_ticks_range` tem parâmetro de contagem: {params} — "
        "reintroduz o teto de 1000 que trunca minuto denso")

def test_devolve_json_plano_e_filtra_o_intervalo():
    import json as _json
    import types

    base = 1_796_000_000
    falsos = [
        {"time": base + i // 60, "bid": 100.0, "ask": 101.0, "last": 100.0,
         "volume": 1.0, "time_msc": (base * 1000) + i * 40, "flags": 0,
         "volume_real": 1.0}
        for i in range(2500)
    ]

    class _MT5Falso(types.ModuleType):
        def copy_ticks_range(self, symbol, ini, fim, flags):
            return [t for t in falsos if ini <= t["time"] <= fim]

        def last_error(self):
            return (0, "ok")

    import server
    real_import = __builtins__["__import__"] if isinstance(__builtins__, dict) \
        else __builtins__.__import__

    def _fake_import(nome, *a, **kw):
        if nome == "MetaTrader5":
            return _MT5Falso("MetaTrader5")
        return real_import(nome, *a, **kw)

    if isinstance(__builtins__, dict):
        __builtins__["__import__"] = _fake_import
    else:
        __builtins__.__import__ = _fake_import
    try:
        obj = server.MT5Service.__new__(server.MT5Service)
        saida = obj.exposed_copy_ticks_range("WINZ26", base, base + 60, 2,
                                            permitir_ao_vivo=True)
    finally:
        if isinstance(__builtins__, dict):
            __builtins__["__import__"] = real_import
        else:
            __builtins__.__import__ = real_import

    assert isinstance(saida, str), (
        f"devolveu {type(saida).__name__}, não JSON — netref atravessa a rede")
    dados = _json.loads(saida)
    assert len(dados) == 2500, (
        f"devolveu {len(dados)} de 2500 ticks — há teto escondido")
    for t in dados:
        assert base <= t[0] <= base + 60, "tick fora do intervalo pedido"
