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


# --------------------------------------------------------------- a raiz
# O código legado vive na raiz do pacote (`banco.py`, `servidor_ws.py`,
# `mt5_cliente.py`). Antes, nenhum teste olhava para lá: `_camada_de()` já
# devolvia "raiz", mas nada a inspecionava. Resultado: `os.getenv` no import
# (V9 da auditoria) e o entrypoint importando `compat/` passavam verdes.

RAIZ_MODULOS_LEGADOS = ("banco.py", "servidor_ws.py", "mt5_cliente.py")


def test_coletor_legado_nao_voltou_a_existir():
    """Havia duas cópias de `ThreadBook`/`ThreadTick`; uma delas era morta.

    `coletor.py` na raiz virou um shim de 20 linhas que só reexporta. Se
    alguém reintroduzir a implementação ali, a segunda cópia volta — e com
    ela, a chance de um conserto ser aplicado só em uma das duas.
    """
    caminho = os.path.join(PKG, "coletor.py")
    # NÃO retorna em silêncio (04/12/2026 — achado T3).
    #   Antes: `if not exists: return`. O teste passava quando o arquivo NÃO
    #   existia — ou seja, passava por AUSÊNCIA do alvo, que é o inverso de
    #   testar. Três cenários indesejados davam verde:
    #     * o arquivo nunca existiu (nome errado no `join`),
    #     * o pacote foi movido,
    #     * `PKG` apontou para outro diretório.
    #   Agora a ausência é VERIFICADA: se o shim não existe, tudo bem — mas
    #   isso é afirmado, não presumido por um `return` mudo.
    if not os.path.exists(caminho):
        # O shim foi removido de vez: é o estado desejado. Mas isso tem de
        # ser AFIRMADO — a implementação precisa continuar existindo em
        # `adaptadores/`, senão o coletor sumiu do projeto inteiro e este
        # teste passaria comemorando.
        implementacao = os.path.join(PKG, "adaptadores", "coletor.py")
        assert os.path.exists(implementacao), (
            "nem o shim (`coletor.py`) nem a implementação "
            "(`adaptadores/coletor.py`) existem — o coletor sumiu do pacote")
        return

    arvore = ast.parse(open(caminho, encoding="utf-8").read())
    classes = [n.name for n in arvore.body if isinstance(n, ast.ClassDef)]
    assert classes == [], (
        f"coletor.py voltou a definir {classes}; a implementação mora em "
        "adaptadores/coletor.py")


def test_entrypoint_nao_monta_pecas_nem_usa_fachada():
    """`main.py` orquestra o ritmo; quem constrói é `infra/wiring.montar()`.

    Foi assim que o composition root vazou para o entrypoint: `main` fazia
    `from winbookcore.compat.coletor import Coletor` e construía o coletor
    na mão, passando pelo módulo de compatibilidade para isso.
    """
    arvore = ast.parse(open(os.path.join(AQUI, "..", "main.py"),
                            encoding="utf-8").read())
    achados = []
    for node in ast.walk(arvore):
        if isinstance(node, ast.ImportFrom) and node.module:
            if "compat" in node.module:
                achados.append(f"importa {node.module}")
        elif isinstance(node, ast.Call):
            nome = getattr(node.func, "id", "") or getattr(node.func, "attr", "")
            if nome in ("Coletor", "FonteMT5", "ExecutorMT5", "GravadorPostgres",
                        "PublicadorWS", "Gravador"):
                achados.append(f"constrói {nome}()")
    assert not achados, f"main.py: {achados} — monte no wiring"


def test_raiz_legada_checklist_da_divida():
    """Congela a dívida da raiz: cada item declarado tem de ser verdadeiro.

    Não é para permanecer verde para sempre — é para que a dívida não cresça
    sem alguém perceber. Se um item foi pago, atualize esta lista no mesmo
    commit (AGENTS.md §7).

    Detecta `os.getenv(...)` por chamada (o módulo faz `import os`), não por
    `from os import getenv`.
    """
    dívida = {  # arquivo -> nomes chamados que configuram a dívida
        "banco.py": "getenv",
        "servidor_ws.py": "getenv",
        "mt5_cliente.py": "getenv",
    }
    for arquivo, chamada in dívida.items():
        arvore = ast.parse(open(os.path.join(PKG, arquivo),
                                encoding="utf-8").read())
        usos = [n for n in ast.walk(arvore)
                if isinstance(n, ast.Call)
                and (getattr(n.func, "id", "") == chamada
                     or getattr(n.func, "attr", "") == chamada)]
        assert usos, (
            f"{arquivo}: esperava `{chamada}` (dívida registrada em "
            "AGENTS.md §7), não achou. Se a dívida foi paga, atualize o "
            "AGENTS.md e esta lista no mesmo commit.")


def test_legado_nao_volta_com_nome_que_engana():
    """`_copy_ticks_legado` foi o NOME mais caro do repositorio. 05/12/2026.

    O metodo NAO era legado: e o caminho RAPIDO. Ele tenta
    `exposed_copy_ticks_from` (converte o ndarray DENTRO do Wine, ~5 ms) e
    so cai na conversao local quando a ponte nao tem a conversao remota
    (~11.500 ms para 500 ticks). O nome convidava a apagar o caminho bom.

    Renomeado para `_copy_ticks_duas_pontes`. Este teste falha se o nome
    antigo voltar — quem for refatorar no futuro le "legado" e apaga.
    """
    fonte = open(os.path.join(PKG, "mt5_cliente.py"), encoding="utf-8").read()
    assert "_copy_ticks_legado" not in fonte, (
        "o nome `_copy_ticks_legado` voltou; ele nao e legado — e o caminho "
        "rapido que tenta `exposed_copy_ticks_from` primeiro")
    assert "_copy_ticks_duas_pontes" in fonte, (
        "o metodo `_copy_ticks_duas_pontes` sumiu de `mt5_cliente.py`")


def test_preflight_coleta_existe_em_um_lugar_so():
    """Havia `core/preflight_coleta.py` E `scripts/preflight_coleta.py`,
    byte-identicos (249 linhas, 05/12/2026). Dois arquivos iguais divergem no
    primeiro conserto aplicado em um so — que e como os dois `ThreadTick`
    nasceram. O de `scripts/` e o dono: e o que os humanos rodam.
    """
    raiz = os.path.abspath(os.path.join(PKG, "..", "..", ".."))
    em_core = os.path.exists(os.path.join(raiz, "core", "preflight_coleta.py"))
    em_scripts = os.path.exists(
        os.path.join(raiz, "scripts", "preflight_coleta.py"))
    assert em_scripts, (
        "`scripts/preflight_coleta.py` sumiu — e o script que os humanos rodam")
    assert not em_core, (
        "`core/preflight_coleta.py` voltou: e copia do de `scripts/`")
