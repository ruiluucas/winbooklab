#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

PREFIXOS_NODE=(
  "$HOME/.hermes/tools"/node-*/bin
  "$HOME/.local/share/fnm"/node-versions/*/installation/bin
  "$HOME/.nvm/versions/node"/*/bin
  /usr/local/bin
  /usr/bin
)
for p in "${PREFIXOS_NODE[@]}"; do
  [ -x "$p/node" ] && case ":$PATH:" in
    *":$p:"*) ;;
    *) PATH="$p:$PATH" ;;
  esac
done
export PATH

command -v node >/dev/null 2>&1 || {
  echo "WIN Book Lab: node não encontrado no PATH nem nos prefixos conhecidos" >&2
  echo "  procurado em: ${PREFIXOS_NODE[*]}" >&2
  exit 1
}

ERROS="$PWD/../logs/app-launch.log"
mkdir -p "$(dirname "$ERROS")"

fora() {
  echo "WIN Book Lab: $*" >&2
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -u normal "WIN Book Lab" "$*" 2>/dev/null || true
  fi
  exit 1
}

ELECTRON="../node_modules/electron/dist/electron"
if [ ! -x "$ELECTRON" ]; then
  echo "instalando electron (primeira vez)..." >>"$ERROS"
  # O package.json é o da RAIZ agora (10/12/2026). `bun install` de dentro de
  # app/ não encontraria manifest e baixaria nada. Ele precisa manter o
  # `"main": "app/main.js"` — é por ele que o electron acha o main.js na raiz.
  ( cd .. && bun install --no-audit --no-fund ) >>"$ERROS" 2>&1
  if [ ! -f "$ELECTRON" ]; then
    node ../node_modules/electron/install.js >>"$ERROS" 2>&1 || true
    ZIP=$(find ~/.cache/electron -name "electron-v*-linux-x64.zip" 2>/dev/null | sort -V | tail -1)
    if [ -n "$ZIP" ] && [ ! -f "$ELECTRON" ]; then
      mkdir -p ../node_modules/electron/dist
      unzip -q "$ZIP" -d ../node_modules/electron/dist
      chmod +x "$ELECTRON"
      printf 'electron' > ../node_modules/electron/path.txt
    fi
  fi
fi
[ -x "$ELECTRON" ] || fora "não consegui instalar o Electron — detalhes em logs/app-launch.log"

# $PWD é app/ (o cd do topo); o código fica NELE, o node_modules e logs/ na raiz.
RAIZ_APP="$PWD"
RAIZ_PROJ="$(cd "$RAIZ_APP/.." && pwd)"

DIST="$PWD/dist/index.html"
precisa_build() {
  [ "${WBL_SKIP_BUILD:-0}" = "1" ] && return 1
  [ -f "$DIST" ] || return 0
  local mt_dist fonte
  mt_dist=$(stat -c '%Y' "$DIST")
  while IFS= read -r fonte; do
    [ -n "$fonte" ] || continue
    [ "$(stat -c '%Y' "$fonte")" -gt "$mt_dist" ] && return 0
  done < <(find src -type f \( -name '*.ts' -o -name '*.tsx' -o -name '*.js' -o -name '*.mjs' \
              -o -name '*.css' -o -name '*.html' \) 2>/dev/null; ls index.html 2>/dev/null)
  return 1
}

if precisa_build; then
  echo "=== build do renderer ($(date -Is)) ===" >>"$ERROS"
  if ! ../node_modules/.bin/vite build --config vite.config.mts >>"$ERROS" 2>&1; then
    fora "o build do renderer falhou — detalhes em logs/app-launch.log"
  fi
fi

ARGS=(-no-sandbox --disable-gpu --disable-gpu-sandbox)
# --disable-gpu: nesta máquina o processo de GPU do Electron morre com
# `GPU process isn't usable. Goodbye.` (error_code=1002) e derruba o
# renderer junto — a janela abre, pisca e fecha. O app desenha em canvas 2D,
# não precisa de GPU. Se algum dia forçar aceleração: remova estas flags.
#
# Plataforma: decidir pelo socket que existe, não pela variável. Lançado do
# desktop a sessão traz DISPLAY do XWayland; lançado de shell sem display
# (teste, ssh), só há o socket wayland-*. `--ozone-platform=auto` não existe
# (vira "Invalid ozone platform: auto" e o processo aborta).
[ -n "${WBL_DEBUG:-}" ] && ARGS+=(--remote-debugging-port=9333)

JANELA=""
if [ -n "${DISPLAY:-}" ]; then
  _host="${DISPLAY%%:*}"; _resto="${DISPLAY#*:}"; _num="${_resto%%.*}"
  if [ -z "$_host" ] && [ -S "/tmp/.X11-unix/X$_num" ]; then
    JANELA="x11"
  fi
fi
if [ -z "$JANELA" ]; then
  _wl=""
  if [ -n "${WAYLAND_DISPLAY:-}" ]; then
    case "$WAYLAND_DISPLAY" in
      /*) _wl="$WAYLAND_DISPLAY" ;;
      *)  _wl="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/$WAYLAND_DISPLAY" ;;
    esac
  fi
  if [ -z "$_wl" ]; then
    for w in /run/user/"$(id -u)"/wayland-[0-9]*; do
      [ -S "$w" ] || continue
      _wl="$w"; break
    done
  fi
  if [ -n "$_wl" ] && [ -S "$_wl" ]; then
    XDG_RUNTIME_DIR="$(dirname "$_wl")"
    WAYLAND_DISPLAY="$(basename "$_wl")"
    export XDG_RUNTIME_DIR WAYLAND_DISPLAY
    JANELA="wayland"
  fi
fi

case "$JANELA" in
  x11)     ARGS+=(--ozone-platform=x11) ;;
  wayland) ARGS+=(--ozone-platform=wayland) ;;
  *)       fora "sem display gráfico utilizável (DISPLAY/WAYLAND_DISPLAY sem socket)" ;;
esac

# Entrada do electron: o arquivo do main, não ".". Com "." (e sem o manifest
# antigo em app/) o electron resolve o dir e falha com `Cannot find module
# '<projeto>/app'` — a janela nunca abre. Passar app/main.js direto é estável,
# qualquer que seja a forma do launch ou o cwd.
ENTRADA="$RAIZ_APP/main.js"
[ -f "$ENTRADA" ] || fora "app/main.js não encontrado em $RAIZ_APP"

exec "$ELECTRON" "${ARGS[@]}" "$ENTRADA" "$@" >>"$ERROS" 2>&1
