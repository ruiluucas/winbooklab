"""O teto do lote: 600 está CERTO, e a conta que o justifica não pode sumir.

HISTÓRICO (medido 03/12/2026, registrado em `adaptadores/mt5.py`)
    A chave é que o lote NÃO é a taxa por segundo — é taxa × intervalo de poll:

        p50 544/s × 0,05 s =  27 ticks por poll
        p95 1.827/s × 0,05 s =  91
        máx 2.318/s × 0,05 s = 116

    600 cobre o pior caso com 5× de folga.

    SUBIR PARA 2.000 JÁ FOI TENTADO E QUEBROU A CAPTURA:
        2.000 × 20 Hz = 40.000 linhas/s atravessando RPyC. Medido: ciclo de
        60.048 ms, watchdog disparando, ponte travada, captura parada.
        "Dimensionar por quantos ticks o mercado faz, sem olhar o custo de
        serialização POR POLL, transforma medição correta em defeito pior."

    O 15,3% DE PERDA era com `COUNT_TICKS = 150` — não 600:
        150 linhas continham 5 `msc` únicos (145 repetidos) num segundo com
        177 negócios. Subir para 600 resolveu esse caso.

POR QUE EU IA MUDAR ISSO, E POR QUE ESTAVA ERRADO (04/12/2026)
    Medi 124 segundos com EXATAMENTE 600 ticks e concluí "o lote satura".
    Conclusão errada. A medição do span mostrou:

        span de RECEBIMENTO (ts)   : 164 ms   — comprimido
        span de MERCADO (time_msc) : 906 ms   — até 2.121 ms

    600 ticks de mercado em 164 ms de recebimento não são um poll ao vivo:
    é recuperação de histórico (o `_recupera_buraco` do N1) pedindo uma
    janela grande de uma vez. O lote cheio ali é o comportamento CORRETO.

O QUE ESTES TESTES TRAVAM
    1. O teto é 600 e cobre a taxa de rajada por poll (não por segundo).
    2. O alarme acompanha o teto.
    3. A conta (taxa × 0,05) continua documentada — sem ela alguém "sobe
       para 2.000" de novo.
    4. A observabilidade (`lotes_saturados`) continua existindo.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
MT5 = CORE / "python/winbookcore/adaptadores/mt5.py"

sys.path.insert(0, str(CORE / "python"))

#: Intervalo do poll do coletor (s). É o divisor que transforma taxa/s em lote.
INTERVALO_POLL_S = 0.05
#: Rajada máxima medida em 03/12 (ticks/s). O lote precisa cobrir × 0,05.
RAJADA_MAXIMA_S = 2_318


def _const(nome: str) -> float:
    from winbookcore.adaptadores import mt5
    return getattr(mt5, nome)


def test_o_teto_cobre_a_rajada_POR_POLL_nao_por_segundo():
    """A conta certa: 2.318/s × 0,05 s = 116 por lote. 600 dá 5x de folga."""
    teto = _const("COUNT_TICKS")
    necessario = RAJADA_MAXIMA_S * INTERVALO_POLL_S

    assert teto >= necessario, (
        f"COUNT_TICKS={teto} não cobre {necessario:.0f} ticks do pior poll "
        "(rajada × intervalo). O lote cortaria no meio da rajada.")

    folga = teto / necessario
    assert folga >= 3, (
        f"folga de {folga:.1f}x é apertada; o desenho original tinha 5x "
        f"({teto}/{necessario:.0f}). Rever antes de reduzir.")


def test_o_teto_nao_foi_para_2000():
    """2.000 já quebrou a captura — 40.000 linhas/s via RPyC."""
    teto = _const("COUNT_TICKS")

    assert teto < 2_000, (
        f"COUNT_TICKS={teto}. O valor 2.000 JÁ FOI TESTADO e derrubou a "
        "captura: 2.000 × 20 Hz = 40.000 linhas/s atravessando RPyC, ciclo "
        "de 60 s, watchdog disparando, ponte travada. Ver o comentário em "
        "adaptadores/mt5.py antes de subir de novo.")


def test_o_alarme_acompanha_o_teto():
    """`SATURACAO_LOTE` é o aviso de 'pode haver mais'; divergir mente."""
    assert _const("SATURACAO_LOTE") == _const("COUNT_TICKS"), (
        "SATURACAO_LOTE != COUNT_TICKS: o alarme dispara no valor errado")


def test_a_conta_por_poll_continua_documentada():
    """Sem a conta, alguém 'sobe para 2.000' de novo e derruba a captura."""
    fonte = MT5.read_text()
    i = fonte.find("COUNT_TICKS")
    bloco = fonte[:i]

    assert "0,05" in bloco or "0.05" in bloco, (
        "o comentário perdeu a conta taxa × intervalo de poll — é ela que "
        "impede o erro de dimensionar por taxa/s")
    assert "40.000" in bloco or "40000" in bloco, (
        "o comentário perdeu o registro de que 2.000 quebrou a captura "
        "(40.000 linhas/s). Sem essa memória, o erro se repete")


def test_o_contador_de_saturacao_continua():
    """Contrapositivo: o contador é a observabilidade. Não pode sumir."""
    fonte = MT5.read_text()
    assert re.search(r"self\.lotes_saturados\s*=", fonte), (
        "`self.lotes_saturados` não é inicializado")
    assert re.search(r"self\.lotes_saturados\s*\+=", fonte), (
        "`self.lotes_saturados` nunca incrementa: conta zero para sempre e a "
        "saturação volta a ser invisível")


def test_o_15_por_cento_era_com_lote_de_150_nao_600():
    """A medição histórica de 15,3% de perda foi com COUNT_TICKS=150.

    Confundir os dois números faz parecer que 600 também perde 15,3% — foi
    o erro que quase me levou a subir o teto sem necessidade.
    """
    fonte = MT5.read_text()
    i = fonte.find("SATURAÇÃO DETECTADA")
    trecho = fonte[i:i + 900] if i > 0 else fonte

    if "15,3%" in trecho or "15.3%" in trecho:
        assert "150" in trecho, (
            "o comentário cita 15,3% de perda sem dizer que era com lote de "
            "150 — lido isolado, parece a taxa do lote de 600")
