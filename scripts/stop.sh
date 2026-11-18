#!/usr/bin/env bash
# Derruba o stack do winbooklab.
#
# Ordem inversa da subida: Electron (host) -> core -> db/mt5.
# Os volumes (mt5_config, pgdata) sao PRESERVADOS: `down` remove containers e
# rede, nao dados. Para apagar os dados tambem: docker compose down -v.
#
# Uso:
#   ./scripts/stop.sh          derruba app e stack
#   ./scripts/stop.sh --app    derruba so o Electron (stack continua)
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

# Electron abre filhos; encerrar so o npm deixa o renderer orfao
mata_electron() {
  pgrep -f 'electron .*winbooklab' >/dev/null 2>&1 || return 1
  pkill -f 'electron .*winbooklab' 2>/dev/null || true
  for _ in $(seq 1 20); do
    pgrep -f 'electron .*winbooklab' >/dev/null 2>&1 || { ok "Electron encerrado"; return 0; }
    sleep 0.25
  done
  pkill -9 -f 'electron .*winbooklab' 2>/dev/null || true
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

# `docker compose ps` sem -a so mostra Running; container em estado `created`
# (up que falhou) ficaria de fora e o stop mentiria "ja estava parado".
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
