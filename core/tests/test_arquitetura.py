import ast
import os

import pytest

AQUI = os.path.dirname(__file__)
PKG = os.path.join(AQUI, "..", "python", "winbookcore")
DOMINIO = os.path.join(PKG, "dominio")
APLICACAO = os.path.join(PKG, "aplicacao")
PORTAS = os.path.join(PKG, "portas")

EXTERNAS_DE_IO = {"psycopg2", "rpyc", "websockets", "numpy", "pandas",
                  "asyncio", "socket", "requests"}

def _arquivos(pasta):
    return [os.path.join(pasta, f) for f in sorted(os.listdir(pasta))
            if f.endswith(".py") and not f.startswith("__")]

def _imports(caminho):
    arvore = ast.parse(open(caminho, encoding="utf-8").read())
    raiz = set()
    for node in ast.walk(arvore):
        if isinstance(node, ast.Import):
            for a in node.names:
                raiz.add(a.name.split(".")[0])
                raiz.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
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

@pytest.mark.parametrize("arquivo", _arquivos(DOMINIO))
def test_dominio_nao_importa_nada_de_fora(arquivo):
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

@pytest.mark.parametrize("arquivo", _arquivos(APLICACAO))
def test_aplicacao_nao_importa_adaptador_nem_infra(arquivo):
    for nome in _imports(arquivo):
        assert "adaptadores" not in nome, f"{arquivo}: aplicação -> adaptadores"
        assert "infra" not in nome, f"{arquivo}: aplicação -> infra"

@pytest.mark.parametrize("arquivo", _arquivos(APLICACAO))
def test_aplicacao_nao_importa_biblioteca_de_io(arquivo):
    permitidos = {"threading", "time", "@1:time", "@1:sessao", "@1:coletar_snapshot"}
    achados = (_imports(arquivo) & EXTERNAS_DE_IO) - permitidos
    assert not achados, f"{os.path.basename(arquivo)} importa {sorted(achados)}"

@pytest.mark.parametrize("arquivo", _arquivos(PORTAS))
def test_portas_nao_importam_adaptador(arquivo):
    for nome in _imports(arquivo):
        assert "adaptadores" not in nome, f"{arquivo}: portas -> adaptadores"
        assert "infra" not in nome, f"{arquivo}: portas -> infra"

def test_nada_fora_de_infra_importa_wiring():
    culpados = []
    for camada in ("dominio", "aplicacao", "portas", "adaptadores"):
        for arquivo in _arquivos(os.path.join(PKG, camada)):
            if any("infra" in n or "wiring" in n for n in _imports(arquivo)):
                culpados.append(os.path.basename(arquivo))
    assert not culpados, f"importam infra: {culpados}"

def test_sem_estado_global_mutavel_nos_casos_de_uso():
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
    arvore = ast.parse(open(os.path.join(DOMINIO, "a9.py"), encoding="utf-8").read())
    classes = [n.name for n in arvore.body if isinstance(n, ast.ClassDef)]
    assert classes == [], f"a9.py virou classe: {classes} — o A9 é função pura"

RAIZ_MODULOS_LEGADOS = ("banco.py", "servidor_ws.py", "mt5_cliente.py")

def test_coletor_legado_nao_voltou_a_existir():
    caminho = os.path.join(PKG, "coletor.py")
    if not os.path.exists(caminho):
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
    dívida = {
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
    fonte = open(os.path.join(PKG, "mt5_cliente.py"), encoding="utf-8").read()
    assert "_copy_ticks_legado" not in fonte, (
        "o nome `_copy_ticks_legado` voltou; ele nao e legado — e o caminho "
        "rapido que tenta `exposed_copy_ticks_from` primeiro")
    assert "_copy_ticks_duas_pontes" in fonte, (
        "o metodo `_copy_ticks_duas_pontes` sumiu de `mt5_cliente.py`")

def test_preflight_coleta_existe_em_um_lugar_so():
    raiz = os.path.abspath(os.path.join(PKG, "..", "..", ".."))
    em_core = os.path.exists(os.path.join(raiz, "core", "preflight_coleta.py"))
    em_scripts = os.path.exists(
        os.path.join(raiz, "scripts", "preflight_coleta.py"))
    assert em_scripts, (
        "`scripts/preflight_coleta.py` sumiu — e o script que os humanos rodam")
    assert not em_core, (
        "`core/preflight_coleta.py` voltou: e copia do de `scripts/`")
