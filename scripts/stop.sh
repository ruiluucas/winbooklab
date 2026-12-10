#!/usr/bin/env bash
set -uo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 1
SO_APP=0

for arg in "$@"; do
  case "$arg" in
    --app) SO_APP=1 ;;
    -h|--help) sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "arg desconhecido: $arg"; exit 2 ;;
  esac
done

ok()    { printf '  \033[32m[ok]\033[0m %s\n' "$*"; }
falha() { printf '  \033[31m[!!]\033[0m %s\n' "$*"; }
info()  { printf '  \033[36m[..]\033[0m %s\n' "$*"; }

mata_electron() {
  local padrao="${RAIZ}/node_modules/electron/dist/electron"
  pgrep -f -- "$padrao" >/dev/null 2>&1 || return 1
  pkill -f -- "$padrao" 2>/dev/null || true
  for _ in $(seq 1 20); do
    pgrep -f -- "$padrao" >/dev/null 2>&1 || { ok "Electron encerrado"; return 0; }
    sleep 0.25
  done
  pkill -9 -f -- "$padrao" 2>/dev/null || true
  falha "Electron nao saiu em 5s; SIGKILL enviado"
}

echo
echo "=== derrubando winbooklab ==="

if mata_electron; then : ; else ok "Electron ja estava parado"; fi

if [ "$SO_APP" = 1 ]; then
  info "--app: stack docker mantido"
  echo
  exit 0
fi

if ! docker compose ps -a --format '{{.Name}}' 2>/dev/null | grep -q .; then
  ok "stack docker ja estava parado"
else
  info "docker compose down (volumes preservados)"
  if docker compose down 2>&1 | sed 's/^/     /'; then ok "stack docker derrubado"; else falha "docker compose down retornou erro"; fi
fi

echo
echo "Dados preservados em: mt5_config (config/conta do MT5), pgdata (banco)."
echo "Para apagar tambem:   docker compose down -v"
echo
