from __future__ import annotations

import ast
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[2]

DIRETORIOS = ("core/python", "core/tests", "scripts")

PROIBIDOS = {"websockets"}

def _arquivos_py() -> list[pathlib.Path]:
    achados: list[pathlib.Path] = []
    for d in DIRETORIOS:
        achados.extend((RAIZ / d).rglob("*.py"))
    return sorted(achados)

def _modulos_importados(fonte: str) -> set[str]:
    nomes: set[str] = set()
    try:
        arvore = ast.parse(fonte)
    except SyntaxError:
        return nomes
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for al in no.names:
                nomes.add(al.name.split(".")[0])
        elif isinstance(no, ast.ImportFrom):
            if no.module and no.level == 0:
                nomes.add(no.module.split(".")[0])
    return nomes

def test_nenhum_import_de_websockets():
    infratores = []
    for arq in _arquivos_py():
        mods = _modulos_importados(arq.read_text(encoding="utf-8"))
        if mods & PROIBIDOS:
            infratores.append(str(arq.relative_to(RAIZ)))
    assert not infratores, (
        "WebSocket neste projeto é picows (decisão de arquitetura).\n"
        "Use `winbookcore.cliente_ws` — pedir/coletar/sessao/transmitir.\n"
        "Arquivos com `import websockets`:\n  " + "\n  ".join(infratores))

def test_servidor_usa_picows():
    fonte = (RAIZ / "core/python/winbookcore/servidor_ws.py").read_text(encoding="utf-8")
    assert "picows" in _modulos_importados(fonte), (
        "servidor_ws.py deixou de importar picows")

def test_cliente_do_projeto_e_picows():
    fonte = (RAIZ / "core/python/winbookcore/cliente_ws.py").read_text(encoding="utf-8")
    assert "picows" in _modulos_importados(fonte), (
        "cliente_ws.py deixou de usar picows")

def test_health_core_usa_o_cliente_do_projeto():
    fonte = (RAIZ / "scripts/health_core.py").read_text(encoding="utf-8")
    mods = _modulos_importados(fonte)
    assert "winbookcore" in mods, (
        "health_core.py deveria usar o cliente WebSocket do projeto "
        "(winbookcore.cliente_ws), não uma biblioteca própria")
