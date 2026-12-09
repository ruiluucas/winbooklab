"""Auditor de testes: sobreposição, testes de coisa removida, e idade por alvo.

Três perguntas, em ordem de risco:
  1. o teste aponta para algo que JÁ NÃO EXISTE (módulo/símbolo removido)?
  2. dois arquivos exercitam o MESMO alvo (nome de função igual)?
  3. de quando é cada teste (git log -1 por arquivo) e o alvo ainda está vivo?

Saída: JSON em docs/reestruturacao/auditoria-testes.json. Read-only.
"""
import ast
import json
import os
import re
import subprocess
import collections

RAIZ = "/home/rui/Projetos/winbooklab"
os.chdir(RAIZ)
SAIDA = os.path.join(RAIZ, "docs/reestruturacao/auditoria-testes.json")

# --- inventário vivo -------------------------------------------------------
vivos = {"py": set(), "ts": set()}
for base in ("core/python", "research", "scripts", "tools", "bridge"):
    for dp, dn, fn in os.walk(base):
        if "__pycache__" in dp:
            continue
        for f in fn:
            if f.endswith(".py") and not f.startswith("test_"):
                vivos["py"].add(os.path.join(dp, f))
for base in ("app/src", "app/scripts", "app/lib"):
    for dp, dn, fn in os.walk(base):
        for f in fn:
            if f.endswith((".ts", ".tsx", ".js")):
                vivos["ts"].add(os.path.join(dp, f))

# módulos importáveis, com o nome que o teste usa: `winbookcore.adaptadores.coletor`
# e `wbl_research.mercado.replay`. Contar só os arquivos deixa de fora os
# __init__.py, e aí módulo e pacote vivos aparecem como "não existe".
mods_vivos = set()
for base, prefixo in (("core/python", ""), ("research", "")):
    for dp, dn, fn in os.walk(base):
        if "__pycache__" in dp:
            continue
        for f in fn:
            if f.endswith(".py"):
                rel = os.path.join(dp, f)[len(base) + 1:-3].replace(os.sep, ".")
                mods_vivos.add(prefixo + rel.removesuffix(".__init__"))
                if rel.count(".") and rel.split(".")[-1] != "__init__":
                    mods_vivos.add(prefixo + rel.rsplit(".", 1)[0])  # o pacote
simbolos_vivos = set()
for p in vivos["py"]:
    try:
        t = ast.parse(open(p, encoding="utf-8", errors="replace").read())
    except SyntaxError:
        continue
    for n in ast.walk(t):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            simbolos_vivos.add(n.name)
        if isinstance(n, ast.Assign):
            for alvo in n.targets:
                if isinstance(alvo, ast.Name) and alvo.id.isupper():
                    simbolos_vivos.add(alvo.id)

testes = sorted([p for p in vivos["py"] if False])
py_tests = []
for dp, dn, fn in os.walk("core/tests"):
    if "__pycache__" in dp:
        continue
    py_tests += [os.path.join(dp, f) for f in fn if f.endswith(".py")]
for dp, dn, fn in os.walk("research/testes"):
    if "__pycache__" in dp:
        continue
    py_tests += [os.path.join(dp, f) for f in fn if f.endswith(".py")]
ts_tests = []
for dp, dn, fn in os.walk("app"):
    if "node_modules" in dp:
        continue
    if "__tests__" in dp or "/tests" in dp:
        ts_tests += [os.path.join(dp, f) for f in fn
                     if f.endswith((".test.ts", ".test.tsx", ".js")) and "node_modules" not in f]
ts_tests += ["app/scripts/teste_segundo_plano.js", "app/scripts/smoke.js"]
ts_tests = [p for p in ts_tests if os.path.exists(p)]


def imports_de(caminho):
    try:
        t = ast.parse(open(caminho, encoding="utf-8", errors="replace").read())
    except SyntaxError:
        return set()
    out = set()
    for n in ast.walk(t):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            out.add(n.module)
            out |= {f"{n.module}.{a.name}" for a in n.names}
    return out


def alvo_eh_vivo(mod):
    partes = mod.split(".")
    for i in range(len(partes), 0, -1):
        if ".".join(partes[:i]) in mods_vivos:
            return True
    return not mod.startswith(("winbookcore", "wbl_research"))


def git_data(caminho):
    r = subprocess.run(["git", "log", "-1", "--format=%ad", "--date=short", "--", caminho],
                       capture_output=True, text=True)
    return r.stdout.strip() or "?"


rel = {"quebrados": [], "nomes_repetidos": [], "por_arquivo": []}
nomes = collections.defaultdict(list)
for caminho in py_tests + ts_tests:
    base = os.path.basename(caminho)
    if base.startswith("test_") or os.path.dirname(caminho).endswith("tests") or True:
        nomes[base].append(caminho)
    if not caminho.endswith(".py"):
        rel["por_arquivo"].append({"arquivo": caminho, "data": git_data(caminho), "linhas":
                                   sum(1 for _ in open(caminho, encoding="utf-8", errors="replace"))})
        continue
    texto = open(caminho, encoding="utf-8", errors="replace").read()
    try:
        arvore = ast.parse(texto)
    except SyntaxError:
        rel["quebrados"].append({"arquivo": caminho, "motivo": "SyntaxError"})
        continue
    # alvo: imports winbookcore.* / wbl_research.* que não existem mais
    for m in imports_de(caminho):
        if m.startswith(("winbookcore", "wbl_research")) and not alvo_eh_vivo(m):
            rel["quebrados"].append({"arquivo": caminho, "motivo": f"importa {m} (não existe)"})
    # alvo: nome de teste citando módulo removido em comentário/docstring
    for removido in ("filtros_kalman", "dominio.correlacao", "adaptador_coletor", "estrategia.js"):
        if removido in texto:
            rel["quebrados"].append({"arquivo": caminho, "motivo": f"cita {removido}"})
    funcoes = [n.name for n in arvore.body
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    rel["por_arquivo"].append({
        "arquivo": caminho, "data": git_data(caminho),
        "linhas": texto.count("\n") + 1,
        "testes": sum(1 for f in funcoes if f.startswith("test_")),
        "funcoes": funcoes,
    })

# nomes de teste repetidos entre arquivos (mesma intenção?)
por_nome = collections.defaultdict(list)
for arq in rel["por_arquivo"]:
    if "funcoes" not in arq:
        continue
    for f in arq["funcoes"]:
        if f.startswith("test_"):
            por_nome[f].append(arq["arquivo"])
for nome, arqs in por_nome.items():
    if len(arqs) > 1:
        rel["nomes_repetidos"].append({"teste": nome, "arquivos": arqs})

# arquivos em que TODA função de teste cita alvo provavelmente removido? fica no JSON
json.dump(rel, open(SAIDA, "w"), indent=1, ensure_ascii=False)

print(f"arquivos de teste: {len(py_tests)} py + {len(ts_tests)} ts/js")
print(f"\nQUEBRADOS / CITANDO COISA REMOVIDA: {len(rel['quebrados'])}")
for q in rel["quebrados"]:
    print(f"  {q['arquivo']}: {q['motivo']}")
print(f"\nNOME DE TESTE REPETIDO EM 2+ ARQUIVOS: {len(rel['nomes_repetidos'])}")
for n in rel["nomes_repetidos"][:30]:
    print(f"  {n['teste']}: {[os.path.basename(a) for a in n['arquivos']]}")
