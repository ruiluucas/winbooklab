"""O ÚNICO caminho que pode subir terminal64.exe. Exclusivo e idempotente.

ORDEM DO DONO (07/12/2026, depois do dia perdido)
    "NÃO QUERO MAIS DE 1 METATRADER, TUDO DEVE USAR APENAS 1, SEM DISTINÇÕES"

O QUE ACONTECEU (medido em 07/12/2026)
    `scripts/start_server.sh` foi chamado 8x em background durante o pregão.
    Cada chamada checou a porta 18812 e, como o Wine leva 5-15 s para abrir,
    as 8 passaram pela checagem antes de qualquer porta existir. Resultado:

        8 scopes vivos · 7 `terminal64.exe` · 86 sockets CLOSE-WAIT
        captura parada 16 + 4 + 3 min, o dia inteiro perdido

    Era check-then-act em três lugares independentes: `start_server.sh`,
    `abrir_mt5.abrir_mt5()` e `app/lib/stack.js`. Nenhum deles falava com o
    outro, então nenhum conseguia ver a corrida do outro.

POR QUE UM MÓDULO E NÃO MAIS UM `flock` EM CADA SCRIPT
    Um lock só garante exclusão entre quem pega O MESMO lock. Três caminhos
    com três locks (ou com lock em um e não no outro — era o estado de
    `start_server.sh` contra `abrir_mt5.py`) repetem o incidente com nome
    novo. Aqui existe UM fd de lock, UM formato de registro e UMA definição de
    "o terminal é este". Todo mundo que quer um terminal chama
    `garantir_terminal()`: `start.sh`, `start_server.sh`, `abrir_mt5 subir`,
    `stack.js` e o painel. Sem distinções.

POR QUE `REGRESSO` NÃO ESTÁ EM `fcntl`
    `fcntl.flock` em Linux bloqueia `LOCK_EX` também contra o PRÓPRIO processo
    (flock é por open file description: reabrir o arquivo e pedir `LOCK_EX`
    trava). Sem o conjunto `REGRESSO`, o segundo `abrir()` no mesmo processo —
    exatamente o que threads concorrentes fazem — ficaria pendurado para
    sempre em vez de ser serializado. `gerir_lock()` é o único lugar que abre
    o fd, e é ele que marca o conjunto.
"""
from __future__ import annotations

import fcntl
import os
import sys
import threading
import time

#: Contador de profundidade: `regiao_exclusiva` aninhada no mesmo processo

_PROFUNDIDADE = 0
#: fd do lock, compartilhado por `regiao_exclusiva` e herdado pela ponte.
_FD: int | None = None
#: Serializa threads ANTES do flock. `flock` sozinho não faz isso (ver a
#: docstring de `regiao_exclusiva`): é por open file description.
_RLOCK = threading.RLock()


# --------------------------------------------------------------- caminhos
def prefixo() -> str:
    return os.getenv("MT5_PREFIXO",
                     os.path.expanduser("~/.local/share/mt5/wineprefix"))


def terminal_exe() -> str:
    return os.getenv(
        "MT5_TERMINAL",
        os.path.join(prefixo(), "drive_c/Program Files/MetaTrader 5/terminal64.exe"))


def lock_path() -> str:
    """O arquivo de lock. `MT5_LOCK` existe para teste e para quem opera dois
    prefixos de propósito — não é um "modo" alternativo da regra."""
    return os.getenv("MT5_LOCK",
                     os.path.expanduser("~/.local/share/mt5/ponte.lock"))


def registro_path() -> str:
    """Onde o pid "oficial" fica registrado (junto do lock, mesmo prefixo)."""
    return os.getenv("MT5_REGISTRO",
                     os.path.expanduser("~/.local/share/mt5/terminal.pid"))


def proc_raiz() -> str:
    """Raiz do `/proc` a inspecionar. `MT5_PROC_RAIZ` existe para TESTE.

    Por que injetável: `/proc` não deixa criar filhos (é o kernel), então a
    única forma de testar o parser de `comm`/`cmdline`/`stat`, a regra de
    núcleo wine e a escolha do oficial contra uma árvore de processos de
    verdade é apontar a LEITURA para uma árvore de arquivos. O código faz
    exatamente as mesmas chamadas de sistema; só muda o prefixo do caminho.
    """
    return os.getenv("MT5_PROC_RAIZ", "/proc")


# ------------------------------------------------------------------- lock
class regiao_exclusiva:
    """Context manager: só UM processo E só UMA thread por processo dentro.

    TRÊS DONOS, UM LOCK (reescrito 07/12/2026)
        A primeira versão pegava `flock(LOCK_NB)` num fd NOVO a cada
        chamada. Medido: com 8 threads no MESMO processo, DUAS entravam
        juntas. Causa: `flock` é por *open file description*. `LOCK_NB` num
        fd novo devolve EWOULDBLOCK porque OUTRO dono segura — não porque o
        fd é o mesmo. Como cada chamada abria o seu, a exclusão só valia
        entre processos, e o "segundo" era decidido pela sorte do
        agendamento.

        Agora há DOIS níveis, nesta ordem:
          1. `threading.RLock` do processo — serializa threads de verdade
             (não é `flock`, é o que `flock` não sabe fazer);
          2. `flock(LOCK_EX)` no fd compartilhado (`_FD`) — serializa
             processos. Ele é BLOQUEANTE de propósito: `LOCK_NB` com "espera
             dormindo" deixava `.5s` de folga entre a saída de um e a
             entrada do outro, e nesse vão outro dono podia declarar "não
             tem terminal" e lançar.
        O aninhamento no mesmo processo usa o RLock reentrante e só conta
        (`_PROFUNDIDADE`), sem re-pegar o flock.
    """

    def __init__(self, prazo_s: float | None = None):  # compat
        # `prazo_s` ficou por compatibilidade da API. Não há mais espera com
        # timeout: quem entra é serializado, não desiste. Um dono travado é
        # problema de saúde do processo, não do lock — e o fd é herdado pela
        # ponte, então "desistir" deixaria a decisão em aberto.
        self.prazo_s = prazo_s
        self._dono = False

    def __enter__(self):
        global _PROFUNDIDADE, _FD                                     # noqa: PLW0603
        _RLOCK.acquire()
        if _PROFUNDIDADE > 0:
            _PROFUNDIDADE += 1
            self._dono = False
            return self
        try:
            os.makedirs(os.path.dirname(lock_path()) or ".", exist_ok=True)
            if _FD is None:
                _FD = os.open(lock_path(), os.O_CREAT | os.O_RDWR, 0o600)
                # INHERITABLE NA ABERTURA (07/12/2026 — medido)
                #   Sem isto, o fd nasce `close-on-exec` (padrão do Python 3)
                #   e NÃO chega ao `start_server.sh` lançado por `_lancar_ponte`
                #   (`close_fds=False` não basta: o kernel fecha na execução).
                #   Resultado medido: a script recusava com "so nasce pelo
                #   gate" mesmo sendo lançada PELO gate, e a ponte não subia.
                #
                #       fds do shell filho: 0    <- o lock nunca chegou lá
                os.set_inheritable(_FD, True)
            fcntl.flock(_FD, fcntl.LOCK_EX)
        except BaseException:
            _RLOCK.release()
            raise
        _PROFUNDIDADE = 1
        self._dono = True
        return self

    def __exit__(self, *_exc):
        global _PROFUNDIDADE                                             # noqa: PLW0603
        _PROFUNDIDADE -= 1
        if self._dono:
            # O fd NÃO é fechado ao sair: fica aberto para reuso (outro
            # `regiao_exclusiva` no mesmo processo) e, sobretudo, para a
            # `start_server.sh` poder herdá-lo e saber que é herdeiro.
            try:
                fcntl.flock(_FD, fcntl.LOCK_UN)   # type: ignore[arg-type]
            finally:
                _RLOCK.release()
        else:
            _RLOCK.release()
        return False


def lock_segurado_por_filho_do_python() -> bool:
    """True se ESTE processo já está dentro de `regiao_exclusiva`.

    A `start_server.sh` herdada de um Python (`start.sh`/`stack.js`) herda o fd
    do lock: ela NÃO pode pegar o flock de novo (abrir o arquivo cria outro
    dono e trava contra o pai) e não precisa, porque o fd herdado já segura o
    lock. Distingue "alguém de fora segura" de "meu pai".

    NENHUM CHAMADOR HOJE (09/12/2026)
    Quem distingue é `fd_herdado_segura_o_lock` (logo abaixo), que lê
    `/proc/self/fd`. Esta função é o mesmo teste por estado do módulo e
    ficou sem consumidor. Não foi removida porque `_FD` e a semântica de
    herança continuam válidos — mas se ninguém a usar na próxima rodada de
    desintoxicação, ela sai junto com o teste que a acompanha.
    """
    return _FD is not None


def fd_herdado_segura_o_lock(_raiz: str | None = None) -> str | None:
    """Procura, no `/proc/self/fd`, um descritor apontando para o lock.

    Só é chamada pela script shell. Devolve o caminho do descritor herdado ou
    None. Usa `os.readlink` em vez de `lsof --pid` para não depender de lsof.
    """
    alvo = os.path.realpath(lock_path())
    try:
        fds = os.listdir("/proc/self/fd")
    except OSError:
        return None
    for n in fds:
        # `os.listdir` abre o próprio diretório num fd; é fechado ao voltar.
        # Só vale se o alvo for o arquivo de lock. `self/fd` NÃO usa
        # `proc_raiz()`: é o processo real, não a árvore inspecionada.
        try:
            if os.readlink(f"/proc/self/fd/{n}") == alvo:
                return n
        except OSError:
            continue
    return None


# ------------------------------------------------------- quem é o terminal
def _nucleo(pid: int, raiz: str | None = None) -> int | None:
    """`nucleo` = o `wineserver` desta sessão wine (id lógico do núcleo).

    UM terminal MT5 é UM núcleo wine. O `terminal64.exe` é o processo `main`
    dentro dele; o `terminal.exe` (motor de símbolos) é outro processo do
    MESMO núcleo. Contar `terminal64.exe` contava um; contar qualquer
    `terminal*.exe` contava dois. É por isso que a regra tem que ser núcleo.

    CORRIGIDO 07/12/2026 — SUBIR PELA ÁRVORE NÃO FUNCIONA NESTE HOST
        A versão anterior subia pelos PPIDs procurando um `comm` que
        começasse com "wine". Medi a árvore real do MT5 em execução:

            pid=154602 comm='main'      ppid=757
            pid=757    comm='systemd'   ppid=1

        O pai do `main` é o **systemd**, não o `wineserver` — o Wine 11 sobe
        o processo por `systemd --user`, e o `wineserver` (pid 154604) é
        IRMÃO, não ancestral. Resultado medido: `_nucleo` devolvia `None`
        para um MT5 vivo, `terminais()` devolvia `{}`, e o portão achava que
        não havia terminal nenhum. O `start_server.sh` então se recusava a
        subir a ponte ("só nasce pelo gate") e a captura ficava parada com o
        MT5 rodando na tela.

        Agora o núcleo é identificado pelo `wineserver` cujo diretório de
        trabalho / prefixo é o mesmo do processo. É o que de fato agrupa: um
        prefixo wine = um `wineserver` = um terminal.
    """
    raiz = proc_raiz() if raiz is None else raiz

    # 1) Qual prefixo wine este processo usa? É o que o Wine põe no ambiente
    #    e/ou no caminho do executável.
    prefixo = _prefixo_de(pid, raiz)
    if not prefixo:
        return None

    # 2) O `wineserver` vivo deste prefixo é o núcleo.
    candidatos: list[int] = []
    try:
        entradas = os.listdir(raiz)
    except OSError:
        return None
    for entrada in entradas:
        if not entrada.isdigit():
            continue
        outro = int(entrada)
        try:
            with open(f"{raiz}/{outro}/comm") as fh:
                if "wineserver" not in fh.read().strip():
                    continue
        except OSError:
            continue
        if _prefixo_de(outro, raiz) == prefixo:
            candidatos.append(outro)
    return min(candidatos) if candidatos else None


def _prefixo_de(pid: int, raiz: str) -> str | None:
    """Caminho do WINEPREFIX do processo — pelo `cmdline` ou pelo `environ`.

    `terminal64.exe` recebe o caminho do prefixo na própria cmdline
    (`.../wineprefix/drive_c/Program Files/MetaTrader 5/terminal64.exe`), o
    que já basta. O `wineserver` não recebe: lê-se de `environ` (`WINEPREFIX`).

    CAMINHO WINDOWS E RELANÇAMENTO (07/12/2026)
        A cmdline do Wine chega às vezes com separador invertido
        (`...\\terminal64.exe`) e às vezes com `/drive_c/` normal. Olhar só
        para `/drive_c/` devolvia `None` no primeiro caso.

        E o MT5 se RElança: o `main` novo pode vir com a cmdline `terminal64.exe`
        curta, sem prefixo. Nesse caso o prefixo vem do `environ` do próprio
        processo — que o Wine põe em todo filho do prefixo.
    """
    # Forma 0: WINEPREFIX do ambiente vale sempre que existir.
    env_prefixo = _env_wineprefix(pid, raiz)

    try:
        with open(f"{raiz}/{pid}/cmdline", "rb") as fh:
            cmd = fh.read().decode("utf-8", "replace")
    except OSError:
        return env_prefixo

    # Forma 1: caminho do executable dentro do prefixo. Aceita as duas
    # grafias de `drive_c` que o Wine emite.
    for parte in cmd.split("\x00"):
        baixo = parte.lower().replace("\\", "/")
        idx = baixo.find("/drive_c/")
        if idx > 0:
            return baixo[:idx]

    # Forma 2: sem caminho na cmdline (relançamento) — vale o ambiente.
    return env_prefixo


def _env_wineprefix(pid: int, raiz: str) -> str | None:
    """`WINEPREFIX` do processo, lido de `environ`. `None` se não houver."""
    try:
        with open(f"{raiz}/{pid}/environ", "rb") as fh:
            env = fh.read().decode("utf-8", "replace")
    except OSError:
        return None
    for item in env.split("\x00"):
        if item.startswith("WINEPREFIX="):
            return item.split("=", 1)[1]
    return None


def _threads(pid: int) -> int:
    try:
        return len(os.listdir(f"{proc_raiz()}/{pid}/task"))
    except OSError:
        return 0


def _vivo(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _tem_janela(pid: int, raiz: str | None = None) -> bool:
    """`--portable` no argv é o sinal medido (07/12/2026) de sessão de verdade.

    Um `wine terminal64.exe` sem `--portable` é o que a subida concorrente
    lança: sem diretório de dados próprio, sem sessão, e é exatamente o
    duplicado que disputou a conta. Espelha `lock_ponte._parece_sessao` —
    a mesma regra, para que a poda e o teste concordem.
    """
    raiz = proc_raiz() if raiz is None else raiz
    try:
        with open(f"{raiz}/{pid}/cmdline", "rb") as fh:
            return b"--portable" in fh.read()
    except OSError:
        return False


def terminais() -> dict[int, list[int]]:
    """`{nucleo: [pids main com terminal64.exe]}`, em ordem de início.

    NÃO filtra por prefixo: ordem do dono, todo `terminal64.exe` conta. Mas
    os que estão dentro do MESMO núcleo wine são o mesmo terminal — a lista
    por núcleo é o que impede contar um terminal como dois.
    """
    nos: dict[int, list[int]] = {}
    for entrada in os.listdir(proc_raiz()):
        if not entrada.isdigit():
            continue
        pid = int(entrada)
        try:
            with open(f"{proc_raiz()}/{pid}/comm") as fh:
                if fh.read().strip() != "main":
                    continue
            with open(f"{proc_raiz()}/{pid}/cmdline", "rb") as fh:
                if b"terminal64.exe" not in fh.read():
                    continue
        except OSError:
            continue
        nucleo = _nucleo(pid)
        if nucleo is None:
            continue
        nos.setdefault(nucleo, []).append(pid)
    for pids in nos.values():
        pids.sort()
    # ordem de início do núcleo: hora de start do /proc (stat campo 22).
    return dict(sorted(nos.items(), key=lambda kv: _inicio(kv[0])))


def terminais_abertos() -> list[int]:
    """PIDs de terminal64.exe, um por núcleo (compat com `lock_ponte`)."""
    return [pids[0] for pids in terminais().values()]


def _registrado() -> int | None:
    try:
        with open(registro_path()) as fh:
            pid = int(fh.read().strip() or 0)
    except (OSError, ValueError):
        return None
    return pid or None


def _escrever_registro(pid: int) -> None:
    os.makedirs(os.path.dirname(registro_path()) or ".", exist_ok=True)
    tmp = registro_path() + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(str(pid))
    os.replace(tmp, registro_path())


def terminal_estavel() -> int | None:
    """PID do terminal com >5 threads (o que `abrir_mt5` chama de estável)."""
    for pids in terminais_abertos():
        for pid in terminais().get(_nucleo(pids) or -1, [pids]):
            if _threads(pid) > 5:
                return pid
    return None


def escolher_oficial(nos: dict[int, list[int]] | None = None) -> int | None:
    """O terminal que SOBREVIVE quando há mais de um. Devolve o PID do `main`.

    POR QUE NÃO "O MAIS ANTIGO" (mudança 07/12/2026)
        A primeira versão matava `pids[1:]` — o mais velho é o que tem a
        sessão e o buffer do dia, então ficava. Errado em três casos medidos
        no incidente:
          1. o mais antigo é o que PERDEU a sessão (autenticação abortada,
             `nodrv_CreateWindow`); status vivo, sessão morta. Ordem de
             início não sabe disso; `--portable` sabe.
          2. a ORDEM de `os.listdir("/proc")` não é ordem de início nem é
             estável entre chamadas — `pids[0]` podia ser qualquer um.
          3. o app pediu um MT5; a subida que AUTO-REGISTROU o pid é a que o
             app está esperando. Matá-la faz o `abrir_mt5` esperar 90 s por um
             terminal que ele mesmo acabou de matar.

        Regra, em ordem, e o teste de cada uma está em
        `core/tests/test_mt5_unico.py`:
          1. o registrado (registry), se ainda existir E for sessão válida;
          2. senão, o primeiro com janela (`--portable`);
          3. senão, o primeiro por ordem de início (desempate determinístico).
    """
    nos = terminais() if nos is None else nos
    if not nos:
        return None
    reg = _registrado()
    if reg is not None:
        for nucleo, pids in nos.items():
            # Aceita o NÚCLEO ou qualquer `main` do núcleo: `_lancar_terminal`
            # grava o PID do `main`, mas quem escreveu o registro à mão (ou
            # um `--portable` antigo) pode ter gravado o `wine`. Já houve bug
            # de comparar `pids[0]` com o `main` e nunca casar.
            if reg == nucleo or reg in pids:
                return reg if reg in pids else pids[0]
    com_janela = [pids[0] for pids in nos.values() if _tem_janela(pids[0])]
    if com_janela:
        # `nos` já está em ordem de início, então a lista também está.
        return com_janela[0]
    return next(iter(nos.values()))[0]


def _inicio(n: int) -> int:
    """Starttime do núcleo (campo 22 do stat). Desempate determinístico."""
    try:
        with open(f"{proc_raiz()}/{n}/stat") as fh:
            stat = fh.read()
        return int(stat.rsplit(")", 1)[1].split()[19])
    except (OSError, IndexError, ValueError):
        return n


# ------------------------------------------------------------------- poda
def matar_terminal(pid: int, espera_s: float = 3.0,
                   oficial: int | None = None) -> bool:
    """`SIGTERM`, espera, `SIGKILL`. Devolve True se o núcleo sumiu.

    POR QUE CONFIRMAR O NÚCLEO E NÃO SÓ O PID (medido 25/11/2026)
        Matar `terminal64.exe` sozinho deixa o `wineserver` de pé, e ele
        RELANÇA o terminal a cada ~4 s — PID novo a cada ciclo. "Matei o main"
        não é "não tem mais MT5". Só devolvemos True quando o núcleo wine não
        está mais relançando terminal.

    `oficial`: NUNCA matar o terminal que a poda decidiu manter. Dois `main`
    no mesmo núcleo são um terminal, mas se o alvo e o oficial caírem no
    mesmo núcleo (launcher relançou, corrida entre podas) matar o núcleo
    apaga o oficial — trocava "um MT5" por "nenhum".
    """
    nucleo = _nucleo(pid) or pid
    # `oficial == pid` (o próprio oficial) e
    # `(_nucleo(oficial) or oficial) == nucleo` (o oficial é o núcleo deste, ou
    # o `main` do oficial está neste núcleo — mesmo quando a árvore não
    # resolve `_nucleo` e o oficial é o PID do próprio kernel). Ambas as
    # formas significam "o alvo é o oficial" e nenhuma depende de `ppid`.
    if oficial is not None and (oficial == pid
                                or (_nucleo(oficial) or oficial) == nucleo):
        print(f"não mato {pid}: compartilha núcleo com o oficial {oficial}",
              flush=True)
        return False
    try:
        os.kill(pid, 15)
    except OSError:
        pass
    for _ in range(max(1, int(espera_s / 0.1))):
        if not _tem_terminal_no_nucleo(nucleo):
            return True
        time.sleep(0.1)
    try:
        os.kill(pid, 9)
    except OSError:
        pass
    _matar_nucleo(nucleo)
    return not _tem_terminal_no_nucleo(nucleo)


def _tem_terminal_no_nucleo(nucleo: int) -> bool:
    return any(_nucleo(p) == nucleo for p in terminais_abertos() if _vivo(p))


def _matar_nucleo(nucleo: int) -> None:
    """`wineserver -k` é GLOBAL ao prefixo — não é ferramenta de poda.

    Ele derruba TODOS os programas do prefixo, inclusive a ponte RPyC e o
    próprio terminal bom, se chamado na hora errada; por isso a poda mata o
    PID específico e o `wineserver -k` só aparece em `fechar_mt5` (que quer
    justamente matar tudo). Ver docstring de `fechar_mt5` em `abrir_mt5.py`.
    """
    try:
        os.kill(nucleo, 9)
    except OSError:
        pass


def poda(dry: bool = False) -> list[int]:
    """Mantém o oficial; mata os outros. Devolve os PIDs podados.

    O OFICIAL SEMPRE SOBREVIVE (bug encontrado no próprio teste, 07/12/2026)
        `escolher_oficial` devolve o PID do `main` (ex. 805); `nos` é
        chaveado pelo NÚCLEO wine (ex. 804). A primeira versão comparava
        `pids[0]` com o oficial e, quando não casava, matava o núcleo — e
        "um MT5" virava ZERO (o terminal bom morria junto). Pior: a poda
        devolvia `None` sem aviso, então o chamador não via o estrago.
        Agora: núcleo do oficial resolvido por PID ou por pertinência, o
        oficial nunca entra em `matar_terminal`, e a função sempre devolve
        lista.
    """
    nos = terminais()
    if len(nos) <= 1:
        return []
    oficial = escolher_oficial(nos)
    podados: list[int] = []
    nucleo_oficial = None
    if oficial is not None:
        nucleo_oficial = _nucleo(oficial) or oficial
        for n, pids in nos.items():
            if oficial in pids or oficial == n:
                nucleo_oficial = n
                break
    for nucleo, pids in nos.items():
        alvo = pids[0]
        # `oficial` pode ser o `main` (805) e `alvo` o `pids[0]` (805): o
        # mesmo PID. Comparar assim é o que impede matar quem o registro
        # aponta como bom — e esta comparação é feita ANTES de qualquer
        # dependência de `_nucleo` (que uma árvore podem esconder).
        if nucleo == nucleo_oficial or alvo == oficial or oficial in pids:
            continue
        if dry:
            print(f"mataria {alvo}", flush=True)
            podados.append(alvo)
            continue
        # `oficial=` é a segunda trava: mesmo que a comparação de núcleo
        # falhe (árvore esquisita, `ppid` reciclado), `matar_terminal` recusa
        # matar quem divide núcleo com o oficial.
        if matar_terminal(alvo, oficial=oficial):
            print(f"podado terminal64 duplicado: {alvo} (oficial {oficial})",
                  flush=True)
            podados.append(alvo)
    return podados


# --------------------------------------------------------------- garantias
def _porta_aberta(porta: int) -> bool:
    import socket
    try:
        with socket.create_connection(("127.0.0.1", porta), 0.5):
            return True
    except OSError:
        return False


def garantir_terminal(lancar=None, *,
                      espera_s: float = 90.0,
                      prazo_lock_s: float = 120.0,
                      registro: bool = True) -> tuple[int | None, bool]:
    """Garante UM terminal64.exe. Devolve `(pid_oficial, lançou_agora)`.

    É o ÚNICO ponto que decide lançar. A sequência inteira está dentro do
    lock — inclusive a espera de estabilização. FORA do lock não pode ficar
    nada de "checar e lançar", porque é exatamente essa lacuna que produziu
    7 terminais: o check acontecia protegido e o lançamento, não.

    `lancar` é injetável só para teste (registra quantas vezes lançou). Em
    produção é `abrir_mt5._lancar_terminal`, que faz `wineserver -k` +
    `Popen`, e por isso NÃO é chamado quando já há terminal vivo.
    """
    with regiao_exclusiva(prazo_lock_s):
        nos = terminais()
        vivo = terminal_estavel()
        if vivo is not None or nos:
            oficial = escolher_oficial(nos)
            # Mais de um núcleo: podar ANTES de devolver "já no ar". Deixar
            # como estava era o bug de 07/12: o código dizia "já está
            # rodando" e os 7 ficavam.
            poda()
            if vivo is not None or terminais():
                # `oficial` já vem como PID do `main`; `vivo` idem. Preferir o
                # oficial: `terminal_estavel()` pode ser um duplicado que a
                # poda acabou de matar — devolvê-lo faria o app esperar por um
                # terminal que não existe mais.
                pid = oficial if oficial is not None else vivo
                if registro and pid:
                    _escrever_registro(pid)
                return pid, False
        if lancar is None:
            from . import abrir_mt5 as _am
            lancar = _am._lancar_terminal
        pid_novo = lancar()
        if pid_novo:
            _escrever_registro(pid_novo)
        fim = time.monotonic() + espera_s
        while time.monotonic() < fim:
            pid = terminal_estavel()
            if pid is not None:
                return pid, True
            time.sleep(0.5)
    return None, True


def ponte_viva(porta: int | None = None, lancar=None, *,
               espera_s: float = 30.0,
               prazo_lock_s: float = 120.0) -> tuple[bool, bool]:
    """Garante UMA ponte RPyC em `porta`. Devolve `(viva, lançou_agora)`.

    Mesmo desenho do terminal: a checagem da porta e o `Popen` do
    `start_server.sh` acontecem DENTRO do lock. O script herdado vê o fd
    herdado e NÃO tenta pegar o flock de novo (ver `lock_segurado_por_filho`).
    É isso que impede o ciclo: pai pega lock -> script tenta pegar -> trava.
    """
    porta = int(os.getenv("MT5_PORTA_PONTE", "18812")) if porta is None else porta
    with regiao_exclusiva(prazo_lock_s):
        if _porta_aberta(porta):
            return True, False
        if lancar is None:
            from . import abrir_mt5 as _am
            lancar = _am._lancar_ponte
        lancar(porta)
        fim = time.monotonic() + espera_s
        while time.monotonic() < fim:
            if _porta_aberta(porta):
                return True, True
            time.sleep(0.5)
        return False, True


def status() -> int:
    """`python -m winbookcore.mt5_unico status` — o que o operador vê."""
    nos = terminais()
    print(f"terminais MT5 (núcleos wine): {len(nos)}")
    for nucleo, pids in nos.items():
        print(f"  núcleo {nucleo} pids {pids} threads {_threads(pids[0])}")
    print(f"oficial: {escolher_oficial(nos)}")
    print(f"registro: {_registrado()}")
    return 0 if len(nos) <= 1 else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        raise SystemExit(status())
    if cmd == "poda":
        with regiao_exclusiva():
            poda(dry="--dry" in sys.argv)
        raise SystemExit(0)
    if cmd == "bash":
        # `bash <script> args...`: a script herdada detecta o fd herdado e
        # não tenta re-pegar o flock. Só quem a chamou daqui pode confiar
        # nisso — chamar a script direto continua pegando o lock sozinha.
        import subprocess
        with regiao_exclusiva():
            poda()
            fd = _FD
            if fd is not None:
                os.set_inheritable(fd, True)
            raise SystemExit(subprocess.call(sys.argv[2:], close_fds=False))
    if cmd == "lock-segurado":
        # chamada pela script shell: sai 0 se um fd herdado já segura o lock.
        fd = fd_herdado_segura_o_lock(".")
        print(fd or "")
        raise SystemExit(0 if fd else 1)
    print("uso: python -m winbookcore.mt5_unico {status|poda [--dry]|lock-segurado}",
          file=sys.stderr)
    raise SystemExit(2)
