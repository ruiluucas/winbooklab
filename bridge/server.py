from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import patch_wine_mt5
except ImportError:
    pass

try:
    import rpyc
    from rpyc.core.protocol import Connection
    from rpyc.lib import Timeout
    from rpyc.utils.server import ThreadedServer
except ImportError:
    sys.exit("ERRO: rpyc nao instalado. Rode dentro de um venv com rpyc>=6.")

from bridge.gate import gate
from bridge.servico import MT5Service

class _ConnectionComDreno(Connection):

    def serve(self, timeout=1, wait_for_lock=True, waiting=lambda: True):
        timeout = Timeout(timeout)
        if self._bind_threads:
            return self._serve_bound(timeout, wait_for_lock)

        with self._recv_event:
            if not self._recvlock.acquire(False):
                if wait_for_lock:
                    if not waiting():
                        return False
                    return self._recv_event.wait(timeout.timeleft())
                return False

        if not waiting():
            self._recvlock.release()
            with self._recv_event:
                self._recv_event.notify_all()
            return False

        try:
            data = self._channel.poll(timeout) and self._channel.recv()
        except Exception as exc:
            self._recvlock.release()
            if isinstance(exc, EOFError):
                self.close()
            raise

        if data:
            self._dispatch(data)
            if getattr(self, "_servidor_ocupado", False):
                self._servidor_ocupado = False
                raise EOFError()
            return True
        return False

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Ponte RPyC MT5 (roda no Wine).")
    ap.add_argument("-p", "--port", type=int, default=18812,
                    help="porta TCP (default 18812)")
    ap.add_argument("--host", default="localhost",
                    help="interface de bind (default localhost)")
    args = ap.parse_args(argv)

    _avisa_boot()

    server = ThreadedServer(
        MT5Service,
        hostname=args.host,
        port=args.port,
        protocol_config={
            "allow_exposed_attrs": True,
            "allow_public_attrs": False,
            "allow_pickle": False,
        },
    )
    _ConnectionComDreno.__module__ = "rpyc.core.protocol"
    gate.ligar()

    print(f">>> mt5server escutando em {args.host}:{args.port}", flush=True)
    print(f">>> serializacao explicita do MT5: ON "
          f"(espera={gate.teto_espera_s:.0f}s, trabalho={gate.teto_trabalho_s:.0f}s)",
          flush=True)

    try:
        server.start()
    except KeyboardInterrupt:
        server.close()
    return 0

def _avisa_boot() -> None:
    try:
        import MetaTrader5 as mt5

        ok = bool(mt5.initialize())
        print(f">>> MetaTrader5.initialize() no boot: {ok} {mt5.last_error()}",
              flush=True)
    except Exception as e:
        print(f">>> MetaTrader5 indisponivel no boot: {e}", flush=True)

if __name__ == "__main__":
    raise SystemExit(main())
