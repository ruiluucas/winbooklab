from __future__ import annotations

import datetime as dt
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, "research"))

from wbl_research.avaliacao import controle as CT  # noqa: E402

T0 = dt.datetime(2026, 12, 8, 10, 30, tzinfo=dt.timezone(dt.timedelta(hours=-3)))

def _entradas(n: int = 5, sessao: str = "2026-12-08") -> list[dict]:
    return [{"sessao": sessao, "ts": T0 + dt.timedelta(minutes=10 * i),
             "direcao": 1, "r": 0.2} for i in range(n)]

def test_controle_e_sorteado_perto_do_instante_real() -> None:
    vistos: list[dt.datetime] = []

    def avalia(ts, direcao):
        vistos.append(ts)
        return 0.0

    CT.controle_pareado(_entradas(3), avalia, n_por_entrada=10, semente=1)

    for e in _entradas(3):
        perto = [v for v in vistos if abs((v - e["ts"]).total_seconds()) <= 120]
        assert perto, f"nenhum controle perto de {e['ts']}"

    limite = dt.timedelta(seconds=121)
    for v in vistos:
        mais_perto = min(abs(v - e["ts"]) for e in _entradas(3))
        assert mais_perto <= limite, (
            f"controle em {v} está longe de toda entrada: sorteou no dia todo")

def test_controle_usa_a_mesma_direcao() -> None:
    direcoes: list[int] = []

    def avalia(ts, direcao):
        direcoes.append(direcao)
        return 0.1

    entradas = [{"sessao": "d", "ts": T0, "direcao": -1, "r": 0.3}]
    CT.controle_pareado(entradas, avalia, n_por_entrada=6, semente=2)
    assert direcoes and all(d == -1 for d in direcoes), direcoes

def test_par_sem_controle_e_omitido() -> None:

    def avalia(ts, direcao):
        return None

    pares = CT.controle_pareado(_entradas(5), avalia, n_por_entrada=3)
    assert pares == [], "par sem controle virou par válido"

def test_delta_e_real_menos_media_dos_controles() -> None:
    valores = iter([0.0, 0.1, 0.2])

    def avalia(ts, direcao):
        return next(valores, 0.0)

    entradas = [{"sessao": "d", "ts": T0, "direcao": 1, "r": 1.0}]
    pares = CT.controle_pareado(entradas, avalia, n_por_entrada=3, semente=3)
    assert len(pares) == 1
    assert abs(pares[0].media_controle - 0.1) < 1e-9
    assert abs(pares[0].delta - 0.9) < 1e-9

def test_diferenca_agrega_por_sessao_nao_por_operacao() -> None:

    def avalia(ts, direcao):
        return -0.5

    entradas = []
    for i, sessao in enumerate(["dia-a", "dia-b", "dia-c", "dia-d"]):
        for j in range(20):
            entradas.append({"sessao": sessao,
                             "ts": T0 + dt.timedelta(minutes=j),
                             "direcao": 1, "r": 0.2})
    pares = CT.controle_pareado(entradas, avalia, n_por_entrada=3, semente=4)
    d = CT.diferenca_pareada(pares)

    assert d["n_sessoes"] == 4, d
    assert d["n_pares"] == 80
    assert "por_operacao" in d
    assert abs(d["desvio_entre_sessoes"]) < 1e-9, (
        "sessões idênticas deveriam ter desvio zero entre elas")

def test_semente_torna_o_sorteio_reprodutivel() -> None:
    a = CT.controle_pareado(_entradas(3), lambda t, d: 0.1, semente=9)
    b = CT.controle_pareado(_entradas(3), lambda t, d: 0.1, semente=9)
    assert [p.controles for p in a] == [p.controles for p in b]

def test_jitter_impede_controle_identico_a_entrada() -> None:
    import random

    rng = random.Random(1)
    instantes = CT.sorteia_instantes(T0, n=50, jitter_s=120, rng=rng)
    assert any(t != T0 for t in instantes)
    assert all(abs((t - T0).total_seconds()) <= 120 for t in instantes)
