"""Conectar na ponte não pode travar minutos.

POR QUE (03/12/2026 — seis quedas medidas no pregão)
    Após cada queda eu media `ciclo=60000.93ms` (depois `20000.52ms`) no log
    do core, o watchdog disparando e o banco SEM GRAVAR — com a recuperação
    de fita já desligada. Ou seja: o travamento não era a recuperação.

    MEDIDO, o que ele é:
      - ponte MORTA (porta fechada):
            TCP           -> ConnectionRefusedError em 0,1 ms
            rpyc.connect  -> ConnectionRefusedError em 1,2 ms
        (rápido: não é o problema)
      - ponte VIVA-E-MUDA (socket aceito, handshake sem resposta):
            ficava os 60 s inteiros do `sync_request_timeout`
        (é o problema — 60.000 ms de laço parado)

    A ponte recém-subindo no Wine é justamente este segundo caso: o kernel
    aceita a conexão e o servidor demora a falar.

O ERRO QUE EU COMETI NO CAMINHO
    A primeira correção foi `config={"connect_timeout": 5}`. NÃO FUNCIONA:
    no rpyc 6.0.2 esse parâmetro é ignorado em `connect_stream` (verificado
    lendo a fonte da lib dentro do container). Medi `ciclo=20000.52ms` com
    ele configurado — prova de que não fazia nada.

    A correção real é abrir o SOCKET com timeout e entregar o stream pronto
    ao rpyc, que é o que estes testes exigem.
"""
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
    """`create_connection(..., timeout=N)` é quem limita a abertura.

    Sem isso, uma ponte viva-e-muda segura a reconexão até o
    `sync_request_timeout` inteiro (medido: 60.000 ms de laço parado,
    watchdog disparando, banco sem gravar).
    """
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
    """`connect_timeout` no config do rpyc 6 é IGNORADO — não serve de teto.

    Eu acreditei nele e medi `ciclo=20000.52ms` mesmo assim. Este teste
    impede que a "correção" volte a ser um parâmetro inerte no config.
    """
    chaves = _chaves_do_config_de("_conectar_rpyc")
    assert "connect_timeout" not in chaves, (
        "voltou a confiar em config['connect_timeout'], que o rpyc 6.0.2 "
        "ignora: o teto tem de vir do socket")


def test_sync_request_timeout_continua_existindo():
    """O teto de request não pode sumir na troca."""
    chaves = _chaves_do_config_de("_conectar_rpyc")
    assert "sync_request_timeout" in chaves, (
        "sync_request_timeout removido: uma chamada pendurada ficaria sem "
        "teto nenhum")


# --------------------------- watchdog x timeout: a relação que faltava
def test_watchdog_espera_mais_que_uma_reconexao():
    """Reconectar é LEGÍTIMO; o watchdog não pode acusar travamento por isso.

    MEDIDO 03/12/2026 — toda queda disparava "laço sem batimento há 16.0 s
    (limite 15.0 s)". O cliente espera até `sync_request_timeout` por uma
    resposta da ponte: acusar travamento antes disso é alarme falso em toda
    queda. Alarme que sempre toca não sinaliza nada.
    """
    import inspect

    from winbookcore.infra.watchdog import LIMITE_PADRAO_S
    from winbookcore.mt5_cliente import ClienteMT5

    assinatura = inspect.signature(ClienteMT5.__init__)
    timeout_request = assinatura.parameters["timeout"].default
    connect_timeout = 5          # fixado em `_conectar_rpyc`, ver acima
    pior_reconexao = connect_timeout + timeout_request

    # Folga de pelo menos 5 s: o batimento é do LAÇO, que pode estar a meio
    # ciclo quando a reconexão começa. Igualar ao pior caso não basta.
    assert LIMITE_PADRAO_S >= pior_reconexao + 5, (
        f"watchdog {LIMITE_PADRAO_S}s sem folga sobre a pior reconexão "
        f"{pior_reconexao}s (connect {connect_timeout} + request "
        f"{timeout_request}): vai disparar em TODA queda")


def test_main_usa_a_constante_do_watchdog_como_default():
    """O default NÃO pode ser um literal solto.

    MEDIDO 03/12/2026 — `main.py` fazia
    `os.getenv("WBL_WATCHDOG_S", "15")`: um 15 fixo. Mudar
    `LIMITE_PADRAO_S` em `watchdog.py` não tinha EFEITO NENHUM — o log
    seguia "limite 15.0" e o watchdog disparava em toda queda. Custou três
    rodadas de teste de fogo descobrir que a constante não era quem decidia.
    """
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
        return          # env var removida: a constante vale direto, ok

    assert len(achou_getenv.args) >= 2, (
        "WBL_WATCHDOG_S sem default explícito")
    default = achou_getenv.args[1]
    assert not isinstance(default, ast.Constant), (
        f"default literal {getattr(default, 'value', '?')!r}: voltar a um "
        f"número fixo desconecta o main da constante de watchdog.py")


def test_handshake_usa_timeout_curto_proprio():
    """O `sync_request_timeout` é quem manda no HANDSHAKE — medido, 3ª tentativa.

    MEDIDO: com ele em 20 s (o timeout de trabalho), conectar numa ponte
    MUDA levava 20.0 s — "ponte MUDA: ErroPonte em 20.0 s" — mesmo com
    `create_connection(timeout=5)`. O default da lib é 30 s.
    MEDIDO depois de separar: 5,0 s na muda, 0,0 s na porta fechada, e a
    ponte real segue em 9 ms conectando e 5 ms por leitura.
    """
    from winbookcore.mt5_cliente import TIMEOUT_HANDSHAKE_S

    assert TIMEOUT_HANDSHAKE_S <= 8, (
        f"TIMEOUT_HANDSHAKE_S={TIMEOUT_HANDSHAKE_S}s: o handshake precisa "
        f"cortar antes de o laço parecer travado")


def test_handshake_nao_usa_o_timeout_de_trabalho():
    """A config do connect NÃO pode levar `self.timeout` — é o valor longo."""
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
