set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

PREFIXOS_NODE=(
  "$HOME/.hermes/tools"/node-*/bin
  "$HOME/.local/share/fnm"/node-versionsbin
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
