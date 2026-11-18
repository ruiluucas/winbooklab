"""Guarda da arquitetura — falha se alguém furar a regra de dependência.

POR QUE ISTO É UM TESTE E NÃO UM PARÁGRAFO NO README
    Um README descreve a intenção. Um teste garante. Sem isso, o primeiro
    `import psycopg2` "só pra resolver rápido" no domínio passa despercebido
    e a camada deixa de proteger o que prometia.

    Este teste lê o AST dos arquivos (não importa os módulos), então roda
    rápido e não depende de `rpyc`/`psycopg2` instalados.

    cd core && python -m pytest tests/test_arquitetura.py -q
"""
import ast
import os

import pytest

AQUI = os.path.dirname(__file__)
PKG = os.path.join(AQUI, "..", "python", "winbookcore")
DOMINIO = os.path.join(PKG, "dominio")
APLICACAO = os.path.join(PKG, "aplicacao")
PORTAS = os.path.join(PKG, "portas")

# Bibliotecas que SÓ adaptadores/infra podem importar.
EXTERNAS_DE_IO = {"psycopg2", "rpyc", "websockets", "numpy", "pandas",
                  "asyncio", "socket", "requests"}


def _arquivos(pasta):
    return [os.path.join(pasta, f) for f in sorted(os.listdir(pasta))
            if f.endswith(".py") and not f.startswith("__")]


def _imports(caminho):
    """Todos os módulos importados, absolutos e relativos resolvidos."""
    arvore = ast.parse(open(caminho, encoding="utf-8").read())
    raiz = set()
    for node in ast.walk(arvore):
        if isinstance(node, ast.Import):
            for a in node.names:
                raiz.add(a.name.split(".")[0])
                raiz.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:                      # relativo: from ..dominio import
                base = node.module or ""
                raiz.add(f"@{node.level}:{base}")
                for a in node.names:
                    raiz.add(f"@{node.level}:{base}.{a.name}")
            else:
                if node.module:
                    raiz.add(node.module)
                    raiz.add(node.module.split(".")[0])
                for a in node.names:
                    raiz.add(f"{node.module}.{a.name}" if node.module else a.name)
    return raiz


def _camada_de(caminho):
    p = caminho.replace("\\", "/")
    for camada in ("dominio", "aplicacao", "portas", "adaptadores", "infra", "compat"):
        if f"/{camada}/" in p:
            return camada
    return "raiz"


# ------------------------------------------------------------------ dominio
@pytest.mark.parametrize("arquivo", _arquivos(DOMINIO))
def test_dominio_nao_importa_nada_de_fora(arquivo):
    """A regra de ouro: domínio é puro. Nem numpy, nem relógio de rede."""
    imports = _imports(arquivo)
    proibidos = EXTERNAS_DE_IO | {"threading", "time", "json", "os", "logging"}
    achados = imports & proibidos
    assert not achados, (
        f"{os.path.basename(arquivo)} importa {sorted(achados)}. "
        "Domínio não pode depender de I/O, rede, banco ou relógio real.")


@pytest.mark.parametrize("arquivo", _arquivos(DOMINIO))
def test_dominio_nao_importa_camadas_externas(arquivo):
    for nome in _imports(arquivo):
        assert "adaptadores" not in nome, f"{arquivo}: domínio -> adaptadores"
        assert "aplicacao" not in nome, f"{arquivo}: domínio -> aplicação"
        assert "infra" not in nome, f"{arquivo}: domínio -> infra"
        assert "portas" not in nome, f"{arquivo}: domínio -> portas"


# ---------------------------------------------------------------- aplicacao
@pytest.mark.parametrize("arquivo", _arquivos(APLICACAO))
def test_aplicacao_nao_importa_adaptador_nem_infra(arquivo):
    for nome in _imports(arquivo):
        assert "adaptadores" not in nome, f"{arquivo}: aplicação -> adaptadores"
        assert "infra" not in nome, f"{arquivo}: aplicação -> infra"


@pytest.mark.parametrize("arquivo", _arquivos(APLICACAO))
def test_aplicacao_nao_importa_biblioteca_de_io(arquivo):
    """Exceção documentada: `threading` (lock do EstadoDeMercado) e `time`."""
    permitidos = {"threading", "time", "@1:time", "@1:sessao", "@1:coletar_snapshot"}
    achados = (_imports(arquivo) & EXTERNAS_DE_IO) - permitidos
    assert not achados, f"{os.path.basename(arquivo)} importa {sorted(achados)}"


# ------------------------------------------------------------------- portas
@pytest.mark.parametrize("arquivo", _arquivos(PORTAS))
def test_portas_nao_importam_adaptador(arquivo):
    for nome in _imports(arquivo):
        assert "adaptadores" not in nome, f"{arquivo}: portas -> adaptadores"
        assert "infra" not in nome, f"{arquivo}: portas -> infra"


# ------------------------------------------------------------- dependencias
def test_nada_fora_de_infra_importa_wiring():
    """Só o entrypoint monta a aplicação; ninguém mais conhece o concreto."""
    culpados = []
    for camada in ("dominio", "aplicacao", "portas", "adaptadores"):
        for arquivo in _arquivos(os.path.join(PKG, camada)):
            if any("infra" in n or "wiring" in n for n in _imports(arquivo)):
                culpados.append(os.path.basename(arquivo))
    assert not culpados, f"importam infra: {culpados}"


def test_sem_estado_global_mutavel_nos_casos_de_uso():
    """`Estado`/`Sessao` são instâncias injetadas, nunca singleton de módulo.

    Um `_estado = Estado()` no topo de um caso de uso faria dois testes
    compartilharem estado — a origem clássica de teste que passa sozinho e
    falha na suíte inteira.
    """
    suspeitos = []
    for arquivo in _arquivos(APLICACAO):
        arvore = ast.parse(open(arquivo, encoding="utf-8").read())
        for node in arvore.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                alvo = getattr(node.targets[0], "id", "")
                if alvo.startswith("_"):
                    suspeitos.append(f"{os.path.basename(arquivo)}:{alvo}")
    assert not suspeitos, f"estado de módulo: {suspeitos}"


def test_dominio_nao_tem_classe_com_io_nos_metodos():
    """As funções do A9 não podem receber `self`: são matemática sobre dados."""
    arvore = ast.parse(open(os.path.join(DOMINIO, "a9.py"), encoding="utf-8").read())
    classes = [n.name for n in arvore.body if isinstance(n, ast.ClassDef)]
    assert classes == [], f"a9.py virou classe: {classes} — o A9 é função pura"
