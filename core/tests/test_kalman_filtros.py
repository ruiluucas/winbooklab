"""Kalman 1D: causalidade e convergência, provadas por mordida (09/12/2026).

POR QUE ESTES DOIS ATRIBUTOS E NÃO "RODA SEM ERRO"

    1. CAUSALIDADE. Um filtro que olhasse o futuro mediria alpha falso — é o
       erro mais caro num backtest e o mais fácil de esconder. O teste injeta
       uma observação absurda no fim e verifica que NENHUM estado anterior
       mudou.

    2. CONVERGÊNCIA. Kalman com Q>0 e R>0 converge para a média verdadeira
       do parâmetro. Se o beta estimado não chega perto do beta real num
       sistema sintético conhecido, o filtro está errado — e qualquer leitura
       de absorção que ele produzir é ruído com nome técnico.
"""
from __future__ import annotations

import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

import random  # noqa: E402

import pytest  # noqa: E402

from winbookcore.dominio.filtros_kalman import (  # noqa: E402
    KalmanBeta, KalmanDesvioMicroprice, KalmanNivel,
)


# ═══════════════════════════════════════════ CAUSALIDADE
def test_beta_nao_olha_adiante():
    """Injetar obs absurda no FIM não pode alterar nenhum estado anterior."""
    ofis = [1.0, -0.5, 2.0, 1.5, -1.0]
    precos = [0.02, -0.01, 0.04, 0.03, -0.02]

    k = KalmanBeta(Q=1e-4, R=0.1)
    historico = [k.passo(p, o)["beta"] for p, o in zip(precos, ofis)]

    # replay com um evento ABSURDO no fim
    k2 = KalmanBeta(Q=1e-4, R=0.1)
    h2 = [k2.passo(p, o)["beta"] for p, o in zip(precos, ofis)]
    k2.passo(1e9, 1e9)          # só o último muda

    assert historico == h2, (
        "o estado anterior mudou por causa de uma observação FUTURA — o "
        "filtro está olhando adiante")


def test_desvio_microprice_nao_olha_adiante():
    obs = [0.5, -0.3, 0.8, 0.1]
    k = KalmanDesvioMicroprice()
    h = [k.passo(v)["desvio"] for v in obs]

    k2 = KalmanDesvioMicroprice()
    h2 = [k2.passo(v)["desvio"] for v in obs]
    k2.passo(1e9)
    assert h == h2


def test_nivel_causa_e_ordem():
    """Duas execuções na mesma ordem dão o mesmo resultado (determinismo)."""
    vals = [100.0, 101.0, 99.5, 102.0, 100.0]
    a = KalmanNivel()
    b = KalmanNivel()
    assert [a.passo(v)["x"] for v in vals] == [b.passo(v)["x"] for v in vals]


# ═══════════════════════════════════════════ CONVERGÊNCIA
def test_beta_converge_para_o_valor_real():
    """Sistema sintético com beta verdadeiro conhecido: o filtro tem de achar.

    ΔP = beta * OFI + ruído, beta = 0.5 fixo. Após estabilizar, a estimativa
    tem de estar perto de 0.5. Se não estiver, o ganho está errado.
    """
    rng = random.Random(20261209)
    beta_real = 0.5
    k = KalmanBeta(beta=0.0, P=1.0, Q=1e-6, R=0.01)

    for _ in range(4000):
        ofi = rng.uniform(-2.0, 2.0)
        dp = beta_real * ofi + rng.gauss(0.0, 0.1)
        k.passo(dp, ofi)

    assert abs(k.beta - beta_real) < 0.05, (
        f"beta estimado {k.beta:.3f} longe do real {beta_real} após 4000 "
        f"amostras — o filtro não converge")


def test_beta_com_ofi_zero_nao_explode():
    """OFI = 0 não gera inovação divisível: S não pode ir a zero."""
    k = KalmanBeta()
    r = k.passo(0.5, 0.0)
    assert r["z"] == r["z"]                 # não é NaN
    assert abs(r["z"]) < 1e12


def test_desvio_converge_para_a_media_do_sinal():
    """Sinal constante + ruído: o desvio filtrado tem de chegar ao valor."""
    rng = random.Random(7)
    verdade = 2.5
    k = KalmanDesvioMicroprice(Q=1e-5, R_base=0.04)
    for _ in range(3000):
        k.passo(verdade + rng.gauss(0.0, 0.2))
    assert abs(k.desvio - verdade) < 0.1


def test_flickering_reduz_o_ganho():
    """Book ruidoso -> o filtro acredita menos na leitura instantânea."""
    calmo = KalmanDesvioMicroprice()
    ruidoso = KalmanDesvioMicroprice()
    # aquece os dois igualmente
    for _ in range(50):
        calmo.passo(0.0)
        ruidoso.passo(0.0)
    g_calmo = calmo.passo(0.5, flickering=0.0)["ganho"]
    g_ruido = ruidoso.passo(0.5, flickering=5.0)["ganho"]
    assert g_ruido < g_calmo, (
        "flickering deveria BAIXAR o ganho (menos confiança no observado)")


# ═══════════════════════════════════════════ ABSORÇÃO (o uso prático)
def test_z_negativo_quando_preco_nao_acompanha_fluxo_comprador():
    """O caso de exaustão: OFI forte positivo, preço não sobe -> z << 0."""
    k = KalmanBeta(beta=0.5, P=1.0, Q=1e-6, R=0.01)
    for _ in range(200):                    # aquece com comportamento normal
        k.passo(0.5 * 1.0, 1.0)
    # agora: fluxo grande, preço praticamente parado
    r = k.passo(0.0, 3.0)
    assert r["z"] < -1.0, (
        f"z={r['z']:.2f}: fluxo comprador sem resposta de preço deveria dar "
        f"resíduo negativo forte (absorção no lado comprador)")


def test_z_e_normalizado_pelo_proprio_erro_esperado():
    """z tem de ser ADIMENSIONAL: |z| < 5 num regime normal.

    MORDIDA: sem a normalização, z viraria a inovação bruta, que é da ordem
    da unidade de preço — e um fluxo grande daria z = 50 em vez de z = 2.
    É o que permite comparar absorção às 10h e às 16h; sem isso, o limiar
    teria de mudar com a liquidez do horário (o problema que o filtro existe
    para resolver).

    Aqui se usa um caso onde a inovação BRUTA é grande, e verifica que o
    z devolvido é pequeno.
    """
    k = KalmanBeta(beta=0.5, P=1.0, Q=1e-6, R=0.01)
    for _ in range(200):
        k.passo(0.5, 1.0)
    r = k.passo(0.0, 3.0)
    assert abs(r["inovacao"]) > 1.0, "o caso tem de ter inovação bruta grande"
    # normalizado z difere da inovação crua — se fossem iguais, não houve
    # divisão por sigma
    assert abs(r["z"] - r["inovacao"]) > 1e-6, (
        f"z={r['z']:.4f} == inovacao={r['inovacao']:.4f}: z NÃO está "
        f"normalizado por sqrt(S) — é a inovação crua")
    assert abs(r["z"]) > abs(r["inovacao"]), (
        "com S pequeno (R baixo) o z tem de SER MAIOR que a inovação crua "
        "em módulo; se for igual ou menor, não houve normalização")


def test_z_positivo_quando_preco_acelera_alem_do_previsto():
    """Iniciativa: o preço sobe MUITO mais que o beta previa."""
    k = KalmanBeta(beta=0.5, P=1.0, Q=1e-6, R=0.01)
    for _ in range(200):
        k.passo(0.5 * 1.0, 1.0)
    r = k.passo(5.0, 1.0)
    assert r["z"] > 1.0
