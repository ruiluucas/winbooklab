#!/usr/bin/env python3
"""healthcheck.py — healthcheck REAL da ponte MT5.

Nao basta `ss -tln`: a porta pode estar escutando e o servidor morto/errado
(MT5 desconectado do broker, terminal fechado, modulo MetaTrader5 sem buid).
Aqui abrimos uma conexao RPyC de verdade, executamos `initialize()` e lemos
`symbol_info()` no lado remoto.

Regra de ouro do pickling: namedtuples do MT5 NAO sobrevivem ao RPyC direto.
Serializamos no lado remoto com `json.dumps(..., default=str)` e recebemos str.

Exit codes:
    0  ponte SAUDAVEL (initialize ok + terminal conectado + symbol_info responde)
    1  qualquer falha (porta fechada, RPyC mudo, initialize False, symbol morto)
    2  erro de configuracao do ambiente (rpyc ausente, etc.)
"""
from __future__ import annotations

import argparse
import json
import socket
import sys

try:
    import rpyc
    from rpyc.utils.classic import obtain
except ImportError:
    print("health: ERRO: rpyc nao instalado neste interpretador", file=sys.stderr)
    sys.exit(2)


def porta_aberta(host: str, porta: int, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection((host, porta), timeout=timeout):
            return True
    except OSError:
        return False


def remoto_json(conn, expr: str):
    """Avalia `expr` no lado remoto e devolve objeto Python ja deserializado."""
    txt = obtain(conn.eval(f"import json as _j; _j.dumps({expr}, default=str)"))
    return json.loads(txt)


def main() -> int:
    ap = argparse.ArgumentParser(description="Healthcheck real da ponte MT5 (RPyC).")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("-p", "--port", type=int, default=18812)
    ap.add_argument("--symbol", default="PETR4", help="simbolo de sonda (default PETR4)")
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--json", action="store_true", help="saida JSON (para status.sh)")
    args = ap.parse_args()

    out = {"porta": args.port, "aberta": False, "initialize": None,
           "conectado": None, "symbol": args.symbol, "bid": None,
           "simbolos_total": None, "erro": None}

    if not porta_aberta(args.host, args.port):
        out["erro"] = f"porta {args.port} fechada (ponte nao esta no ar)"
        return _emit(out, args.json, ok=False)

    out["aberta"] = True
    try:
        conn = rpyc.classic.connect(args.host, args.port)
        conn._config["sync_request_timeout"] = 30
        try:
            init = obtain(conn.eval("__import__('MetaTrader5').initialize()"))
            out["initialize"] = bool(init)
            if not init:
                out["erro"] = "MetaTrader5.initialize() retornou False (terminal nao aceitou)"
                return _emit(out, args.json, ok=False)

            out["simbolos_total"] = int(obtain(conn.eval("__import__('MetaTrader5').symbols_total()")))
            ti = remoto_json(conn, "__import__('MetaTrader5').terminal_info()")
            out["conectado"] = bool(ti.get("connected")) if ti else None

            si = remoto_json(conn, f"__import__('MetaTrader5').symbol_info({args.symbol!r})")
            if si is None:
                out["erro"] = f"symbol_info({args.symbol!r}) retornou None"
                return _emit(out, args.json, ok=False)
            out["bid"] = si.get("bid")
            # ponte saudavel = initialize ok E terminal conectado ao broker E symbol_info responde
            ok = out["initialize"] is True and out["conectado"] is True
            if not ok:
                out["erro"] = "terminal_info().connected == False (MT5 sem conexao com o broker)"
            return _emit(out, args.json, ok=ok)
        finally:
            try:
                conn.eval("__import__('MetaTrader5').shutdown()")
            except Exception:
                pass
            conn.close()
    except Exception as e:  # RPyC mudo, timeout, handshake invalido
        out["erro"] = f"{type(e).__name__}: {e}"
        return _emit(out, args.json, ok=False)


def _emit(out: dict, as_json: bool, ok: bool) -> int:
    out["saudavel"] = ok
    if as_json:
        print(json.dumps(out, ensure_ascii=False))
    elif ok:
        print(f">>> PONTE SAUDAVEL  porta={out['porta']} simbolos={out['simbolos_total']} "
              f"{out['symbol']}.bid={out['bid']}")
    else:
        print(f">>> PONTE MORTA  {out['erro']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
