from __future__ import annotations

import ast
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
MT5_CLIENTE = CORE / "python" / "winbookcore" / "mt5_cliente.py"

def _chamadas_de(funcao: str) -> list[ast.Call]:
    arvore = ast.parse(MT5_CLIENTE.read_text())
    alvo = next((n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef) and n.name == funcao), None)
    assert alvo is not None, f"{funcao} sumiu do mt5_cliente"
    return [n for n in ast.walk(alvo) if isinstance(n, ast.Call)]

def _chaves_do_config_de(funcao: str) -> list[str]:
    chaves: list[str] = []
    for ch in _chamadas_de(funcao):
        for kw in ch.keywords:
            if kw.arg == "config" and isinstance(kw.value, ast.Dict):
                chaves += [k.value for k in kw.value.keys
                           if isinstance(k, ast.Constant)]
    return chaves

def test_conexao_usa_socket_com_timeout_proprio():
    nomes = []
    timeout = None
    for ch in _chamadas_de("_conectar_rpyc"):
        f = ch.func
        nome = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
        nomes.append(nome)
        if nome == "create_connection":
            for kw in ch.keywords:
                if kw.arg == "timeout" and isinstance(kw.value, ast.Constant):
                    timeout = kw.value.value

    assert "create_connection" in nomes, (
        "_conectar_rpyc não abre o socket com timeout próprio: a abertura "
        "contra ponte muda fica sem teto")

    assert timeout is not None, (
        "create_connection sem timeout explícito: o default do SO deixa a "
        "abertura sem teto")
    assert timeout <= 10, (
        f"timeout de abertura = {timeout}s: precisa ficar bem abaixo do "
        f"limite do watchdog para não parecer travamento")

def test_nao_confia_em_connect_timeout_no_config():
    chaves = _chaves_do_config_de("_conectar_rpyc")
    assert "connect_timeout" not in chaves, (
        "voltou a confiar em config['connect_timeout'], que o rpyc 6.0.2 "
        "ignora: o teto tem de vir do socket")

def test_sync_request_timeout_continua_existindo():
    chaves = _chaves_do_config_de("_conectar_rpyc")
    assert "sync_request_timeout" in chaves, (
        "sync_request_timeout removido: uma chamada pendurada ficaria sem "
        "teto nenhum")

def test_watchdog_espera_mais_que_uma_reconexao():
    import inspect

    from winbookcore.infra.watchdog import LIMITE_PADRAO_S
    from winbookcore.mt5_cliente import ClienteMT5

    assinatura = inspect.signature(ClienteMT5.__init__)
    timeout_request = assinatura.parameters["timeout"].default
    connect_timeout = 5
    pior_reconexao = connect_timeout + timeout_request

    assert LIMITE_PADRAO_S >= pior_reconexao + 5, (
        f"watchdog {LIMITE_PADRAO_S}s sem folga sobre a pior reconexão "
        f"{pior_reconexao}s (connect {connect_timeout} + request "
        f"{timeout_request}): vai disparar em TODA queda")

def test_main_usa_a_constante_do_watchdog_como_default():
    import ast
    from pathlib import Path as P

    raiz = P(__file__).resolve().parents[1]
    src = (raiz / "main.py").read_text()
    arvore = ast.parse(src)

    achou_getenv = None
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        f = no.func
        nome = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
        if nome != "getenv" or not no.args:
            continue
        chave = no.args[0]
        if isinstance(chave, ast.Constant) and chave.value == "WBL_WATCHDOG_S":
            achou_getenv = no
            break

    if achou_getenv is None:
        return

    assert len(achou_getenv.args) >= 2, (
        "WBL_WATCHDOG_S sem default explícito")
    default = achou_getenv.args[1]
    assert not isinstance(default, ast.Constant), (
        f"default literal {getattr(default, 'value', '?')!r}: voltar a um "
        f"número fixo desconecta o main da constante de watchdog.py")

def test_handshake_usa_timeout_curto_proprio():
    from winbookcore.mt5_cliente import TIMEOUT_HANDSHAKE_S

    assert TIMEOUT_HANDSHAKE_S <= 8, (
        f"TIMEOUT_HANDSHAKE_S={TIMEOUT_HANDSHAKE_S}s: o handshake precisa "
        f"cortar antes de o laço parecer travado")

def test_handshake_nao_usa_o_timeout_de_trabalho():
    import ast as _ast

    arvore = _ast.parse(MT5_CLIENTE.read_text())
    alvo = next((n for n in _ast.walk(arvore)
                 if isinstance(n, _ast.FunctionDef) and n.name == "_conectar_rpyc"), None)
    assert alvo is not None

    for ch in _ast.walk(alvo):
        if not isinstance(ch, _ast.Call):
            continue
        for kw in ch.keywords:
            if kw.arg != "config" or not isinstance(kw.value, _ast.Dict):
                continue
            for k, v in zip(kw.value.keys, kw.value.values):
                if (isinstance(k, _ast.Constant)
                        and k.value == "sync_request_timeout"):
                    texto = _ast.unparse(v)
                    assert "self.timeout" not in texto, (
                        f"sync_request_timeout = {texto}: voltar a usar o "
                        f"timeout de trabalho deixa o handshake em 20 s "
                        f"(medido) contra uma ponte muda")
