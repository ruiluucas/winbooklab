"""Abre o MT5 no host (Wine) e o andaime que deixa o container alcançá-lo.

POR QUE ESTES DOIS FERRAMENTAS EXISTEM
    O MT5 roda no HOST (Lutris/umu, prefixo Wine próprio) e a ponte RPyC
    (`mt5server.exe`, publicado em `~/Projetos/mt5-bridge`) só escuta em
    `127.0.0.1`. O core vive num container: para ele, `127.0.0.1` é o próprio
    container. Logo:

        executável DO HOST                        quem alcança
        mt5server.exe 127.0.0.1:18812      ->     só processos do host
        andaime no gw do docker 0.0.0.0:18812 ->  QUALQUER container da rede

    Antes, o app Electron rodava no host e falava `127.0.0.1:18812` direto —
    não precisava de ponte nenhuma, e é por isso que "funcionava sem firewall".
    Agora o core é quem lê, então alguém precisa atravessar a fronteira. O
    `ufw` nunca teve culpa: era só o livelock de loopback (medido: 3 tentativas
    de 3 s, timeout nos dois gateways, com MT5 aberto e ponte viva).

    `abrir-mt5`   sobe o terminal (mesmo comando que o Lutris/umu usa).
    `andaime`     encaminha o TCP entre o container e o loopback do host.

    Os dois rodam como o usuário — nenhum precisa de root.

USO (pelo app, com o core no ar e o MT5 fora)
    docker compose exec -T core python -m winbookcore.abrir_mt5 abrir-mt5
    docker compose exec -T aviso python winbookcore... (ver andaime)

    Roda no HOST (python3 do sistema; só stdlib). O container não vê o
    prefixo Wine nem o `umu-run` — quem chama é o `LigarPonta`, pelo socket
    de controle montado em /var/run/docker.sock.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time

# ---------------------------------------------------------------- caminhos
PREFIXO = os.getenv("MT5_PREFIXO", "/mnt/Data/Windows/drive_c/Games")
TERMINAL = os.getenv(
    "MT5_TERMINAL",
    os.path.join(PREFIXO, "drive_c/Program Files/MetaTrader 5/terminal64.exe"))
UMU = os.getenv("MT5_UMU", os.path.expanduser("~/.local/share/lutris/runtime/umu/umu-run"))
PONTE = os.getenv("MT5_PONTE", os.path.expanduser("~/Projetos/mt5-bridge/start_server.sh"))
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
    """O comm do processo Wine é `main`; o cmdline tem `terminal64.exe`."""
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm") as f:
                if f.read().strip() != "main":
                    continue
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                if b"terminal64.exe" in f.read():
                    return True
        except OSError:
            continue
    return False


def abrir_mt5(espera_s: float = 90.0) -> int:
    """Sobe o terminal e espera ele aparecer. Devolve o exit code."""
    if terminal_rodando():
        print("MT5 já está rodando", flush=True)
        return 0
    if not os.access(TERMINAL, os.X_OK):
        print(f"terminal64.exe não encontrado em {TERMINAL}", file=sys.stderr)
        return 2
    if not os.access(UMU, os.X_OK):
        print(f"umu-run não encontrado em {UMU}", file=sys.stderr)
        return 2

    env = dict(os.environ)
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    # Wayland/X11 da sessão viva: sem isso o Wine não abre janela.
    xauth = _xauth_da_sessao()
    if xauth:
        env.setdefault("XAUTHORITY", xauth)
    # `setsid` + `start_new_session`: o terminal sobrevive ao processo que abriu.
    print(f"abrindo MT5: {TERMINAL}", flush=True)
    subprocess.Popen(
        [UMU, TERMINAL, "/portable"], env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL, start_new_session=True, cwd=os.path.dirname(TERMINAL))

    fim = time.time() + espera_s
    while time.time() < fim:
        if terminal_rodando():
            print("MT5 subiu", flush=True)
            return 0
        time.sleep(1.0)
    print(f"MT5 não subiu em {espera_s:.0f}s", file=sys.stderr)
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


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "andar"
    if cmd == "subir":          # MT5 + ponte, na ordem: a ponte precisa do MT5
        rc = abrir_mt5()
        return rc if rc else abrir_ponte()
    if cmd in ("abrir-mt5", "mt5"):
        return abrir_mt5()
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
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
