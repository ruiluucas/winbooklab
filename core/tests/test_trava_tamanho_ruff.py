from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
RUFF_PY = RAIZ / ".venv-audit" / "bin" / "python"
PYPROJECT = RAIZ / "pyproject.toml"

def _ruff(argumentos: list[str], cwd: Path = RAIZ) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(RUFF_PY), "-m", "ruff", "check", *argumentos],
        capture_output=True, text=True, cwd=cwd, timeout=120)

@pytest.fixture(scope="module", autouse=True)
def exige_ruff():
    if not RUFF_PY.exists():
        pytest.skip(f"venv ausente: {RUFF_PY}")
    r = subprocess.run([str(RUFF_PY), "-m", "ruff", "--version"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("ruff não instalado no venv de auditoria")

@pytest.fixture(scope="module")
def config() -> str:
    assert PYPROJECT.exists(), "pyproject.toml não existe — a trava não está ligada"
    return PYPROJECT.read_text(encoding="utf-8")

def test_as_tres_regras_estao_selecionadas(config: str):
    m = re.search(r"select\s*=\s*\[([^\]]*)\]", config)
    assert m, "nenhum `select` de regras no pyproject"
    sel = m.group(1)
    for regra in ("PLR0915", "PLR0913", "PLR0912"):
        assert regra in sel, f"{regra} não está selecionada — a trava não existe"

def test_limites_declarados(config: str):
    esperado = {"max-statements": 60, "max-args": 10, "max-branches": 12}
    for chave, valor in esperado.items():
        m = re.search(rf"^{chave}\s*=\s*(\d+)\s*$", config, re.M)
        assert m, f"{chave} não declarado na seção [tool.ruff.lint.pylint]"
        real = int(m.group(1))
        assert real == valor, (
            f"{chave} = {real}, esperado {valor}. O limite foi afrouxado — "
            f"a trava de tamanho deixou de valer")

def test_per_file_ignores_nao_fica_no_pyproject(config: str):
    ativo = re.search(r"^\[tool\.ruff\.lint\.per-file-ignores\]", config, re.M)
    assert not ativo, (
        "`per-file-ignores` está ativo. Ele cala o arquivo inteiro, então uma "
        "função nova acima do limite entraria sem aviso. Use `# noqa: PLRxxxx` "
        "na linha da função antiga.")

def test_a_divida_atual_esta_passando():
    r = _ruff(["core/python", "research", "core/tests"])
    assert r.returncode == 0, (
        "o Ruff está recusando o projeto atual:\n" + r.stdout[-2000:])

def test_a_divida_esta_visivel_no_codigo():
    r = subprocess.run(
        ["rg", "-c", "--no-config", "noqa: PLR", "core/python", "research", "core/tests"],
        capture_output=True, text=True, cwd=RAIZ)
    arquivos = [ln for ln in r.stdout.splitlines() if ln.strip()]
    assert arquivos, (
        "não há nenhum `# noqa: PLR` — ou a dívida foi paga (ótimo, remova este "
        "teste) ou alguém apagou os marcadores sem refatorar")
    assert len(arquivos) <= 20, (
        f"{len(arquivos)} arquivos com noqa de complexidade; acima disso a "
        f"dívida cresceu em vez de ser paga")

def _pyproject_minimo() -> str:
    return (
        "[tool.ruff]\nline-length = 100\n\n"
        "[tool.ruff.lint]\nselect = [\"PLR0915\", \"PLR0913\", \"PLR0912\"]\n\n"
        "[tool.ruff.lint.pylint]\nmax-statements = 60\nmax-args = 10\nmax-branches = 12\n"
    )

def _roda_probe(tmp_path: Path, nome: str, codigo: str) -> subprocess.CompletedProcess:
    (tmp_path / "pyproject.toml").write_text(_pyproject_minimo(), encoding="utf-8")
    (tmp_path / nome).write_text(codigo, encoding="utf-8")
    return _ruff(["--output-format", "concise", nome], cwd=tmp_path)

def _funcao_gorda(n_stmt: int, nome: str = "funcao_gorda") -> str:
    corpo = "\n".join(f"    y{i} = {i}" for i in range(n_stmt))
    return f"\n\ndef {nome}(a, b):\n{corpo}\n    return y{n_stmt - 1}\n"

def test_arquivo_novo_com_funcao_gorda_e_recusado(tmp_path: Path):
    r = _roda_probe(tmp_path, "novo.py", _funcao_gorda(80))
    assert r.returncode != 0, "o Ruff aceitou 80 statements num arquivo novo"
    assert "PLR0915" in r.stdout

def test_noqa_de_outra_funcao_nao_cega_o_arquivo(tmp_path: Path):
    codigo = _funcao_gorda(70, "antiga") + _funcao_gorda(80, "funcao_nova_gorda")
    codigo = codigo.replace("def antiga(a, b):", "def antiga(a, b):  # noqa: PLR0915", 1)
    r = _roda_probe(tmp_path, "com_noqa.py", codigo)
    assert r.returncode != 0, (
        "o `noqa` da função antiga cegou o arquivo: a função NOVA de 80 "
        "statements passou")
    assert "PLR0915" in r.stdout

def test_funcao_nova_com_muitos_argumentos_e_recusada(tmp_path: Path):
    args = ", ".join(f"a{i}" for i in range(11))
    r = _roda_probe(tmp_path, "args.py", f"def f({args}):\n    return 0\n")
    assert r.returncode != 0, "o Ruff aceitou 11 argumentos"
    assert "PLR0913" in r.stdout

def test_muitos_branches_e_recusado(tmp_path: Path):
    ramos = "\n".join(f"    if a == {i}:\n        return {i}" for i in range(14))
    codigo = f"def f(a, b):\n{ramos}\n    return -1\n"
    r = _roda_probe(tmp_path, "ramos.py", codigo)
    assert r.returncode != 0, "o Ruff aceitou 14 branches"
    assert "PLR0912" in r.stdout
