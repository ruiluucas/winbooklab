#!/usr/bin/env bash
# launch.sh — abre o painel (Electron) no host.
#
# É o alvo do atalho da área de trabalho. Não sobe infraestrutura: o core, o
# MT5 e o banco são containers (./scripts/start.sh). Este script só garante o
# Electron instalado e abre a janela no display da sessão.
#
# NÃO é `bun start`: `electron .` sem `--no-sandbox` falha em algumas
# distribuições e o `bun start` imediato some com o erro. E no Wayland o
# Electron precisa do `--ozone-platform` certo, senão a janela abre vazia no
# XWayland (ou não abre).
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

ERROS="$PWD/../logs/app-launch.log"
mkdir -p "$(dirname "$ERROS")"

fora() {
  echo "WIN Book Lab: $*" >&2
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -u normal "WIN Book Lab" "$*" 2>/dev/null || true
  fi
  exit 1
}

# ---- Electron instalado? (oculto no lançador: instalar leva minutos) --------
ELECTRON="./node_modules/electron/dist/electron"
if [ ! -x "$ELECTRON" ]; then
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -u low "WIN Book Lab" "Instalando Electron (primeira vez)…" 2>/dev/null || true
  fi
  echo "instalando electron (primeira vez)..." >>"$ERROS"
  bun install --no-audit --no-fund >>"$ERROS" 2>&1
  # o postinstall as vezes nao extrai; garante o binario
  if [ ! -f "$ELECTRON" ]; then
    node ./node_modules/electron/install.js >>"$ERROS" 2>&1 || true
    ZIP=$(find ~/.cache/electron -name "electron-v*-linux-x64.zip" 2>/dev/null | sort -V | tail -1)
    if [ -n "$ZIP" ] && [ ! -f "$ELECTRON" ]; then
      mkdir -p ./node_modules/electron/dist
      unzip -q "$ZIP" -d ./node_modules/electron/dist
      chmod +x "$ELECTRON"
      printf 'electron' > ./node_modules/electron/path.txt
    fi
  fi
fi
[ -x "$ELECTRON" ] || fora "não consegui instalar o Electron — detalhes em logs/app-launch.log"

# ---- display: Wayland do usuário quando não houver DISPLAY ----------------
# Mesma decisão do app/scripts/smoke.js: sem DISPLAY, o Wayland da sessão;
# com DISPLAY, X11. `--headless` não serve aqui: a janela é o ponto.
ARGS=(-no-sandbox)
if [ -n "${DISPLAY:-}" ]; then
  ARGS+=(--ozone-platform=x11)
elif [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -n "${WAYLAND_DISPLAY:-}" ]; then
  ARGS+=(--ozone-platform=wayland)
elif [ -n "${WAYLAND_DISPLAY:-}" ]; then
  ARGS+=(--ozone-platform=wayland)
else
  # Varrendo o runtime dir do usuário (lançado de cron/ssh sem sessão)
  for w in /run/user/"$(id -u)"/wayland-[0-9]*; do
    [ -S "$w" ] || continue
    XDG_RUNTIME_DIR="/run/user/$(id -u)"
    WAYLAND_DISPLAY="$(basename "$w")"
    export XDG_RUNTIME_DIR WAYLAND_DISPLAY
    ARGS+=(--ozone-platform=wayland)
    break
  done
fi
[ "${#ARGS[@]}" -gt 1 ] || fora "sem display gráfico (DISPLAY/WAYLAND_DISPLAY vazios)"

exec "$ELECTRON" "${ARGS[@]}" . "$@" >>"$ERROS" 2>&1
