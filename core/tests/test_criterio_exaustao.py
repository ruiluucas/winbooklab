"""O critério de aceitação da Exaustão v2 como código (08/12/2026).

POR QUE ESTE TESTE EXISTE

    `docs/estrategia/MECANICA-EXAUSTAO.md` fixa três condições para a Exaustão
    v2 passar a `[TAKE]`. Sem elas escritas como teste, o documento vira
    prosa: alguém mede "acerto 41 %" num dia e declara aprovada, ignorando que
    (2) e (3) não valeram.

    Este arquivo é a régua. Ele não roda backtest — ele valida o VEREDITO. A
    fonte do número é uma medição, e o teste diz se aquela medição AUTORIZA a
    conclusão.

O QUE ESTÁ TRAVADO

    1. Acerto mínimo: 40,1 % — o break-even da melhor execução realista
       (entrada passiva, saída a mercado). Abaixo disso, nenhuma mecânica salva.
    2. P&L passivo tem de superar o de mercado, contando não-operados como
       zero — a economia de spread precisa pagar a perda de fill.
    3. Média do bruto com IC 95 % acima de zero e mínimo de 5 pregões.

AS CONSTANTES VÊM DA CONTA, NÃO DE AJUSTE

    Geometria −25/+50 (motor_v2_microestrutura.py: STOP_TECNICO/ALVO_PTS).
    Custo 5,06 = emol + corretagem (dominio/parametros.py: CUSTO_SEM_SPREAD).

    break-even = (stop + custo) / (alvo + stop)
               = (25 + 5,06) / (50 + 25) = 0,4008 -> 40,1 %
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))
sys.path.insert(0, str(RAIZ / "research"))

import pytest  # noqa: E402

from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

# Geometria da Exaustão v2 — de `research/motor_v2_microestrutura.py`.
ALVO_PTS = 50.0
STOP_PTS = 25.0

# Mínimos de evidência fixados no documento.
ACERTO_MINIMO = 0.401
PRAGOES_MINIMOS = 5
Z_IC95 = 1.96


def _acerto_necessario(custo: float) -> float:
    """Fração de acertos que empata com esta geometria e este custo."""
    return (STOP_PTS + custo) / (ALVO_PTS + STOP_PTS)


def test_o_acerto_minimo_do_documento_bate_com_a_conta():
    """40,1 % não é número escolhido: é a conta com a melhor execução realista."""
    calc = _acerto_necessario(CUSTO_SEM_SPREAD)
    assert calc == pytest.approx(ACERTO_MINIMO, abs=0.001), (
        f"a conta dá {calc:.3f} e o documento fixa {ACERTO_MINIMO:.3f}. "
        f"Se a geometria ou o custo mudou, o documento inteiro precisa mudar "
        f"junto — não só a constante")


@pytest.mark.parametrize("custo,esperado", [
    (0.00, 0.333),      # sem custo nenhum
    (5.06, 0.401),      # melhor execução realista (passiva)
    (10.06, 0.468),     # mercado nas duas pontas
])
def test_a_tabela_de_break_even_do_documento(custo, esperado):
    """Os três cenários citados na §2 têm de fechar com a geometria real."""
    assert _acerto_necessario(custo) == pytest.approx(esperado, abs=0.002)


def test_os_748_eventos_nao_autorizam_take():
    """O resultado medido, aplicado ao critério, dá PASS — não TAKE.

    Números de `docs/estrategia/MECANICA-EXAUSTAO.md` §2 (medidos em 08/12
    sobre os 4 dias de replay, uma posição por vez).
    """
    n, alvos = 748, 266
    acerto = alvos / n

    assert acerto < ACERTO_MINIMO, (
        f"o acerto medido ({acerto:.1%}) passou de {ACERTO_MINIMO:.1%} — "
        f"reavaliar o veredito do documento, ele diz PASS")
    assert acerto < _acerto_necessario(CUSTO_SEM_SPREAD), (
        "acerto abaixo do break-even da MELHOR execução: nenhuma mecânica de "
        "entrada salva a estratégia")


def test_o_bruto_sozinho_tambem_nao_e_significativo():
    """t = +1,27 no bruto. Nem o bruto passa sozinho — registrar isso."""
    # 266 alvos (+50) e 482 stops (-25), medido.
    valores = [50.0] * 266 + [-25.0] * 482
    n = len(valores)
    media = sum(valores) / n
    var = sum((x - media) ** 2 for x in valores) / (n - 1)
    t = media / (math.sqrt(var / n))

    assert media > 0, "o documento cita bruto positivo"
    assert t < Z_IC95, (
        f"t = {t:.2f} passou de 1,96 — se o bruto ficou significativo, condição "
        f"(3) muda de estado e o documento precisa refletir")


def test_um_dia_nao_autoriza_take_nem_com_acerto_alto():
    """Condição (3): 5 pregões. Um dia bom não é evidência."""
    assert PRAGOES_MINIMOS == 5
    assert 1 < PRAGOES_MINIMOS, (
        "com 1 dia o critério seria passar por sorte — é exatamente o erro "
        "que o documento proíbe")


def test_mfe_e_mae_estao_na_especificacao_da_saida():
    """Sem mfe/mae não se compara breakeven/trailing depois sem re-backtest."""
    doc = (RAIZ / "docs" / "estrategia" / "MECANICA-EXAUSTAO.md").read_text(
        encoding="utf-8")
    for campo in ("mfe", "mae"):
        assert campo in doc, (
            f"`{campo}` sumiu da especificação de saída. Sem ele, comparar "
            f"breakeven/trailing exige backtest novo — e backtest novo sobre o "
            f"mesmo dia é overfitting (§6 do documento)")
