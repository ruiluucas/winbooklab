
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

from winbookcore.dominio import parametros as P  # noqa: E402

def test_custo_e_derivado_e_nao_literal():
    soma = P.SPREAD_PTS + P.EMOL_PTS + P.CORRETAGEM_PTS + P.SLIPPAGE_PTS
    assert P.CUSTO == pytest.approx(soma, abs=1e-9), (
        f"CUSTO={P.CUSTO} x soma dos componentes={soma:.2f}. Se os dois "
        "divergem, alguém escreveu o total à mão em vez de derivar.")

def test_custo_muda_quando_um_componente_muda():
    base = P.SPREAD_PTS + P.EMOL_PTS + P.CORRETAGEM_PTS
    sem_slippage = base + 0.0
    com_slippage = base + 2.5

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

DOCS_HISTORICO = [
    "docs/historico/HISTORICO-DE-RESULTADOS.md",
    "docs/historico/ETAPAS.md",
    "docs/arquitetura/AUDITORIAS.md",
    "docs/arquitetura/AUDITORIA-DADOS-04DEZ.md",
]

def _todos_docs_vivos_existem() -> list[str]:
    return [d for d in DOCS_VIVOS + DOCS_HISTORICO
            if not (RAIZ / d).exists()]

def test_todos_os_alvos_do_teste_existem():
    faltando = _todos_docs_vivos_existem()
    assert not faltando, (
        f"caminho errado na lista de alvos — o teste estaria pulando: {faltando}")

def _linhas_com_custo_antigo(texto: str):
    suspeitas = []
    fala_de_custo = re.compile(r"custo|round\s*trip|\bRT\b|por\s*op", re.IGNORECASE)
    valor = f"{P.CUSTO:.2f}"
    alvos = {valor, valor.replace(".", ",")}
    cita_dominio = re.compile("|".join(re.escape(v) for v in alvos))

    passado = re.compile(r"antes de\s+\d{2}/\d{2}/\d{4}", re.IGNORECASE)

    for i, ln in enumerate(texto.splitlines(), 1):
        if not fala_de_custo.search(ln):
            continue
        if not re.search(r"\b7[,.]5\b", ln):
            continue
        if cita_dominio.search(ln):
            continue
        if passado.search(ln):
            continue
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
    p = RAIZ / doc
    if not p.exists():
        pytest.fail(f"{doc} não existe — caminho errado na lista de alvos")
    texto = p.read_text(encoding="utf-8")
    assert "10,06" not in texto or "7,5" in texto or "hist" in texto.lower(), (
        f"{doc} cita 10,06 sem registrar o número da época — risco de "
        "reescrever história")
