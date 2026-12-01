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


def abrir_mt5(espera_s: float = 90.0) -> int:
    """Sobe o terminal e espera ele ficar ESTÁVEL. Devolve o exit code."""
    if not os.access(TERMINAL, os.X_OK):
        print(f"terminal64.exe não encontrado em {TERMINAL}", file=sys.stderr)
        return 2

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

    # JÁ ABERTO: traz para a frente. NÃO mata o wineserver — era isso que
    # derrubava a sessão autenticada a cada clique em "abrir".
    if terminal_rodando():
        pid = _pid_terminal()
        print(f"MT5 já está rodando (pid {pid}); trazendo a janela", flush=True)
        _traz_janela(env)
        return 0

    # UM wineserver velho deixa o prefixo num estado em que winex11.drv não
    # inicializa: todo programa morre com `nodrv_CreateWindow` e exit 69.
    # Só aqui, com o terminal comprovadamente fora do ar.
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

    # Espera ESTÁVEL, não "existe": o processo nasce em ~1 s e só ganha
    # janela com 15+ threads depois de autenticar. Declarar sucesso no
    # primeiro sinal foi o que fez o app dizer "MT5 subiu" com ele já morto.
    fim = time.time() + espera_s
    while time.time() < fim:
        if terminal_rodando():
            print("MT5 subiu e está estável", flush=True)
            _traz_janela(env)
            return 0
        time.sleep(1.0)
    print(f"MT5 não ficou estável em {espera_s:.0f}s "
          f"(veja logs/ do terminal no prefixo)", file=sys.stderr)
    return 1


def _xauth_da_sessao() -> str | None:
    """O nome do XAUTHORITY muda a cada login: pega o mais recente."""
    pasta = f"/run/user/{os.getuid()}"
    try:
        cands = [os.path.join(pasta, n) for n in os.listdir(pasta) if n.startswith("xauth_")]
    except OSError:
        return None
    cands = [c for c in cands if os.path.exists(c)]
    return max(cands, key=os.path.getmtime) if cands else None


def abrir_ponte(espera_s: float = 30.0) -> int:
    """Sobe a ponte RPyC do host (`start_server.sh`, do MT5 aberto)."""
    if _porta_aberta("127.0.0.1", PORTA_PONTE):
        print(f"ponte já ativa em 127.0.0.1:{PORTA_PONTE}", flush=True)
        return 0
    print(f"subindo ponte: {PONTE} {PORTA_PONTE}", flush=True)
    subprocess.Popen(["bash", PONTE, str(PORTA_PONTE)],
                     stdin=subprocess.DEVNULL, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fim = time.time() + espera_s
    while time.time() < fim:
        if _porta_aberta("127.0.0.1", PORTA_PONTE):
            print(f"ponte ativa em 127.0.0.1:{PORTA_PONTE}", flush=True)
            return 0
        time.sleep(0.5)
    print(f"ponte não subiu em {espera_s:.0f}s (MT5 aberto?)", file=sys.stderr)
    return 1


# ------------------------------------------------------------------ andaime
class Andaime:
    """Encaminha TCP: escuta em 0.0.0.0:18813 (rede do docker) e leva ao loopback.

    Não é um proxy de protocolo: são bytes crus. RPyC, WebSocket e qualquer
    coisa falada em TCP passam sem o andaime entender nada.
    """

    @classmethod
    def do_ambiente(cls) -> "Andaime":
        origem = os.getenv("WBL_ANDAIME_ORIGEM", f"{HOST_GATEWAY}:{PORTA_ANDAIME}")
        destino = os.getenv("WBL_ANDAIME_DESTINO", f"127.0.0.1:{PORTA_PONTE}")
        h1, p1 = origem.rsplit(":", 1)
        h2, p2 = destino.rsplit(":", 1)
        return cls((h1, int(p1)), (h2, int(p2)))

    def __init__(self, origem: tuple[str, int], destino: tuple[str, int]):
        self.origem = origem
        self.destino = destino
        self.fechados = 0

    def _encaminha(self, origem_sock, destino_sock) -> None:
        try:
            while True:
                dados = origem_sock.recv(65536)
                if not dados:
                    break
                destino_sock.sendall(dados)
        except OSError:
            pass
        finally:
            for s in (origem_sock, destino_sock):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    s.close()
                except OSError:
                    pass

    def servir(self) -> None:
        import threading
        servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        servidor.bind(self.origem)
        servidor.listen(16)
        print(f"andaime {self.origem[0]}:{self.origem[1]} -> "
              f"{self.destino[0]}:{self.destino[1]}", flush=True)
        ultimo_aviso = 0.0
        while True:
            try:
                cliente, endereco = servidor.accept()
            except OSError:
                continue
            if not _porta_aberta(*self.destino):
                # sem ponte do outro lado: fecha já, para o core ver "refused"
                # rápido em vez de esperar um timeout. Loga a cada 10 s — um
                # andaime mudo fazia o erro parecer "rede", não "ponte".
                agora = time.time()
                if agora - ultimo_aviso > 10:
                    ultimo_aviso = agora
                    print(f"[{time.strftime('%H:%M:%S')}] recusado ({self.fechados}): "
                          f"nada escuta em {self.destino[0]}:{self.destino[1]}",
                          flush=True)
                cliente.close()
                self.fechados += 1
                continue
            try:
                alvo = socket.create_connection(self.destino, 3.0)
            except OSError:
                cliente.close()
                self.fechados += 1
                continue
            for a, b in ((cliente, alvo), (alvo, cliente)):
                threading.Thread(target=self._encaminha, args=(a, b), daemon=True).start()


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
        # no host: destino é o loopback; no container: os dois vêm do ambiente
        Andaime.do_ambiente().servir()
        return 0
    if cmd == "status":
        print(f"terminal: {'rodando' if terminal_rodando() else 'fechado'}")
        print(f"ponte :18812: {'ativa' if _porta_aberta('127.0.0.1', PORTA_PONTE) else 'parada'}")
        print(f"gateway do host: {HOST_GATEWAY}")
        return 0
    if cmd in ("vigiar", "watch"):
        # Ver `vigiar_terminal`: encerra o Wine quando o terminal morre sem
        # ordem do app, para fechar o MT5 pelo X ser definitivo.
        return vigiar_terminal()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
