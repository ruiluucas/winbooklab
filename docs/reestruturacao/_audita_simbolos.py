"""Funções/classes definidas em core/python e nunca usadas fora dos testes."""
import ast, os, re, collections, json

RAIZ = "/home/rui/Projetos/winbooklab"
PKG = os.path.join(RAIZ, "core/python")

# corpus de produção: core + scripts + tools + bridge + app/src (sem tests)
prod = {}
for base in ("core/python", "core", "scripts", "tools", "bridge", "app/src"):
    for dp, dn, fn in os.walk(os.path.join(RAIZ, base)):
        if any(x in dp for x in ("__pycache__", "node_modules", "/tests", "/testes")):
            continue
        for f in fn:
            if f.endswith((".py", ".ts", ".tsx", ".js")):
                p = os.path.join(dp, f)
                if os.path.basename(p).startswith("test_"):
                    continue
                prod[os.path.relpath(p, RAIZ)] = open(p, encoding="utf-8", errors="replace").read()

defs = []  # (modulo, nome, tipo, linhas, docstring?)
for dp, dn, fn in os.walk(PKG):
    if "__pycache__" in dp:
        continue
    for f in sorted(fn):
        if not f.endswith(".py"):
            continue
        p = os.path.join(dp, f)
        m = os.path.relpath(p, PKG)[:-3].replace(os.sep, ".")
        src = open(p, encoding="utf-8", errors="replace").read()
        t = ast.parse(src)
        for n in t.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if n.name.startswith("__") and n.name.endswith("__"):
                    continue
                defs.append({
                    "modulo": m, "nome": n.name,
                    "tipo": "class" if isinstance(n, ast.ClassDef) else "def",
                    "linhas": (n.end_lineno or n.lineno) - n.lineno + 1,
                })

# quem usa cada nome em produção (fora do próprio módulo ou em outro módulo)
uso = collections.defaultdict(list)
for m in defs:
    nome = m["nome"]
    pat = re.compile(rf"(?<![\w.]){re.escape(nome)}(?![\w])")
    for arquivo, txt in prod.items():
        rel = arquivo
        eh_proprio = rel.endswith(m["modulo"].replace(".", "/") + ".py")
        achados = len(pat.findall(txt))
        # no próprio arquivo: conta só chamadas/atribuições além da definição
        if eh_proprio:
            achados -= 1
        if achados > 0:
            uso[(m["modulo"], nome)].append(rel)

mortos = []
for m in defs:
    k = (m["modulo"], m["nome"])
    refs = [r for r in uso.get(k, []) if not r.endswith(os.path.basename(PKG) + "/_.py")]
    if not refs:
        mortos.append(m)

mortos.sort(key=lambda x: -x["linhas"])
print(f"símbolos públicos em core/python: {len(defs)}")
print(f"sem uso em NENHUM arquivo de produção (só definição): {len(mortos)}")
for m in mortos:
    print(f"  {m['linhas']:4d}L  {m['tipo']:5s} {m['modulo']}.{m['nome']}")

print(f"\ntotal de linhas em símbolos sem uso: {sum(m['linhas'] for m in mortos)}")
json.dump(mortos, open(os.path.join(RAIZ, "docs/reestruturacao/auditoria-simbolos.json"), "w"), indent=1)
