from __future__ import annotations

import os
import socket
import subprocess
import sys
import time

PREFIXO = os.getenv("MT5_PREFIXO", os.path.expanduser("~/.local/share/mt5/wineprefix"))
TERMINAL = os.getenv(
    "MT5_TERMINAL",
    os.path.join(PREFIXO, "drive_c/Program Files/MetaTrader 5/terminal64.exe"))
WINE = os.getenv("MT5_WINE", "wine")
PONTE = os.getenv("MT5_PONTE",
                  os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
                      os.path.dirname(os.path.abspath(__file__))))),
                      "scripts", "start_server.sh"))
PORTA_PONTE = int(os.getenv("MT5_PORTA_PONTE", "18812"))
HOST_GATEWAY = os.getenv("WBL_HOST_GATEWAY", "172.25.0.1")
PORTA_ANDAIME = int(os.getenv("WBL_PORTA_ANDAIME", "18813"))

def _porta_aberta(host: str, porta: int, prazo: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, porta), prazo):
            return True
    except OSError:
        return False

def terminal_rodando() -> bool:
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
    try:
        subprocess.run(["xdotool", "search", "--name", "MetaTrader 5",
                        "windowactivate"],
                       env=env, timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

def _lancar_terminal() -> int | None:
    if not os.access(TERMINAL, os.X_OK):
        print(f"terminal64.exe não encontrado em {TERMINAL}", file=sys.stderr)
        return None

    env = dict(os.environ)
    env["WINEPREFIX"] = PREFIXO
    env.setdefault("WINEDEBUG", "err+fixme")
    env.setdefault("WINEDLLOVERRIDES", "mscoree,mshtml=")
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    xauth = _xauth_da_sessao()
    if xauth:
        env.setdefault("XAUTHORITY", xauth)

    subprocess.run(["wineserver", "-k"], env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)

    print(f"abrindo MT5: {TERMINAL}", flush=True)
    subprocess.Popen(
        [WINE, TERMINAL], env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL, start_new_session=True,
        cwd=os.path.dirname(TERMINAL))

    for _ in range(50):
        if _pid_terminal() is not None:
            return _pid_terminal()
        time.sleep(0.2)
    return None

def abrir_mt5(espera_s: float = 90.0) -> int:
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
    pasta = f"/run/user/{os.getuid()}"
    try:
        cands = [os.path.join(pasta, n) for n in os.listdir(pasta) if n.startswith("xauth_")]
    except OSError:
        return None
    cands = [c for c in cands if os.path.exists(c)]
    return max(cands, key=os.path.getmtime) if cands else None

def _lancar_ponte(porta: int = PORTA_PONTE) -> None:
    print(f"subindo ponte: {PONTE} {porta}", flush=True)
    subprocess.Popen([PONTE, str(porta)],
                     stdin=subprocess.DEVNULL, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=False)

def abrir_ponte(espera_s: float = 30.0) -> int:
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

def vigiar_terminal(intervalo_s: float = 2.0) -> int:
    env = dict(os.environ)
    env["WINEPREFIX"] = PREFIXO
    log = lambda m: print(f"[vigia {time.strftime('%H:%M:%S')}] {m}", flush=True)  # noqa: E731
    vivia = terminal_rodando()
    if not vivia:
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
        if ausente < 2:
            continue
        log("terminal sumiu sem ordem do app — encerrando o Wine para nao relancar")
        subprocess.run(["pkill", "-f", "bridge/server.py"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["wineserver", "-k"], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log("Wine encerrado; vigia continua esperando o próximo terminal")
        vivia = False
        ausente = 0
        continue

def fechar_mt5() -> int:
    env = dict(os.environ)
    env["WINEPREFIX"] = PREFIXO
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
    if cmd == "subir":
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
        print("andaime removido (07/12/2026): o core usa network_mode: host e "
              "fala 127.0.0.1:18812 direto. Nada a fazer.", file=sys.stderr)
        return 2
    if cmd == "status":
        print(f"terminal: {'rodando' if terminal_rodando() else 'fechado'}")
        print(f"ponte :18812: {'ativa' if _porta_aberta('127.0.0.1', PORTA_PONTE) else 'parada'}")
        print(f"gateway do host: {HOST_GATEWAY}")
        from . import mt5_unico
        nos = mt5_unico.terminais()
        print(f"terminais (deve ser 0 ou 1): {len(nos)} oficial {mt5_unico.escolher_oficial(nos)}")
        return 0
    if cmd in ("vigiar", "watch"):
        return vigiar_terminal()
    print(__doc__, file=sys.stderr)
    return 2

if __name__ == "__main__":
    sys.exit(main())
