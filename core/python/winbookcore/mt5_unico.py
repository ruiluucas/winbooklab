from __future__ import annotations

import fcntl
import os
import sys
import threading
import time

_PROFUNDIDADE = 0
_FD: int | None = None
_RLOCK = threading.RLock()

def prefixo() -> str:
    return os.getenv("MT5_PREFIXO",
                     os.path.expanduser("~/.local/share/mt5/wineprefix"))

def terminal_exe() -> str:
    return os.getenv(
        "MT5_TERMINAL",
        os.path.join(prefixo(), "drive_c/Program Files/MetaTrader 5/terminal64.exe"))

def lock_path() -> str:
    return os.getenv("MT5_LOCK",
                     os.path.expanduser("~/.local/share/mt5/ponte.lock"))

def registro_path() -> str:
    return os.getenv("MT5_REGISTRO",
                     os.path.expanduser("~/.local/share/mt5/terminal.pid"))

def proc_raiz() -> str:
    return os.getenv("MT5_PROC_RAIZ", "/proc")

class regiao_exclusiva:

    def __init__(self, prazo_s: float | None = None):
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
            try:
                fcntl.flock(_FD, fcntl.LOCK_UN)   # type: ignore[arg-type]
            finally:
                _RLOCK.release()
        else:
            _RLOCK.release()
        return False

def lock_segurado_por_filho_do_python() -> bool:
    return _FD is not None

def fd_herdado_segura_o_lock(_raiz: str | None = None) -> str | None:
    alvo = os.path.realpath(lock_path())
    try:
        fds = os.listdir("/proc/self/fd")
    except OSError:
        return None
    for n in fds:
        try:
            if os.readlink(f"/proc/self/fd/{n}") == alvo:
                return n
        except OSError:
            continue
    return None

def _nucleo(pid: int, raiz: str | None = None) -> int | None:
    raiz = proc_raiz() if raiz is None else raiz

    prefixo = _prefixo_de(pid, raiz)
    if not prefixo:
        return None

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
    env_prefixo = _env_wineprefix(pid, raiz)

    try:
        with open(f"{raiz}/{pid}/cmdline", "rb") as fh:
            cmd = fh.read().decode("utf-8", "replace")
    except OSError:
        return env_prefixo

    for parte in cmd.split("\x00"):
        baixo = parte.lower().replace("\\", "/")
        idx = baixo.find("/drive_c/")
        if idx > 0:
            return baixo[:idx]

    return env_prefixo

def _env_wineprefix(pid: int, raiz: str) -> str | None:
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
    raiz = proc_raiz() if raiz is None else raiz
    try:
        with open(f"{raiz}/{pid}/cmdline", "rb") as fh:
            return b"--portable" in fh.read()
    except OSError:
        return False

def terminais() -> dict[int, list[int]]:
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
    return dict(sorted(nos.items(), key=lambda kv: _inicio(kv[0])))

def terminais_abertos() -> list[int]:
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
    for pids in terminais_abertos():
        for pid in terminais().get(_nucleo(pids) or -1, [pids]):
            if _threads(pid) > 5:
                return pid
    return None

def escolher_oficial(nos: dict[int, list[int]] | None = None) -> int | None:
    nos = terminais() if nos is None else nos
    if not nos:
        return None
    reg = _registrado()
    if reg is not None:
        for nucleo, pids in nos.items():
            if reg == nucleo or reg in pids:
                return reg if reg in pids else pids[0]
    com_janela = [pids[0] for pids in nos.values() if _tem_janela(pids[0])]
    if com_janela:
        return com_janela[0]
    return next(iter(nos.values()))[0]

def _inicio(n: int) -> int:
    try:
        with open(f"{proc_raiz()}/{n}/stat") as fh:
            stat = fh.read()
        return int(stat.rsplit(")", 1)[1].split()[19])
    except (OSError, IndexError, ValueError):
        return n

def matar_terminal(pid: int, espera_s: float = 3.0,
                   oficial: int | None = None) -> bool:
    nucleo = _nucleo(pid) or pid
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
    try:
        os.kill(nucleo, 9)
    except OSError:
        pass

def poda(dry: bool = False) -> list[int]:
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
        if nucleo == nucleo_oficial or alvo == oficial or oficial in pids:
            continue
        if dry:
            print(f"mataria {alvo}", flush=True)
            podados.append(alvo)
            continue
        if matar_terminal(alvo, oficial=oficial):
            print(f"podado terminal64 duplicado: {alvo} (oficial {oficial})",
                  flush=True)
            podados.append(alvo)
    return podados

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
    with regiao_exclusiva(prazo_lock_s):
        nos = terminais()
        vivo = terminal_estavel()
        if vivo is not None or nos:
            oficial = escolher_oficial(nos)
            poda()
            if vivo is not None or terminais():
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
        import subprocess
        with regiao_exclusiva():
            poda()
            fd = _FD
            if fd is not None:
                os.set_inheritable(fd, True)
            raise SystemExit(subprocess.call(sys.argv[2:], close_fds=False))
    if cmd == "lock-segurado":
        fd = fd_herdado_segura_o_lock(".")
        print(fd or "")
        raise SystemExit(0 if fd else 1)
    print("uso: python -m winbookcore.mt5_unico {status|poda [--dry]|lock-segurado}",
          file=sys.stderr)
    raise SystemExit(2)
