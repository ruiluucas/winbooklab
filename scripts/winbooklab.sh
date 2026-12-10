#!/usr/bin/env bash
set -uo pipefail

RAIZ="/home/rui/Projetos/winbooklab"
LOG="$RAIZ/logs/launcher-$(date +%Y%m%d).log"
mkdir -p "$RAIZ/logs"

avisa() {
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -i "$RAIZ/app/build/icon.png" -a "Win Book Map" "${1:-Win Book Map}" "${2:-}" 2>/dev/null || true
  fi
}

if [ "${1:-}" = "--stack" ] || [ "${1:-}" = "--no-app" ]; then
  exec konsole --title "Win Book Map — stack" -e bash -c "
    cd '$RAIZ'
    echo '=== Win Book Map — subindo a stack (sem abrir o app) ==='
    ./scripts/start.sh --no-app 2>&1 | tee -a '$LOG'
    echo
    echo '--- ENTER para fechar (a stack continua no ar)'
    read -r _
  "
fi

abre_app() {
  ( cd "$RAIZ/app" && ./launch.sh ) >>"$LOG" 2>&1
}

app_no_ar() {
  local pid
  for pid in $(/usr/bin/pgrep -x electron 2>/dev/null); do
    [ "$(readlink -f "/proc/$pid/cwd" 2>/dev/null)" = "$RAIZ/app" ] && return 0
  done
  return 1
}

if app_no_ar; then
  exit 0
fi

( cd "$RAIZ/app" && ./launch.sh ) >>"$LOG" 2>&1

espera_app() {
  while app_no_ar; do sleep 5; done
}
espera_app
exit 0