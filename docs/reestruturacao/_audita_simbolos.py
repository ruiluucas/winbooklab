"""Funções/classes de core/python e nunca usadas fora dos testes.

A versão anterior deste script deu 16 "símbolos mortos"; 4 eram falso positivo:
as travas do a9.py estão VIVAS em sessao.py:630-645 (atrás de flags False) e o
regex da época não casava o prefixo "a9." do uso. Regra que ficou: símbolo só entra aqui se nenhum arquivo
de produção tem o nome em qualquer contexto (chamada, atributo ou import).
"""
import ast, os, re, json

RAIZ = "/home/rui/Projetos/winbooklab"
PKG = os.path.join(RAIZ, "core/python")

RAIZES = ("core/python", "scripts", "tools", "bridge", "app/src")
prod = []
for base in RAIZES:
    for dp, dn, fn in os.walk(os.path.join(RAIZ, base)):
        if any(x in dp for x in ("__pycache__", "node_modules", "/tests", "/testes")):
            continue
        for f in fn:
            if not f.endswith((".py", ".ts", ".tsx", ".js")) or f.startswith("test_"):
                continue
            q = os.path.join(dp, f)
            prod.append((os.path.relpath(q, RAIZ), open(q, encoding="utf-8", errors="replace").read()))
for extra in ("core/main.py", "core/diag_entrada.py"):
    prod.append((extra, open(os.path.join(RAIZ, extra), encoding="utf-8", errors="replace").read()))

defs = []
for dp, dn, fn in os.walk(PKG):
    if "__pycache__" in dp:
        continue
    for f in sorted(fn):
        if not f.endswith(".py"):
            continue
        p = os.path.join(dp, f)
        m = os.path.relpath(p, PKG)[:-3].replace(os.sep, ".")
        for n in ast.parse(open(p, encoding="utf-8", errors="replace").read()).body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not n.name.startswith("__"):
                defs.append({"modulo": m, "nome": n.name,
                             "tipo": "class" if isinstance(n, ast.ClassDef) else "def",
                             "linhas": (n.end_lineno or n.lineno) - n.lineno + 1})

sem_uso = []
for d in defs:
    rel_def = d["modulo"].replace(".", "/") + ".py"
    pat = re.compile(rf"(?<![\w]){re.escape(d['nome'])}\b")   # pega `a9.nome` e `nome(`
    refs = []
    for arquivo, txt in prod:
        achados = len(pat.findall(txt)) - (1 if arquivo.endswith(rel_def) else 0)
        if achados > 0:
            refs.append(arquivo)
    if not refs:
        sem_uso.append(d)

sem_uso.sort(key=lambda x: -x["linhas"])
print(f"públicos em core/python: {len(defs)} · sem uso fora de teste: {len(sem_uso)} "
      f"({sum(d['linhas'] for d in sem_uso)} linhas)")
for d in sem_uso:
    print(f"  {d['linhas']:4d}L {d['tipo']:5s} {d['modulo']}.{d['nome']}")
json.dump(sem_uso, open(os.path.join(RAIZ, "docs/reestruturacao/auditoria-simbolos.json"), "w"), indent=1)
