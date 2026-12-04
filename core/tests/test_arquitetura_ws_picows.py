"""Trava a decisão de arquitetura: WebSocket neste projeto é picows.

POR QUE ESTE TESTE EXISTE (05/12/2026, exigência do usuário)
    O servidor já era picows, mas 4 scripts e 4 testes carregavam
    `websockets` — uma SEGUNDA pilha do mesmo protocolo, inclusive dentro do
    healthcheck que roda no container de produção.

    Duas implementações do mesmo protocolo no mesmo projeto é dívida
    silenciosa: cada uma versiona o framing por conta própria, e um defeito
    reproduzido numa mas não na outra faz o diagnóstico mentir sobre um core
    que serviria bem.

    Uma correção pontual não impede o regresso — alguém num domingo escreve
    `import websockets` porque é o que aparece primeiro no Google. Este teste
    é o que impede.

A EXCEÇÃO
    `search_files`/`grep` de comentário histórico é permitido: o nome aparece
    em texto que explica a mudança. O que não pode é IMPORT.
"""
from __future__ import annotations

import ast
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[2]

#: Onde o WebSocket do projeto vive. Fora daqui, "ws" é responsabilidade de outro.
DIRETORIOS = ("core/python", "core/tests", "scripts")

#: Módulos proibidos: a decisão é picows, não há segunda opção.
PROIBIDOS = {"websockets"}


def _arquivos_py() -> list[pathlib.Path]:
    achados: list[pathlib.Path] = []
    for d in DIRETORIOS:
        achados.extend((RAIZ / d).rglob("*.py"))
    return sorted(achados)


def _modulos_importados(fonte: str) -> set[str]:
    """Todo módulo importado, inclusive dentro de função (`import a.b`)."""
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
    """`import websockets` em qualquer lugar do projeto é regressão."""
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
    """O servidor de produção tem de ser picows — não uma escolha futura."""
    fonte = (RAIZ / "core/python/winbookcore/servidor_ws.py").read_text(encoding="utf-8")
    assert "picows" in _modulos_importados(fonte), (
        "servidor_ws.py deixou de importar picows")


def test_cliente_do_projeto_e_picows():
    """O adaptador cliente também. As duas pontas na mesma pilha."""
    fonte = (RAIZ / "core/python/winbookcore/cliente_ws.py").read_text(encoding="utf-8")
    assert "picows" in _modulos_importados(fonte), (
        "cliente_ws.py deixou de usar picows")


def test_health_core_usa_o_cliente_do_projeto():
    """O healthcheck roda DENTRO do container de produção.

    É o lugar onde uma segunda pilha dói mais: se o health fala um WebSocket
    diferente do que o core serve, o sintoma é um core saudável marcado como
    morto (ou o contrário).
    """
    fonte = (RAIZ / "scripts/health_core.py").read_text(encoding="utf-8")
    mods = _modulos_importados(fonte)
    assert "winbookcore" in mods, (
        "health_core.py deveria usar o cliente WebSocket do projeto "
        "(winbookcore.cliente_ws), não uma biblioteca própria")
