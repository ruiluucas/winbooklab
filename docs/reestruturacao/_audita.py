"""Mapeia módulos/funções/classes sem consumidor de PRODUÇÃO em core/python.

Regras (aprendidas na marra nesta sessão):
  - AST em QUALQUER nível (import dentro de função conta — main.py:45).
  - Import de pacote (`from ..dominio import x`) conta como uso do submódulo.
  - String search fora de tests/docs/legado cobre entry `python -m` e `importlib`.
  - Nada aqui decide remoção: só ordena a fila por evidência.
"""
import ast, os, re, sys, collections, json

RAIZ = "/home/rui/Projetos/winbooklab"
PKG = os.path.join(RAIZ, "core/python")
SAIDA = os.path.join(RAIZ, "docs/reestruturacao/auditoria-codigo.json")

py = []
for dp, dn, fn in os.walk(PKG):
    if "__pycache__" in dp:
        continue
    for f in fn:
        if f.endswith(".py"):
            py.append(os.path.join(dp, f))


def modname(p):
    rel = os.path.relpath(p, PKG)[:-3].replace(os.sep, ".")
    return rel.removesuffix(".__init__")


mods = {modname(p): p for p in py}
texto_modulo = {}
arvores = {}
for m, p in mods.items():
    src = open(p, encoding="utf-8", errors="replace").read()
    texto_modulo[m] = src
    arvores[m] = ast.parse(src)


def imports_de(m):
    """Todos os módulos citados por import, resolvendo relativo."""
    out = set()
    base = m.rsplit(".", 1)[0] if "." in m else m
    is_pkg = os.path.basename(mods[m]) == "__init__.py"
    ref = m if is_pkg else base
    for n in ast.walk(arvores[m]):
        if isinstance(n, ast.Import):
            for a in n.names:
                out.add(a.name)
        elif isinstance(n, ast.ImportFrom):
            if n.level and n.module:
                partes = ref.split(".")
                pre = partes[: len(partes) - (n.level - 1)] if n.level > 1 else partes
                alvo = ".".join(pre + [n.module])
            elif n.level == 0 and n.module:
                alvo = n.module
            else:
                continue
            out.add(alvo)
            for a in n.names:
                out.add(alvo + "." + a.name)
    return out


# quem importa quem (prod)
consumidores = collections.defaultdict(set)
for m in mods:
    for i in imports_de(m):
        consumidores[i].add(m)


def prod_importa(alvo):
    """Importadores de produção de um módulo (inclusive via pacote pai)."""
    hit = set()
    for cand in mods:
        if cand == alvo or cand.startswith(alvo + "."):
            hit |= consumidores.get(cand, set())
    pai = alvo.rsplit(".", 1)[0]
    folha = alvo.rsplit(".", 1)[1] if "." in alvo else alvo
    # `from ..dominio import correlacao` -> importa `dominio` + nome
    for quem in consumidores.get(pai, set()):
        if re.search(rf"^\s*from\s+[\w.]*{re.escape(pai.split('.')[-1])}\s+import\s+[^\n]*\b{re.escape(folha)}\b",
                     texto_modulo[quem], re.M):
            hit.add(quem)
    return hit


sem_import = {m: p for m, p in mods.items() if not prod_importa(m)}
# filtro de string: se o nome aparece fora do próprio arquivo, ainda pode ser entry
acesso_texto = {}
for m, p in sem_import.items():
    folha = m.rsplit(".", 1)[-1]
    refs = []
    for dp, dn, fn in os.walk(RAIZ):
        if any(x in dp for x in ("node_modules", "/.git", "__pycache__", "/docs", ".venv")):
            continue
        for f in fn:
            if not f.endswith((".py", ".sh", ".toml", ".ini", ".yml", ".ts", ".js", ".json")):
                continue
            q = os.path.join(dp, f)
            if q == p:
                continue
            try:
                if folha in open(q, encoding="utf-8", errors="replace").read():
                    refs.append(os.path.relpath(q, RAIZ))
            except OSError:
                pass
    acesso_texto[m] = refs

rel = {"sem_import_prod": [], "com_acesso_texto": [], "total_modulos": len(mods)}
for m in sorted(sem_import):
    item = {"modulo": m, "linhas": len(texto_modulo[m].splitlines()),
            "refs_texto": acesso_texto[m]}
    (rel["com_acesso_texto"] if acesso_texto[m] else rel["sem_import_prod"]).append(item)

os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
json.dump(rel, open(SAIDA, "w"), indent=1, ensure_ascii=False)
print(f"módulos: {len(mods)}")
print(f"\nSEM import de produção E sem acesso textual ({len(rel['sem_import_prod'])}):")
for i in rel["sem_import_prod"]:
    print(f"  {i['linhas']:5d}L  {i['modulo']}")
print(f"\nSEM import de produção mas citado por texto ({len(rel['com_acesso_texto'])}):")
for i in rel["com_acesso_texto"]:
    print(f"  {i['linhas']:5d}L  {i['modulo']}  -> {i['refs_texto']}")
