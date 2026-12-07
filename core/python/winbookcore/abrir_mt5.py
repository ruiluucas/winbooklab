"""Abre o MT5 no host (Wine) e o andaime que deixa o container alcançá-lo.

PREFIXO: DEDICADO, NÃO LUTRIS (mudança 01/12/2026)
    Havia duas instalações do terminal nesta máquina e o código apontava para
    a do Lutris (`/mnt/Data/Windows/drive_c/Games`). O prefixo dedicado em
    `~/.local/share/mt5/wineprefix` é o que tem README, o Python embeddable e
    o `run-mt5mcp.sh` mantidos juntos, então é ele que vale: o Lutris foi
    aposentado. `MT5_PREFIXO` continua existindo para quem quiser apontar
    outro, mas o default agora é o dedicado.

POR QUE `wineserver -k` ANTES DE ABRIR (o bug que custou horas)
    Um wineserver deixado por sessão anterior mantém o prefixo num estado em
    que `winex11.drv` nunca inicializa. Todo programa então falha com
    `nodrv_CreateWindow` e o terminal sai com 69 (EX_UNAVAILABLE) sem
    imprimir nada. Medido em wine-11.23, mesmo prefixo, mesmo binário:

        wineserver -k ; wine terminal64.exe   -> janela, 20 threads, :443 ESTAB
        (wineserver velho) wine terminal64.exe -> nodrv_CreateWindow, exit 69

    Custou 2 s e é a diferença entre a janela e uma falha silenciosa.

POR QUE O CORE PRECISA DE PONTE
    O MT5 roda no HOST e a ponte RPyC (`mt5server.exe`, em 127.0.0.1) só
    escuta no loopback. O core vive num container: para ele `127.0.0.1` é o
    próprio container. O andaime encaminha TCP cru entre os dois mundos.

    `abrir-mt5`   sobe o terminal.
    `andaime`     encaminha o TCP entre o container e o loopback do host.

USO (rodar no HOST; só stdlib)
    python3 -m winbookcore.abrir_mt5 subir
    python3 -m winbookcore.abrir_mt5 status
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time

# ---------------------------------------------------------------- caminhos
# PREFIXO DEDICADO (01/12/2026). Antes apontava para o prefixo do Lutris
# (`/mnt/Data/Windows/drive_c/Games`), que foi aposentado: a instalação
# dedicada em ~/.local/share/mt5 tem README, winpy e run-mt5mcp.sh juntos.
PREFIXO = os.getenv("MT5_PREFIXO", os.path.expanduser("~/.local/share/mt5/wineprefix"))
TERMINAL = os.getenv(
    "MT5_TERMINAL",
    os.path.join(PREFIXO, "drive_c/Program Files/MetaTrader 5/terminal64.exe"))
# O prefixo dedicado NÃO usa umu-run/Lutris: abre com `wine` puro.
WINE = os.getenv("MT5_WINE", "wine")
# A PONTE QUE REALMENTE EXISTE (01/12/2026)
#   O default antigo era `~/Projetos/mt5-bridge/start_server.sh`, que nunca foi
#   versionado e não existe nesta máquina — `abrir_ponte()` fazia Popen de um
#   caminho inexistente e o core ficava em "Connection refused" em 18812.
#   O script agora vive no próprio repo e sobe a ponte com o python.exe do
#   Wine (~/.local/share/mt5/winpy) rodando bridge/server.py.
PONTE = os.getenv("MT5_PONTE",
                  os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
                      os.path.dirname(os.path.abspath(__file__))))),
                      "scripts", "start_server.sh"))
PORTA_PONTE = int(os.getenv("MT5_PORTA_PONTE", "18812"))
# defeito: o gateway do host na rede `winbooklab_default` (172.25.0.1 nesta máquina);
# o compose passa o valor real por WBL_HOST_GATEWAY.
# gateway da rede `winbooklab_default` = o IP do host naquela rede. O core
# conecta AQUI (não em 172.17.0.1: esse é o docker0 e o roteamento de volta
# para o loopback do host é descartado pelo kernel).
HOST_GATEWAY = os.getenv("WBL_HOST_GATEWAY", "172.25.0.1")
PORTA_ANDAIME = int(os.getenv("WBL_PORTA_ANDAIME", "18813"))


def _porta_aberta(host: str, porta: int, prazo: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, porta), prazo):
            return True
    except OSError:
        return False


def terminal_rodando() -> bool:
    """True se existe um terminal ATIVO — não só um processo nascendo.

    POR QUE NÃO BASTA PROCURAR O NOME (auditoria 01/12/2026)
        A versão anterior devolvia True assim que via `terminal64.exe` em
        `/proc`. O MT5 leva ~1 s para criar o processo e mais ~15 s para
        autenticar; se ele morre no meio (wineserver zumbi, saída por código 0)
        a checagem dizia "já está rodando" e nada abria — o mesmo "mentiu que
        funcionou" do start.sh.

        Agora exige sinal de vida real: mais de 5 threads. Um terminal em
        bootstrap tem 1–2; um terminal com janela tem 15–25.
    """
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm") as f:
                if f.read().strip() != "main":
                    continue
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                if b"terminal64.exe" not in f.read():
                    continue
            if len(os.listdir(f"/proc/{pid}/task")) > 5:
                return True
        except OSError:
            continue
    return False


def _pid_terminal() -> int | None:
    """PID do terminal ATIVO (mesma regra de `terminal_rodando`)."""
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm") as f:
                if f.read().strip() != "main":
                    continue
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                if b"terminal64.exe" not in f.read():
                    continue
            if len(os.listdir(f"/proc/{pid}/task")) > 5:
                return int(pid)
        except OSError:
            continue
    return None


def _traz_janela(env: dict) -> None:
    """Pede ao X11 para ativar a janela do terminal, sem matar nada.

    Antes existia só `wineserver -k`, que é GLOBAL ao prefixo: toda tentativa
    nova derrubava a sessão anterior — foi assim que a sessão que já estava
    autenticada no BTG morreu. Trazer a janela é o comportamento certo de
    "abrir pelo app": se já está aberto, mostra.
    """
    try:
        subprocess.run(["xdotool", "search", "--name", "MetaTrader 5",
                        "windowactivate"],
                       env=env, timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass    # sem xdotool não é erro; a janela só não vem para frente


def _lancar_terminal() -> int | None:
    """SÓ o lançamento. Chamado por `mt5_unico.garantir_terminal`, sob lock.

    POR QUE SEPARAR DO `abrir_mt5` (07/12/2026)
        `abrir_mt5()` fazia check-then-act (`terminal_rodando()` -> Popen)
        sem nenhum lock. Medi 8 chamadas concorrentes virarem 7 terminais: as
        8 viram "não está rodando" e as 8 lançaram. Agora a checagem e a
        decisão ficam em `mt5_unico.garantir_terminal`, dentro do flock; aqui
        sobra apenas o efeito, que só executa quando o gate já decidiu (e já
        está com o lock). Esta função não deve ser chamada de nenhum outro
        lugar.

    Devolve o PID do `terminal64.exe` que nasceu (~1 s) ou None.
    """
    if not os.access(TERMINAL, os.X_OK):
        print(f"terminal64.exe não encontrado em {TERMINAL}", file=sys.stderr)
        return None

    env = dict(os.environ)
    env["WINEPREFIX"] = PREFIXO
    # NUNCA `-all`: neste Wine o terminal pode sair com 69 sem imprimir nada
    # quando o canal de debug é mutado por completo.
    env.setdefault("WINEDEBUG", "err+fixme")
    env.setdefault("WINEDLLOVERRIDES", "mscoree,mshtml=")
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    # Wayland/X11 da sessão viva: sem isso o Wine não abre janela.
    xauth = _xauth_da_sessao()
    if xauth:
        env.setdefault("XAUTHORITY", xauth)

    # UM wineserver velho deixa o prefixo num estado em que winex11.drv não
    # inicializa: todo programa morre com `nodrv_CreateWindow` e exit 69.
    # Só aqui, com o terminal comprovadamente fora do ar (quem chama já
    # verificou isso DENTRO do lock).
    subprocess.run(["wineserver", "-k"], env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)

    # `setsid` + `start_new_session`: o terminal sobrevive ao processo que abriu.
    print(f"abrindo MT5: {TERMINAL}", flush=True)
    subprocess.Popen(
        [WINE, TERMINAL], env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL, start_new_session=True,
        cwd=os.path.dirname(TERMINAL))

    # Registra o PID do `main` recém-nascido para o registro do gate. Não é
    # decisão (essa já foi tomada); é só o pid "oficial" para a próxima poda.
    for _ in range(50):
        if _pid_terminal() is not None:
            return _pid_terminal()
        time.sleep(0.2)
    return None


def abrir_mt5(espera_s: float = 90.0) -> int:
    """Sobe o terminal (via `mt5_unico`) e espera ele ficar ESTÁVEL.

    `espera_s` também serve de prazo do lock: quem chega segundo ESPERA a
    subida do primeiro terminar e então vê o terminal pronto, em vez de lançar
    um segundo. Antes de 07/12/2026 o check não tinha lock e três caminhos
    diferentes lançavam em paralelo — 7 `terminal64.exe` em pé.
    """
    if not os.access(TERMINAL, os.X_OK):
        print(f"terminal64.exe não encontrado em {TERMINAL}", file=sys.stderr)
        return 2

    from . import mt5_unico

    try:
        pid, _lancou = mt5_unico.garantir_terminal(
            espera_s=espera_s, prazo_lock_s=max(espera_s, 120.0))
    except TimeoutError as e:
        print(f"MT5: {e}", file=sys.stderr)
        return 1

    if pid is None:
        print(f"MT5 não ficou estável em {espera_s:.0f}s "
              f"(veja logs/ do terminal no prefixo)", file=sys.stderr)
        return 1
    # JÁ ABERTO: traz para a frente. NÃO mata o wineserver — era isso que
    # derrubava a sessão autenticada a cada clique em "abrir".
    print(f"MT5 estável (pid {pid})", flush=True)
    _traz_janela(_env_wine())
    return 0


def _env_wine() -> dict:
    env = dict(os.environ)
    env["WINEPREFIX"] = PREFIXO
    xauth = _xauth_da_sessao()
    if xauth:
        env.setdefault("XAUTHORITY", xauth)
    return env


def _xauth_da_sessao() -> str | None:
    """O nome do XAUTHORITY muda a cada login: pega o mais recente."""
    pasta = f"/run/user/{os.getuid()}"
    try:
        cands = [os.path.join(pasta, n) for n in os.listdir(pasta) if n.startswith("xauth_")]
    except OSError:
        return None
    cands = [c for c in cands if os.path.exists(c)]
    return max(cands, key=os.path.getmtime) if cands else None


def _lancar_ponte(porta: int = PORTA_PONTE) -> None:
    """SÓ o lançamento da ponte. Chamado por `mt5_unico.ponte_viva`, sob lock.

    O fd do lock é HERDADO por este Popen (close_fds=False): a script filha
    detecta o fd herdado e não tenta pegar o flock de novo. Sem isso, o pai
    seguraria o lock enquanto espera, e a filha esperaria o lock do pai —
    travamento clássico.
    """
    print(f"subindo ponte: {PONTE} {porta}", flush=True)
    subprocess.Popen([PONTE, str(porta)],
                     stdin=subprocess.DEVNULL, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=False)


def abrir_ponte(espera_s: float = 30.0) -> int:
    """Sobe a ponte RPyC do host, uma só, via `mt5_unico.ponte_viva`.

    POR QUE NÃO SÓ `_porta_aberta` (07/12/2026)
        Era o mesmo check-then-act do terminal: porta fechada -> Popen. O
        Wine leva 5-15 s para abrir 18812, então N chamadas concorrentes
        abriam N pontes e cada uma puxava o seu wine/terminal. Agora a
        checagem e o lançamento vivem dentro do mesmo flock do terminal.
    """
    from . import mt5_unico

    try:
        viva, _lancou = mt5_unico.ponte_viva(
            PORTA_PONTE, espera_s=espera_s, prazo_lock_s=max(espera_s, 120.0))
    except TimeoutError as e:
        print(f"ponte: {e}", file=sys.stderr)
        return 1
    if viva:
        print(f"ponte ativa em 127.0.0.1:{PORTA_PONTE}", flush=True)
        return 0
    print(f"ponte não subiu em {espera_s:.0f}s (MT5 aberto?)", file=sys.stderr)
    return 1


# ANDAIME APAGADO (07/12/2026 — auditado antes de apagar)
#   Encaminhava TCP 0.0.0.0:18813 -> 127.0.0.1:18812 para o core em rede do
#   compose alcançar o MT5 no host. Sem função desde 03/12/2026, quando o core
#   passou a `network_mode: host` e fala 127.0.0.1:18812 direto (35 ms medido).
#
#   Evidência: `.env` usa MT5_PORT=18812 (nunca 18813); a porta 18813 nunca
#   escutava; o processo nunca existia; `docker-compose.yml` já registrava
#   "o caminho 172.25.0.1:18813 NÃO responde mais (TimeoutError)".
#
#   O bloco do `start.sh` que tentava subi-lo também falhava em silêncio:
#   testava a porta com `grep -q`, e neste host `grep` é symlink para `rg`,
#   que recusa `-q`. Ninguém notou porque nada dependia dele.
#
#   Se o core voltar para a rede do compose, o escape precisa ser
#   reconstruído de novo (route_localnet/rp_filter barram o loopback). O
#   código está no git: `git show HEAD~:core/python/winbookcore/abrir_mt5.py`.

def vigiar_terminal(intervalo_s: float = 2.0) -> int:
    """Fecha o Wine quando o terminal morre SEM ordem do app.

    O QUE ISTO CONSERTA (relatado 02/12/2026: "fecho o MetaTrader e ele volta
    do nada")
        Fechar o MT5 pelo X mata o `terminal64.exe`, mas o `wineserver` fica
        de pé — e ele RELANÇA o terminal a cada ~4 s. O código já sabia
        disso (`fechar_mt5` documenta a medição de 25/11), mas só tratava o
        caminho do APP: quando o app pedia para fechar, ele rodava
        `wineserver -k`. No fechamento PELO X não roda nada, então o Wine
        ressuscitava o terminal para sempre.

        Medido agora: `kill -TERM` no terminal64 -> novo PID em 2 s;
        `wineserver -k` -> nada sobra.

    O QUE ESTE VIGIA FAZ
        Observa `terminal_rodando()`. Quando ele cai, espera um instante (o
        terminal também morre sozinho em shutdown legítimo) e confirma que
        continua caído; então roda `wineserver -k`. Assim o fechamento pelo X
        passa a ser definitivo, sem depender do usuário saber que o Wine é
        quem religa.

    POR QUE NÃO MATAR NA PRIMEIRA DETECÇÃO
        `terminal_rodando()` exige >5 threads. Nos ~15 s de autenticação o
        MT5 ainda não tem isso, então um fechamento logo após abrir passaria
        por "morreu" e mataria um terminal que ia subir. A confirmação depois
        do intervalo evita esse falso positivo.
    """
    env = dict(os.environ)
    env["WINEPREFIX"] = PREFIXO
    log = lambda m: print(f"[vigia {time.strftime('%H:%M:%S')}] {m}", flush=True)  # noqa: E731
    vivia = terminal_rodando()
    if not vivia:
        # ESPERA o terminal aparecer em vez de sair (corrigido 02/12/2026).
        #   Sair aqui criava uma corrida: o app sobe o MT5 e o vigia em
        #   sequência, e se o vigia inicia antes do terminal ter >5 threads
        #   ele desistia — justamente no instante em que precisava existir.
        #   O MT5 leva ~15 s para autenticar; 120 s cobre com folga.
        log("terminal ainda nao subiu; esperando ate 120s")
        for _ in range(60):
            time.sleep(2.0)
            if terminal_rodando():
                vivia = True
                break
        if not vivia:
            log("terminal nao apareceu em 120s; vigia encerra")
            return 0
    log("vigia de MT5 ativo (fechar o terminal pelo X encerra o Wine)")
    ausente = 0
    while True:
        time.sleep(intervalo_s)
        agora = terminal_rodando()
        if agora:
            if not vivia:
                log("terminal voltou; vigiando de novo")
            ausente = 0
            vivia = True
            continue
        if not vivia:
            continue
        ausente += 1
        # Duas leituras seguidas sem terminal: nao e bootstrap, e fechamento.
        if ausente < 2:
            continue
        log("terminal sumiu sem ordem do app — encerrando o Wine para nao relancar")
        subprocess.run(["pkill", "-f", "bridge/server.py"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["wineserver", "-k"], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # NÃO sai: o usuário pode reabrir o MT5 pelo painel, e o vigia tem
        # que continuar valendo. Antes ele retornava e o segundo fechamento
        # já voltava a religar — a correção valia uma vez só.
        log("Wine encerrado; vigia continua esperando o próximo terminal")
        vivia = False
        ausente = 0
        continue


def fechar_mt5() -> int:
    """Fecha o terminal E a ponte. Idempotente: sai 0 com tudo já parado.

    POR QUE `wineserver -k` E NÃO SÓ O PID DO TERMINAL (medido 25/11/2026)
        Matar `terminal64.exe` sozinho não basta: o `wineserver` fica de pé e
        RELANÇA o terminal a cada ~4 s, para sempre. É o wineserver que mantém o
        prefixo vivo, então é ele que define "fechado".
    """
    env = dict(os.environ)
    env["WINEPREFIX"] = PREFIXO
    # andaime e ponte primeiro: eles só existem por causa do terminal.
    subprocess.run(["pkill", "-f", "winbookcore.abrir_mt5 andaime"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-f", "bridge/server.py"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["wineserver", "-k"], env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(20):
        if not terminal_rodando():
            print("MT5 fechado (terminal, ponte e andaime)", flush=True)
            return 0
        time.sleep(0.5)
    print("MT5 ainda responde depois de wineserver -k", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "andar"
    if cmd == "subir":          # MT5 + ponte, na ordem: a ponte precisa do MT5
        rc = abrir_mt5()
        return rc if rc else abrir_ponte()
    if cmd in ("abrir-mt5", "mt5"):
        return abrir_mt5()
    if cmd in ("fechar", "parar"):
        return fechar_mt5()
    if cmd == "abrir-ponte":
        return abrir_ponte()
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if cmd == "andaime":
        # Removido em 07/12/2026 (ver a nota onde ficava a classe `Andaime`).
        # Mantido apenas para não quebrar quem ainda chame no shell: falha
        # explícita em vez de "command not found" confuso.
        print("andaime removido (07/12/2026): o core usa network_mode: host e "
              "fala 127.0.0.1:18812 direto. Nada a fazer.", file=sys.stderr)
        return 2
    if cmd == "status":
        print(f"terminal: {'rodando' if terminal_rodando() else 'fechado'}")
        print(f"ponte :18812: {'ativa' if _porta_aberta('127.0.0.1', PORTA_PONTE) else 'parada'}")
        print(f"gateway do host: {HOST_GATEWAY}")
        # Uma linha extra com a contagem do gate (07/12/2026). O app lê a
        # PRIMEIRA linha, então "terminal: rodando" continuou intacto; o
        # operador ganha o número que diz se a ordem "um só MT5" está sendo
        # cumprida agora.
        from . import mt5_unico
        nos = mt5_unico.terminais()
        print(f"terminais (deve ser 0 ou 1): {len(nos)} oficial {mt5_unico.escolher_oficial(nos)}")
        return 0
    if cmd in ("vigiar", "watch"):
        # Ver `vigiar_terminal`: encerra o Wine quando o terminal morre sem
        # ordem do app, para fechar o MT5 pelo X ser definitivo.
        return vigiar_terminal()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
