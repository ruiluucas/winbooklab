#!/usr/bin/env bash
set -uo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 1
DIR_LOG="$RAIZ/logs"
# CANAL CORE->APP (10/12/2026): /dev/shm por default, WebSocket só em `ws`.
# O antigo TCP 8766 saiu; esta variável só vale quando WBL_CANAL=ws.
CANAL="${WBL_CANAL:-shm}"
WS_PORT="${WBL_WS_PORT:-8765}"
SHM_NOME="${WBL_SHM:-winbooklab}"
SO_APP=1
MODO_STATUS=0

for arg in "$@"; do
  case "$arg" in
    --status) MODO_STATUS=1; SO_APP=0 ;;
    --no-app) SO_APP=0 ;;
    -h|--help) sed -n '2,17p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "arg desconhecido: $arg"; exit 2 ;;
  esac
done

ok()    { printf '  \033[32m[ok]\033[0m %s\n' "$*"; }
falha() { printf '  \033[31m[!!]\033[0m %s\n' "$*"; }
info()  { printf '  \033[36m[..]\033[0m %s\n' "$*"; }

porta_escutando() { ss -lnt 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1$"; }

# O ELECTRON EM container/host precisa do mesmo /dev/shm do core. Sem isto,
# o app abre com `--shm-size` default (64 MB) e cria o `.cmd`/`.rsp` num
# tmpfs DIFERENTE do `/dev/shm/winbooklab` que o core lê — e os dois nunca
# se enxergam, sem erro nenhum de um lado só.
CANAL_MONTA_SHM=()
if [ "${WBL_CANAL:-shm}" != "ws" ] && [ -d "/dev/shm" ]; then
  CANAL_MONTA_SHM=(--shm-size=256m)
fi

estado() {
  echo
  echo "=== winbooklab ==="
  local saida
  saida="$(docker compose ps -a --format '{{.Service}} {{.State}} {{.Status}}' 2>/dev/null)"
  if [ -z "$saida" ]; then
    falha "nenhum servico do compose no ar"
  else
    local s st resto
    while read -r s st resto; do
      [ -n "$s" ] || continue
      if [ "$st" = "running" ]; then ok "$s ($resto)"; else falha "$s ($st $resto)"; fi
    done <<<"$saida"
  fi
  if [ "$CANAL" = "ws" ]; then
    if porta_escutando "$WS_PORT"; then ok "WebSocket do core no host :$WS_PORT (ws://127.0.0.1:$WS_PORT)"; else falha "WebSocket :$WS_PORT nao publicado"; fi
  fi
  if [ -e "/dev/shm/$SHM_NOME" ]; then
    ok "canal SHM em /dev/shm/$SHM_NOME ($(stat -c %s "/dev/shm/$SHM_NOME" 2>/dev/null || echo '?') B)"
  else
    falha "canal SHM ausente: /dev/shm/$SHM_NOME — o core nao publicou (ou nao esta de pe)"
  fi
  if app_viva "$RAIZ"; then ok "Electron"; else info "Electron nao esta aberto"; fi
  echo
}

if [ "$MODO_STATUS" = 1 ]; then estado; exit 0; fi

. "$RAIZ/scripts/lib/app_viva.sh"

command -v docker >/dev/null 2>&1 || { falha "docker nao encontrado"; exit 1; }
docker compose version >/dev/null 2>&1 || { falha "docker compose (plugin v2) nao encontrado"; exit 1; }

if [ ! -f "$RAIZ/.env" ]; then
  falha ".env nao existe"
  info "cp .env.example .env && chmod 600 .env   (e preencha MT5_PASSWORD/DB_PASSWORD)"
  exit 1
fi

if ! docker compose config --quiet 2>/tmp/wbl-compose.err; then
  falha "docker-compose.yml invalido ou variavel faltando no .env:"
  sed 's/^/     /' /tmp/wbl-compose.err
  exit 1
fi

CORE_NO_AR=0
docker compose ps --status running --format '{{.Service}}' 2>/dev/null | grep -qx core && CORE_NO_AR=1
if [ "$CANAL" = "ws" ] && porta_escutando "$WS_PORT" && [ "$CORE_NO_AR" = 0 ]; then
  falha "porta $WS_PORT ja esta ocupada por outro processo (nao e o core do compose)"
  ss -lntp 2>/dev/null | awk -v p=":$WS_PORT$" '$4 ~ p' | sed 's/^/     /'
  info "ajuste WBL_WS_PORT no .env e o endereco do app"
  exit 1
fi

mkdir -p "$DIR_LOG"
echo
echo "=== subindo winbooklab (docker compose) ==="
info "docker compose up -d (db, core)"
if ! docker compose up -d 2>&1 | sed 's/^/     /'; then
  falha "docker compose up falhou"
  exit 1
fi

if [ "${MT5_HOST:-127.0.0.1}" = "mt5" ]; then
  info "MT5_HOST=mt5: subindo o container do MT5 (profile mt5)"
  docker compose --profile mt5 up -d mt5 2>&1 | sed 's/^/     /'
fi

if [ "${MT5_HOST:-127.0.0.1}" != "mt5" ]; then
  info "MT5 no host: terminal + ponte RPyC + andaime"
  if ( cd "$RAIZ/core/python" && python3 -m winbookcore.abrir_mt5 subir 2>&1 | sed 's/^/     /' ); then
    ok "MT5 + ponte no host"
  else
    falha "MT5/ponte no host não subiram — veja logs/ponte.log"
  fi
fi

info "aguardando o core ficar healthy (ate 180s; o MT5 em container demora na primeira vez)"
LIMITE=180
for i in $(seq 1 "$LIMITE"); do
  SAUDE="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}sem-healthcheck{{end}}' wbl-core 2>/dev/null || echo ausente)"
  case "$SAUDE" in
    healthy|sem-healthcheck) break ;;
    unhealthy)
      falha "core reportou unhealthy"
      docker compose logs --tail=30 core | sed 's/^/     /'
      exit 1 ;;
    ausente)
      falha "container wbl-core nao esta rodando"
      docker compose ps | sed 's/^/     /'
      docker compose logs --tail=30 core 2>/dev/null | sed 's/^/     /'
      exit 1 ;;
  esac
  [ "$i" -eq 1 ] && info "…"
  sleep 1
done
[ "$SAUDE" = "healthy" ] || [ "$SAUDE" = "sem-healthcheck" ] || { falha "core nao ficou healthy em ${LIMITE}s"; exit 1; }
ok "core healthy"

if [ "$CANAL" != "ws" ]; then
  if [ -e "/dev/shm/$SHM_NOME" ]; then
    ok "canal SHM em /dev/shm/$SHM_NOME"
  else
    falha "core subiu mas /dev/shm/$SHM_NOME nao existe — verifique WBL_SHM e os logs"
    docker compose logs --tail=20 core | sed 's/^/     /'
    exit 1
  fi
fi
if [ "$CANAL" = "ws" ]; then
  if porta_escutando "$WS_PORT"; then
    ok "WebSocket em ws://127.0.0.1:$WS_PORT"
  else
    falha "core subiu mas o WebSocket :$WS_PORT nao esta publicado"
    docker compose logs --tail=20 core | sed 's/^/     /'
    exit 1
  fi
fi

if [ "$SO_APP" = 0 ]; then
  info "--no-app: Electron nao sera aberto"
elif app_viva "$RAIZ"; then
  ok "Electron ja esta rodando"
elif [ ! -f "$RAIZ/package.json" ]; then
  falha "package.json nao existe na raiz do projeto"
elif [ ! -x "$RAIZ/node_modules/.bin/electron" ]; then
  falha "node_modules ausente na raiz — rode: bun install"
  info  "o stack (core + db) está no ar; só o app não abre"
else
  if [ -d "$RAIZ/app/src" ]; then
    precisa_build=0
    if [ ! -f "$RAIZ/app/dist/index.html" ]; then
      precisa_build=1
    elif [ -n "$(find "$RAIZ/app/src" -newer "$RAIZ/app/dist/index.html" -name '*.tsx' -o -newer "$RAIZ/app/dist/index.html" -name '*.ts' 2>/dev/null | head -1)" ]; then
      precisa_build=1
    fi
    if [ "$precisa_build" = 1 ]; then
      info "build do renderer React (~70 s: dist ausente ou fontes mais novos)"
      if ( cd "$RAIZ/app" && bun run build >>"$DIR_LOG/app.log" 2>&1 ); then
        ok "dist/ gerado"
      else
        falha "build falhou — veja logs/app.log (caindo no renderer legado)"
      fi
    fi
  fi

  info "abrindo Electron no host"
  ELECTRON_BIN="$RAIZ/node_modules/.bin/electron"
  [ -x "$ELECTRON_BIN" ] || ELECTRON_BIN="$RAIZ/app/node_modules/.bin/electron"
  # Mesmo critério do app/launch.sh: decidir pelo socket que existe. `DISPLAY`
  # herdado apontando para X morto (Wayland puro) derruba o electron com
  # "Missing X server"; `--ozone-platform-hint=auto` erra do mesmo jeito.
  OZONE=x11
  if [ -n "${DISPLAY:-}" ]; then
    _host="${DISPLAY%%:*}"; _resto="${DISPLAY#*:}"; _num="${_resto%%.*}"
    if [ -n "$_host" ] || [ ! -S "/tmp/.X11-unix/X$_num" ]; then
      DISPLAY=""
    fi
  fi
  if [ -z "${DISPLAY:-}" ]; then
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
      OZONE=wayland
    fi
  fi
  ( cd "$RAIZ/app" && nohup "$ELECTRON_BIN" "$RAIZ/app/main.js" --ozone-platform="$OZONE" \
      >>"$DIR_LOG/app.log" 2>&1 & )
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if app_viva "$RAIZ"; then
      ok "Electron aberto"
      break
    fi
    sleep 1
  done
  if ! app_viva "$RAIZ"; then
    falha "Electron nao subiu — veja logs/app.log"
  fi
fi

estado
echo "Painel do MT5 (VNC):  http://127.0.0.1:${VNC_PORT:-3000}"
echo "Para derrubar:        ./scripts/stop.sh"
