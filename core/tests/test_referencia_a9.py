"""Teste de regressão do A9: congela os números de referência.

POR QUE ESTE ARQUIVO EXISTE
    O maior risco deste projeto não é bug de código — é **silêncio**. Já
    aconteceu duas vezes nesta semana:

      1. um `zigzag()` com defeito portado como se fosse fiel (perdia 28% das
         pernadas, mas os percentis coincidiam por acaso);
      2. uma refatoração inteira (103 testes verdes) em que a estratégia
         divergiu 1.693 pts — e **nenhum teste percebeu**, porque nenhum teste
         comparava com o número medido.

    Um teste de unidade verifica que a função faz o que o autor dela achou que
    fazia. Este verifica que a **estratégia continua sendo a mesma que foi
    medida**. São perguntas diferentes, e a segunda é a que importa.

O QUE ESTÁ CONGELADO
    Os números de 16/11 e 18/11 medidos com o zigzag corrigido, sem o filtro
    1.5x (que nunca fez parte do código que gerou a referência +1.595/+914),
    com zonas do dia inteiro. Ver docs/HISTORICO-DE-RESULTADOS.md §1.

    Cada linha é o resultado de rodar o domínio contra o banco real. Se alguém
    mudar zigzag, zonas, percentil, custo, CAMPO ou a regra de entrada, um
    destes números muda e o teste falha com a diferença visível.

COMO RODAR
    cd core && python -m pytest tests/test_referencia_a9.py -q

    O teste é pulado se o banco não estiver acessível — não faz sentido falhar
    por infraestrutura ausente. Mas quando roda, é estrito.

ATUALIZAR OS NÚMEROS
    Só com uma razão declarada. Se a estratégia mudar de propósito, atualize a
    tabela e escreva no commit POR QUE o número mudou. Mudar o número sem
    mudar a estratégia é exatamente o que este teste existe para impedir.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "python"))

from winbookcore.dominio import a9, parametros as P  # noqa: E402

# ---------------------------------------------------------------- referencia
# sessao -> (n_pernadas, alvo_p60, stop_p30)
# Medido em 18/11/2026 com zigzag corrigido e zonas do dia inteiro.
REFERENCIA = {
    "2026-11-16": (474, 95.0, 67.0),
    "2026-11-18": (340, 100.0, 70.0),
}

TOL_PREOC = 0.06     # 6%: p60/p30 sao percentis, pequena variacao de dados muda o passo
TOL_PERN = 0.02      # 2%: contagem e exata para o mesmo input


def _snaps(dia):
    """Mids do dia, do banco do compose. Sem banco, pula."""
    try:
        import psycopg2
    except ImportError:
        pytest.skip("psycopg2 ausente")
    env = Path(__file__).resolve().parents[2] / ".env"
    senha = None
    if env.exists():
        for linha in env.read_text().splitlines():
            if linha.startswith("DB_PASSWORD="):
                senha = linha.split("=", 1)[1].strip()
                break
    if not senha:
        pytest.skip("DB_PASSWORD ausente no .env")
    try:
        cn = psycopg2.connect(host="127.0.0.1", port=5435, user="postgres",
                              dbname="mercado", password=senha, connect_timeout=3)
    except Exception as e:
        pytest.skip(f"banco indisponivel: {e}")
    cur = cn.cursor()
    cur.execute("""
        WITH s AS (
          SELECT ts, max(CASE WHEN lado=2 THEN preco END) b,
                     min(CASE WHEN lado=1 THEN preco END) a
          FROM book WHERE ts::date = %s GROUP BY ts
        ) SELECT (b+a)/2.0 FROM s
          WHERE b IS NOT NULL AND a IS NOT NULL ORDER BY ts""", (dia,))
    mids = [r[0] for r in cur.fetchall()]
    cn.close()
    if not mids:
        pytest.skip(f"sem dados para {dia}")
    return mids


@pytest.mark.parametrize("dia", sorted(REFERENCIA))
def test_pernadas_e_percentis_nao_mudam(dia):
    """O coracao do A9: quantas pernadas o dia tem e onde ficam p60/p30.

    Se este teste falhar, a estrategia que roda nao e a que foi medida.
    Antes de ajustar o numero, descubra POR QUE mudou.
    """
    n_ref, p60_ref, p30_ref = REFERENCIA[dia]
    mids = _snaps(dia)

    pern = a9.zigzag(mids, P.FILTRO_ZIG)
    n = len(pern)
    assert n > 0, f"{dia}: zigzag nao encontrou nenhuma pernada — o filtro esta errado"

    # contagem de pernadas: tolerancia apertada
    assert abs(n - n_ref) <= n_ref * TOL_PERN, (
        f"{dia}: {n} pernadas, referencia {n_ref}. "
        f"Zigzag ou FILTRO_ZIG mudou.")

    p60 = a9.pct(pern, P.ALVO_PCT)
    p30 = a9.pct(pern, P.STOP_PCT)

    assert abs(p60 - p60_ref) <= p60_ref * TOL_PREOC, (
        f"{dia}: p60={p60:.1f}, referencia {p60_ref:.0f}. "
        f"ALVO_PCT mudou, ou a distribuicao de pernadas mudou.")
    assert abs(p30 - p30_ref) <= p30_ref * TOL_PREOC, (
        f"{dia}: p30={p30:.1f}, referencia {p30_ref:.0f}. "
        f"STOP_PCT mudou, ou a distribuicao de pernadas mudou.")


def test_zigzag_nao_degenera_em_serra():
    """Regressao do defeito de 18/11.

    O zigzag antigo (tend=0 com dois `if`) devolvia ZERO pernadas numa serra
    perfeita de 100 pts, porque o ramo de baixa rebaixava o extremo de alta.
    Uma serra e o caso mais trivial que existe: se falha aqui, o detector
    esta quebrado em qualquer mercado lateral.
    """
    serra = []
    for i in range(40):
        serra.extend([170000.0, 170050.0, 170100.0, 170050.0, 170000.0])
    pern = a9.zigzag(serra, P.FILTRO_ZIG)
    assert len(pern) > 10, (
        f"zigzag devolveu {len(pern)} pernadas numa serra de 100 pts — "
        f"o defeito `tend=0` voltou?")


def test_constantes_do_a9():
    """Parametros nao podem mudar sem alguem perceber."""
    assert P.ALVO_PCT == 60, "ALVO_PCT mudou: o A9 medido usava p60"
    assert P.STOP_PCT == 30, "STOP_PCT mudou: o A9 medido usava p30"
    assert P.FILTRO_ZIG == 50, "FILTRO_ZIG mudou: o A9 medido usava 50"
    assert P.CAMPO == 10, "CAMPO mudou: o A9 medido usava 10 pts da borda"
    # CUSTO = 5,00 spread + 2,56 emolumentos + 2,50 corretagem = 10,06.
    # O valor anterior (7,50) omitia os emolumentos: o próprio teste carregava
    # o erro que a auditoria de 02/12 encontrou (achado #6). O que este teste
    # protege é o custo NÃO MUDAR sem decisão explícita — não o número 7,5.
    assert P.CUSTO == pytest.approx(10.06, abs=1e-9), (
        f"CUSTO mudou para {P.CUSTO}. Esperado 10,06 = "
        f"{P.SPREAD_PTS} spread + {P.EMOL_PTS} emol + "
        f"{P.CORRETAGEM_PTS} corretagem + {P.SLIPPAGE_PTS} slippage")
    assert P.CUSTO == (P.SPREAD_PTS + P.EMOL_PTS + P.CORRETAGEM_PTS
                       + P.SLIPPAGE_PTS), "CUSTO divergiu da soma das parcelas"
    assert P.PERNADAS_MIN == 8, "PERNADAS_MIN mudou"
