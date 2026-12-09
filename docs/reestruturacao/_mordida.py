"""Mordida dos testes: injeta o defeito que o teste deveria pegar e exige vermelho.

  A) código de hoje    -> esperado PASSAR
  B) defeito injetado  -> esperado FALHAR

POR QUE NÃO EDITA O REPO
    Três tentativas anteriores escreveram no arquivo de verdade e restauraram:
    1ª corrompeu `parametros.py` (o probe trocou o trecho errado); 2ª e 3ª usaram
    `shutil.copytree`, que SEGUE symlink e escreveu por cima da origem de novo.
    Lição: nunca escrever no repo para testar defeito.

DESENHO ATUAL — cópia real, nunca symlink
    1. `shutil.copytree(RAIZ, tmp)` dos diretórios e do ini, sem symlink.
    2. confere que o alvo está sob `tmp` ANTES de escrever.
    3. grava o defeito na cópia e roda o pytest com `PYTHONPATH` da cópia.
    4. ao final, `git status` de `core/` e `research/` tem de estar vazio.

Rodar: .venv/bin/python docs/reestruturacao/_mordida.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

RAIZ = "/home/rui/Projetos/winbooklab"
PY = os.path.join(RAIZ, ".venv/bin/python")

CASOS = [
    ("core/tests/test_e1_custo_real.py",
     "core/python/winbookcore/dominio/parametros.py",
     "SPREAD_PTS = 5.00", "SPREAD_PTS = 3.00"),
    ("core/tests/test_e4_latencia_livro.py",
     "research/wbl_research/runner.py",
     'getattr(self, "latencia_livro_idx"', 'getattr(self, "latencia_livro_idx_XX"'),
]

COPIAR = ("core", "research", "pytest.ini", "pyproject.toml")


def copia_repo(destino):
    for nome in COPIAR:
        origem = os.path.join(RAIZ, nome)
        if not os.path.exists(origem):
            continue
        alvo = os.path.join(destino, nome)
        if os.path.isdir(origem):
            shutil.copytree(origem, alvo, symlinks=False,
                            ignore=shutil.ignore_patterns("__pycache__", "node_modules",
                                                          ".pytest_cache", "*.pyc"))
        else:
            shutil.copyfile(origem, alvo)


def roda(onde, arquivo_teste):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([
        os.path.join(onde, "core/python"), os.path.join(onde, "research"),
        os.path.join(onde, "core/tests"), env.get("PYTHONPATH", ""),
    ])
    r = subprocess.run([PY, "-m", "pytest", arquivo_teste, "-q", "-o", "addopts=",
                        "-p", "no:cacheprovider"],
                       cwd=onde, capture_output=True, text=True, env=env)
    saida = (r.stdout + r.stderr).strip().splitlines()
    resumo = [l for l in saida if "passed" in l or "failed" in l or "error" in l.lower()]
    return r.returncode, (resumo[-1] if resumo else (saida[-1] if saida else "sem saída"))


def main():
    falhas = 0
    for teste, fonte, hoje, defeito in CASOS:
        nome = os.path.basename(teste)
        original = open(os.path.join(RAIZ, fonte), encoding="utf-8").read()
        if hoje not in original:
            print(f"[SKIP] {nome}: '{hoje}' não está em {fonte}")
            falhas += 1
            continue
        base = tempfile.mkdtemp(prefix="wbl-mordida-")
        try:
            copia_repo(base)
            alvo = os.path.join(base, fonte)
            if os.path.realpath(alvo) != os.path.abspath(alvo):
                raise SystemExit(f"ABORTADO: {alvo} é link para fora da cópia")
            rc_a, res_a = roda(base, teste)
            with open(alvo, "w", encoding="utf-8") as f:
                f.write(original.replace(hoje, defeito, 1))
            rc_b, res_b = roda(base, teste)
        finally:
            shutil.rmtree(base, ignore_errors=True)
        ok = rc_a == 0 and rc_b != 0
        falhas += 0 if ok else 1
        print(f"[{'MORDE' if ok else 'NÃO MORDE'}] {nome}\n    hoje: {res_a}\n    com defeito: {res_b}")

    sujo = subprocess.run(["git", "status", "--porcelain", "--", "core", "research"],
                          cwd=RAIZ, capture_output=True, text=True).stdout.strip()
    if sujo:
        print("\nERRO: o repo ficou sujo:\n" + sujo)
        falhas += 1
    else:
        print("\nrepo intacto (git status vazio em core/ e research/)")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
