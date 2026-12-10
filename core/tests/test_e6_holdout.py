from __future__ import annotations

import re
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
RAIZ = CORE.parent
RELATORIO = RAIZ / "research/wbl_research/relatorio.py"
BANCO = RAIZ / "research/wbl_research/mercado/banco.py"

sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(RAIZ / "research"))

def test_e6_existe_divisao_entre_calibracao_e_teste():
    fonte = RELATORIO.read_text()

    tem = re.search(r"holdout|calibra|treino|teste|out.of.sample|oos",
                    fonte, re.I) is not None

    assert tem, (
        "`relatorio.py` não menciona calibração nem holdout: roda a mesma "
        "estratégia sobre todos os dias e avalia no mesmo conjunto. O "
        "'nível B' da A9 é in-sample (achado E6).")

def test_e6_a_divisao_e_por_dia_nao_por_operacao():
    fonte = RELATORIO.read_text()
    if not re.search(r"holdout|calibra", fonte, re.I):
        import pytest
        pytest.skip("sem divisão ainda; coberto pelo teste anterior")

    trecho = fonte[max(0, fonte.lower().find("holdout") - 400):
                   fonte.lower().find("holdout") + 800].lower()

    assert "sess" in trecho or "dia" in trecho or "dias" in trecho, (
        "a divisão parece ser por trade, não por dia: operações do mesmo "
        "pregão compartilham regime e vazam de um conjunto para o outro")

def test_e6_o_relatorio_declara_qual_conjunto_usou():
    fonte = RELATORIO.read_text()
    if not re.search(r"holdout|calibra", fonte, re.I):
        import pytest
        pytest.skip("sem divisão ainda; coberto pelo primeiro teste")

    assert re.search(r"conjunto|amostra|in.sample|out.of.sample", fonte, re.I), (
        "o relatório divide os dados mas não diz em qual conjunto o número "
        "saiu — a leitura continua ambígua")

def test_e6_com_poucos_dias_avisa_em_vez_de_fingir():
    from wbl_research.avaliacao.portao import MIN_SESSOES
    assert MIN_SESSOES >= 20, (
        "o mínimo de sessões caiu; o holdout fica ainda mais frágil")

def test_e6_a_divisao_por_dia_separa_de_verdade():
    from wbl_research.relatorio import _separa_holdout

    dados = {f"2026-11-{d:02d}": {"sha": f"h{d}"} for d in range(1, 11)}
    treino, teste, nota = _separa_holdout(dados)

    assert treino and teste, f"não dividiu: treino={list(treino)} teste={list(teste)}"
    assert not (set(treino) & set(teste)), "o mesmo dia nos dois conjuntos"
    assert set(treino) | set(teste) == set(dados), "perdeu dia na divisão"
    assert "teste" in nota.lower(), nota

def test_e6_a_divisao_mantem_ordem_cronologica():
    from wbl_research.relatorio import _separa_holdout

    dados = {f"2026-11-{d:02d}": {"sha": f"h{d}"} for d in range(1, 11)}
    treino, teste, _ = _separa_holdout(dados)

    assert max(treino) < min(teste), (
        f"o conjunto de teste não é o mais recente: treino até {max(treino)}, "
        f"teste a partir de {min(teste)}")

def test_e6_um_dia_nao_finge_holdout():
    from wbl_research.relatorio import _separa_holdout

    treino, teste, nota = _separa_holdout({"2026-12-03": {"sha": "h"}})

    assert not teste, "inventou um conjunto de teste a partir de 1 dia"
    assert "in-sample" in nota.lower() or "IN-SAMPLE" in nota, (
        f"não avisou que com 1 dia a medição é in-sample: {nota!r}")

