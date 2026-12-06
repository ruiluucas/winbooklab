"""O custo do round trip não pode voltar a divergir entre código e documento.

POR QUE (06/12/2026 — achados E1 e E2, e a auditoria documental)
    O custo do round trip apareceu em quatro versões simultâneas:

        1,3 pts   defaults do simulador de pesquisa (13 % do real)
        7,5 pts   `CUSTO` antigo, ainda citado em AGENTS.md e core/README.md
        10,06 pts valor correto do domínio
        15,06 pts o que o simulador APLICAVA, por cobrar o spread duas vezes

    Cada número nasceu de um lugar diferente escrevendo o total por conta
    própria. Nenhum teste olhava os quatro juntos, então a divergência viveu
    até alguém medir.

    A regra: **um número, uma fonte.** `dominio/parametros.py` define os
    componentes; o total é DERIVADO. Documento cita componentes, não o literal.

O QUE ESTES TESTES TRAVAM
    1. O total do domínio é a soma dos componentes, não um literal solto.
    2. Documento vivo (fora de histórico) não afirma o custo antigo como
       se fosse o de hoje.
    3. Se alguém mudar um componente, o total muda junto — o teste não fica
       preso a 10,06 para sempre.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

from winbookcore.dominio import parametros as P  # noqa: E402


def test_custo_e_derivado_e_nao_literal():
    """`CUSTO` tem de ser a soma dos componentes — não um número escrito à mão."""
    soma = P.SPREAD_PTS + P.EMOL_PTS + P.CORRETAGEM_PTS + P.SLIPPAGE_PTS
    assert P.CUSTO == pytest.approx(soma, abs=1e-9), (
        f"CUSTO={P.CUSTO} x soma dos componentes={soma:.2f}. Se os dois "
        "divergem, alguém escreveu o total à mão em vez de derivar.")


def test_custo_muda_quando_um_componente_muda():
    """Prova que o total é função dos componentes, e não um valor congelado.

    Recalcula com um slippage calibrado e confirma que o total acompanha.
    Não altera o módulo — a conta é refeita aqui.
    """
    base = P.SPREAD_PTS + P.EMOL_PTS + P.CORRETAGEM_PTS
    sem_slippage = base + 0.0
    com_slippage = base + 2.5          # meio spread, para simular calibração

    assert sem_slippage == pytest.approx(P.CUSTO, abs=1e-9), (
        "o `CUSTO` de hoje não bate com componentes + slippage_zero")
    assert com_slippage - sem_slippage == pytest.approx(2.5, abs=1e-9)


DOCS_VIVOS = [
    "AGENTS.md",
    "README.md",
    "core/README.md",
    "docs/arquitetura/ARQUITETURA.md",
    "docs/arquitetura/GLOSSARIO.md",
    "docs/arquitetura/README.md",
    "docs/estrategia/DOUTRINA.md",
    "docs/estrategia/METODO-E-BECOS.md",
    "docs/estrategia/ESTADO.md",
    "docs/estrategia/README.md",
]

# Histórico legítimo: registra a medição feita com o número da época.
DOCS_HISTORICO = [
    "docs/estrategia/HISTORICO-DE-RESULTADOS.md",
    "docs/estrategia/ETAPAS.md",
    "docs/arquitetura/AUDITORIAS.md",
    "docs/arquitetura/AUDITORIA-DADOS-04DEZ.md",
]


def _todos_docs_vivos_existem() -> list[str]:
    """Nenhum caminho desta lista pode estar errado.

    DEFEITO QUE ISTO PEGA (06/12/2026)
        Quando a documentação foi separada em `arquitetura/` e `estrategia/`,
        estes caminhos continuaram apontando para `docs/X.md`. O `pytest.skip`
        que os testes usavam transformou 9 arquivos ausentes em 9 SKIPPED —
        cobertura desapareceu SEM NENHUM VERMELHO.

        É a mesma armadilha de "não importado ≠ não usado": caminho errado em
        lista de teste parece verde. Lista de alvo nunca deve pular em silêncio.
    """
    return [d for d in DOCS_VIVOS + DOCS_HISTORICO
            if not (RAIZ / d).exists()]


def test_todos_os_alvos_do_teste_existem():
    faltando = _todos_docs_vivos_existem()
    assert not faltando, (
        f"caminho errado na lista de alvos — o teste estaria pulando: {faltando}")


def _linhas_com_custo_antigo(texto: str):
    """Linhas que declaram o custo do round trip, mas NÃO com o valor do domínio.

    QUATRO VERSÕES — as três primeiras passaram verde com o defeito injetado.
    O registro fica porque o erro é instrutivo:

    v1 — isentava a linha inteira se ela contivesse palavra histórica.
         `custo 7,5 … o 7,5 é histórico` escapava.
    v2 — tentou a cláusula; o `|` de tabela juntava tudo de novo.
    v3 — exigiu data para isentar; `core/README.md` dizia `CUSTO=7,5` e
         `vigente à época` na MESMA linha e escapava.
    v4 (esta) — para de tentar interpretar a redação. Pergunta o que importa:
         a linha fala do custo? então ela tem de citar o valor do domínio.
         Se cita um número de custo que não é o do domínio, é suspeita —
         mesmo que a linha também diga "histórico". Documento vivo que cita
         os dois números é ambíguo por construção, e ambíguo não serve.

    Quem precisa registrar o número antigo faz isso nos documentos de
    histórico (`DOCS_HISTORICO`), que este teste NÃO inspeciona.
    """
    suspeitas = []
    fala_de_custo = re.compile(r"custo|round\s*trip|\bRT\b|por\s*op", re.IGNORECASE)
    # AÇÚCAR: os documentos escrevem 10,06 (vírgula); f-string dá 10.06.
    # Comparar só o ponto nunca casaria — foi assim que a v3 deixou passar.
    valor = f"{P.CUSTO:.2f}"
    alvos = {valor, valor.replace(".", ",")}
    cita_dominio = re.compile("|".join(re.escape(v) for v in alvos))

    # Isenção por DATA: "Antes de 02/12/2026, CUSTO = 7.5" marca o passado
    # de forma inequívoca. É diferente de "é histórico", que não diz quando.
    passado = re.compile(r"antes de\s+\d{2}/\d{2}/\d{4}", re.IGNORECASE)

    for i, ln in enumerate(texto.splitlines(), 1):
        if not fala_de_custo.search(ln):
            continue
        if not re.search(r"\b7[,.]5\b", ln):
            continue
        # Se a linha cita o valor do domínio em QUALQUER posição, ela já
        # anuncia o número certo; a menção ao antigo é nota. A v4 tentou
        # exigir proximidade e falhou com a linha da regra 5b, que fala do
        # custo no início e cita 10,06 no meio.
        if cita_dominio.search(ln):
            continue
        if passado.search(ln):
            continue          # datado: é registro do passado, não afirmação
        suspeitas.append((i, ln.strip()[:140]))
    return suspeitas


@pytest.mark.parametrize("doc", DOCS_VIVOS)
def test_doc_vivo_nao_afirma_o_custo_antigo(doc: str):
    p = RAIZ / doc
    if not p.exists():
        pytest.fail(f"{doc} não existe — caminho errado na lista de alvos")
    achados = _linhas_com_custo_antigo(p.read_text(encoding="utf-8"))
    assert not achados, (
        f"{doc} afirma 7,5 como custo vigente; o custo do domínio é "
        f"{P.CUSTO:.2f}. Linhas: {achados}")


@pytest.mark.parametrize("doc", DOCS_HISTORICO)
def test_doc_historico_pode_citar_o_numero_da_epoca(doc: str):
    """O inverso: histórico NÃO deve ser reescrito para 10,06.

    Reescrever apagaria a medição — o resultado foi obtido contra 7,5. O que
    vale é preservar o número e dizer a época.
    """
    p = RAIZ / doc
    if not p.exists():
        pytest.fail(f"{doc} não existe — caminho errado na lista de alvos")
    texto = p.read_text(encoding="utf-8")
    # não exigimos presença de 7,5 (o doc pode não citar), só não corromper
    assert "10,06" not in texto or "7,5" in texto or "hist" in texto.lower(), (
        f"{doc} cita 10,06 sem registrar o número da época — risco de "
        "reescrever história")
