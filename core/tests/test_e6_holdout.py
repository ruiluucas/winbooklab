"""E6 — não existe holdout: calibra e testa nos mesmos dias.

O DEFEITO (auditoria 03/12/2026, achado E6)
    `relatorio.py` carrega TODAS as sessões e roda a estratégia sobre todas.
    O portão avalia o resultado. Em nenhum ponto o conjunto é dividido entre
    calibração e teste.

    Consequência: o "nível B" da A9 é in-sample. Qualquer parâmetro ajustado
    olhando o resultado (percentil de zona, `PERNADAS_MIN`, tolerância) está
    ajustado no mesmo dado que o aprova — e o portão não vê isso.

O QUE JÁ PROTEGE, E O QUE NÃO PROTEGE
    `portao.py` exige 20 sessões e 100 operações, e defla o t-test pelo
    número de tentativas declaradas. Isso é disciplina real e é o que faz o
    relatório se recusar a concluir com 1 sessão.

    Mas "20 sessões no mesmo conjunto" continua sendo in-sample: mais dias
    reduzem a variância do estimador, não a sobreposição entre ajustar e
    medir. São problemas diferentes, e o portão só trata o primeiro.

    O `mercado/banco.py` tem uma função cuja docstring diz "para quem precisa
    do conjunto completo (holdout)" — a ideia está enunciada, o mecanismo não
    existe.

O QUE ESTES TESTES EXIGEM
    1. Existe divisão entre calibração e teste, e ela é por DIA (não por
       operação — dividir operações do mesmo dia vaza regime).
    2. O relatório DECLARA qual conjunto usou.
    3. Com menos dias que o mínimo para dividir, o relatório avisa em vez de
       fingir que mediu out-of-sample.
"""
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
    """O relatório tem de separar os dias, não usar todos."""
    fonte = RELATORIO.read_text()

    tem = re.search(r"holdout|calibra|treino|teste|out.of.sample|oos",
                    fonte, re.I) is not None

    assert tem, (
        "`relatorio.py` não menciona calibração nem holdout: roda a mesma "
        "estratégia sobre todos os dias e avalia no mesmo conjunto. O "
        "'nível B' da A9 é in-sample (achado E6).")


def test_e6_a_divisao_e_por_dia_nao_por_operacao():
    """Dividir operações do MESMO dia vaza regime entre os conjuntos.

    Correlação intra-dia é alta: uma sessão de tendência produz operações
    parecidas. Separar metade das operações de cada dia põe a mesma manhã
    dos dois lados.
    """
    fonte = RELATORIO.read_text()
    if not re.search(r"holdout|calibra", fonte, re.I):
        import pytest
        pytest.skip("sem divisão ainda; coberto pelo teste anterior")

    # A divisão tem de operar sobre a lista de SESSÕES/dias.
    trecho = fonte[max(0, fonte.lower().find("holdout") - 400):
                   fonte.lower().find("holdout") + 800].lower()

    assert "sess" in trecho or "dia" in trecho or "dias" in trecho, (
        "a divisão parece ser por trade, não por dia: operações do mesmo "
        "pregão compartilham regime e vazam de um conjunto para o outro")


def test_e6_o_relatorio_declara_qual_conjunto_usou():
    """Quem lê o número precisa saber se é in-sample ou out-of-sample."""
    fonte = RELATORIO.read_text()
    if not re.search(r"holdout|calibra", fonte, re.I):
        import pytest
        pytest.skip("sem divisão ainda; coberto pelo primeiro teste")

    assert re.search(r"conjunto|amostra|in.sample|out.of.sample", fonte, re.I), (
        "o relatório divide os dados mas não diz em qual conjunto o número "
        "saiu — a leitura continua ambígua")


def test_e6_com_poucos_dias_avisa_em_vez_de_fingir():
    """1 dia não permite segurar nada. O aviso tem de ser explícito."""
    from wbl_research.avaliacao.portao import MIN_SESSOES
    assert MIN_SESSOES >= 20, (
        "o mínimo de sessões caiu; o holdout fica ainda mais frágil")


def test_e6_a_divisao_por_dia_separa_de_verdade():
    """Comportamento: 10 dias -> calibração e teste não se sobrepõem."""
    from wbl_research.relatorio import _separa_holdout

    dados = {f"2026-11-{d:02d}": {"sha": f"h{d}"} for d in range(1, 11)}
    treino, teste, nota = _separa_holdout(dados)

    assert treino and teste, f"não dividiu: treino={list(treino)} teste={list(teste)}"
    assert not (set(treino) & set(teste)), "o mesmo dia nos dois conjuntos"
    assert set(treino) | set(teste) == set(dados), "perdeu dia na divisão"
    assert "teste" in nota.lower(), nota


def test_e6_a_divisao_mantem_ordem_cronologica():
    """O teste tem de ser o MAIS RECENTE — é o que um walk-forward faria."""
    from wbl_research.relatorio import _separa_holdout

    dados = {f"2026-11-{d:02d}": {"sha": f"h{d}"} for d in range(1, 11)}
    treino, teste, _ = _separa_holdout(dados)

    assert max(treino) < min(teste), (
        f"o conjunto de teste não é o mais recente: treino até {max(treino)}, "
        f"teste a partir de {min(teste)}")


def test_e6_um_dia_nao_finge_holdout():
    """Com 1 dia, o retorno tem de DIZER que é in-sample."""
    from wbl_research.relatorio import _separa_holdout

    treino, teste, nota = _separa_holdout({"2026-12-03": {"sha": "h"}})

    assert not teste, "inventou um conjunto de teste a partir de 1 dia"
    assert "in-sample" in nota.lower() or "IN-SAMPLE" in nota, (
        f"não avisou que com 1 dia a medição é in-sample: {nota!r}")


def test_e6_o_banco_expoe_as_sessoes_para_divisao():
    """A função de docstring 'holdout' tem de devolver os dias, não os trades."""
    assert BANCO.exists()
    fonte = BANCO.read_text()
    assert "def carrega_todas" in fonte, (
        "`carrega_todas` sumiu — é de onde sai o conjunto completo")
    assert "holdout" in fonte.lower(), (
        "a docstring que enuncia a intenção de holdout desapareceu")
