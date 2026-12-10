from __future__ import annotations

import collections
import datetime as dt
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.aplicacao.coletar_snapshot import EstadoDeMercado  # noqa: E402
from winbookcore.dominio.mercado import Tick  # noqa: E402

SIMB = "WINZ26"

def _tick(ns: int) -> Tick:
    return Tick(ts=dt.datetime.now(dt.timezone.utc), symbol=SIMB, time_msc=1,
                bid=172_000.0, ask=172_005.0, last=172_005.0, volume=1,
                lado=1, t_recv_ns=ns)

class _Gravador:
    def __init__(self):
        self.ticks = []

    def gravar_tick(self, t):
        self.ticks.append(t)

    def gravar_book(self, s):
        pass

    def gravar_agregado(self, a):
        pass

def _app():
    from winbookcore.infra.wiring import Aplicacao

    app = Aplicacao.__new__(Aplicacao)
    app._ciclos_ms = collections.deque(maxlen=300)
    app._lock_ciclos = threading.Lock()
    app.ticks_fora_de_ordem = 0
    app.estado = EstadoDeMercado(SIMB)
    app.gravador = _Gravador()
    app.gravador_decisoes = None
    app.coletar = SimpleNamespace(
        drenar_snapshots=lambda: [],
        drenar_agregados=lambda _t: [],
    )
    app.ponta = app.watchdog = app.guardiao = app.sessao = None
    app.config = SimpleNamespace()
    app._ciclo_ms = 0.0
    app._ciclos = 0
    return app

def _arquiva_com(app, seq_ns):
    with app.estado.lock:
        app.estado.ticks.clear()
        for ns in seq_ns:
            app.estado.ticks.append(_tick(ns))
    app.arquiva()

def _descartes(app) -> int:
    for dono in (app, getattr(app, "estado", None)):
        if dono is None:
            continue
        for nome in ("ticks_fora_de_ordem", "_ticks_fora_de_ordem",
                     "fora_de_ordem"):
            if hasattr(dono, nome):
                return int(getattr(dono, nome))
    for attr in ("stats_coleta", "coleta", "_stats"):
        bloco = getattr(app, attr, None)
        if isinstance(bloco, dict) and "ticks_fora_de_ordem" in bloco:
            return int(bloco["ticks_fora_de_ordem"])
    return 0

def test_n2_ticks_em_ordem_sao_todos_gravados():
    app = _app()
    _arquiva_com(app, (100, 200, 300))

    assert len(app.gravador.ticks) == 3, (
        f"ticks em ordem foram descartados: {len(app.gravador.ticks)} de 3")
    assert _descartes(app) == 0, "contou descarte sem haver descarte"

def test_n2_tick_fora_de_ordem_e_descartado_mas_CONTADO():
    app = _app()
    _arquiva_com(app, (100, 300, 200, 400))

    assert len(app.gravador.ticks) == 3, (
        "o tick fora de ordem deveria ser descartado (política: descarta em "
        f"vez de bloquear). gravou {len(app.gravador.ticks)} de 4")
    assert _descartes(app) == 1, (
        "o tick fora de ordem foi descartado e NÃO contado — é o achado N2: "
        "o operador não tem como saber que faltou dado")

def test_n2_rajada_fora_de_ordem_conta_todos():
    app = _app()
    _arquiva_com(app, (500, 400, 300, 200, 100))

    assert len(app.gravador.ticks) == 1, (
        "com o buffer invertido, só o primeiro deve gravar")
    assert _descartes(app) == 4, f"contou {_descartes(app)} descartes, esperava 4"

def test_n2_descarte_nao_entope_estado_erros():
    app = _app()
    _arquiva_com(app, tuple(range(1000, 0, -1)))

    erros = list(getattr(app.estado, "erros", []))
    assert len(erros) <= 3, (
        f"uma linha de erro por tick descartado: {len(erros)} entradas. "
        "Use um CONTADOR exposto no estado, não erro a cada ocorrência")

def test_n2_nao_voltou_a_usar_time_msc_como_chave():
    fonte = (CORE / "python/winbookcore/infra/wiring.py").read_text()
    i = fonte.find("_ultimo_tick_arq")
    trecho = fonte[i - 200:i + 200]

    assert "t_recv_ns" in trecho, (
        "a chave de dedup deixou de ser `t_recv_ns`")
    condicao = [l for l in trecho.splitlines()
                if l.strip().startswith("if ")]
    assert condicao, f"não achei a condição de dedup perto de _ultimo_tick_arq"
    assert "time_msc" not in condicao[0], (
        f"a condição voltou a usar `time_msc`: {condicao[0].strip()}")

def test_n2_contador_e_publicado_no_estado():
    fonte = (CORE / "python/winbookcore/infra/wiring.py").read_text()
    assert "fora_de_ordem" in fonte, (
        "não há contador de tick fora de ordem no wiring: o descarte "
        "continua invisível para o operador")
