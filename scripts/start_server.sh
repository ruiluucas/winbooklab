#!/usr/bin/env bash
set -uo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WINPY="${MT5_WINPY:-$HOME/.local/share/mt5/winpy}"
PREFIXO="${WINEPREFIX:-$HOME/.local/share/mt5/wineprefix}"
SERVIDOR="$RAIZ/bridge/server.py"
LOG="$RAIZ/logs/ponte.log"
PORTA="${1:-18812}"
BIND="${WBL_PONTE_BIND:-127.0.0.1}"
mkdir -p "$RAIZ/logs"

PYTHON_GUARDA="$RAIZ/.venv/bin/python"
[ -x "$PYTHON_GUARDA" ] || PYTHON_GUARDA="python3"
GATE=(-m winbookcore.mt5_unico)
# O patch de IAT da IPC do MT5 mora em $WINPY. Sem ele no PYTHONPATH, o
# bridge/server.py cai no `except ImportError` e initialize() espera 30 s
# antes de estourar timeout de IPC no Wine.
export PYTHONPATH="$RAIZ/core/python:$WINPY${PYTHONPATH:+:$PYTHONPATH}"

if [ "$PORTA" = "--status" ]; then
  if ss -ltn 2>/dev/null | rg -q ':18812 '; then echo "ponte: ativa (:18812)"; else echo "ponte: parada"; fi
  exit 0
fi

LOCK_SEGURADO=0
if "$PYTHON_GUARDA" "${GATE[@]}" lock-segurado >/dev/null 2>&1; then
  LOCK_SEGURADO=1
fi
if [ "$LOCK_SEGURADO" = 0 ]; then
  echo "ERRO: start_server.sh agora so nasce pelo gate; rode:" >&2
  echo "      PYTHONPATH=$RAIZ/core/python python -m winbookcore.mt5_unico" >&2
  echo "      ou scripts/start.sh" >&2
  exit 2
fi

[ -f "$SERVIDOR" ] || { echo "ERRO: $SERVIDOR nao existe" >&2; exit 1; }
[ -f "$WINPY/python.exe" ] || { echo "ERRO: python do Wine ausente em $WINPY" >&2; exit 1; }

para_windows() { printf 'Z:%s' "$(printf '%s' "$1" | tr '/' '\\\\')"; }
SERVER_WIN="$(para_windows "$SERVIDOR")"
WINPY_WIN="$(para_windows "$WINPY")"

export WINEPREFIX="$PREFIXO"
export WINEDEBUG="${WBL_WINEDEBUG:--all}"
export WINEDLLOVERRIDES="mscoree,mshtml="
export DISPLAY="${DISPLAY:-:0}"
XAUTH="$(ls -t /run/user/$(id -u)/xauth_* 2>/dev/null | head -1)"
[ -n "${XAUTH:-}" ] && export XAUTHORITY="${XAUTHORITY:-$XAUTH}"

exec 9>&- 2>/dev/null || true

exec setsid wine "$WINPY/python.exe" "$SERVER_WIN" -p "$PORTA" --host "$BIND" \
  >>"$LOG" 2>&1 </dev/null