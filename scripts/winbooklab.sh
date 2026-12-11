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
  local antes status
  antes=$(wc -l <"$LOG" 2>/dev/null || echo 0)
  ( cd "$RAIZ/app" && ./launch.sh ) >>"$LOG" 2>&1
  status=$?
  # O launch.sh termina com exec do electron: código != 0 é falha de launch.
  # Sem avisar, o ícone simplesmente "não abre nada".
  if [ "$status" -ne 0 ] || tail -n +$((antes + 1)) "$LOG" | grep -q "Error launching app\|Cannot find module"; then
    avisa "Win Book Map não abriu" "veja $RAIZ/logs/app-launch.log"
  fi
}

. "$RAIZ/scripts/lib/app_viva.sh"

if app_viva "$RAIZ"; then
  exit 0
fi

abre_app
exit 0