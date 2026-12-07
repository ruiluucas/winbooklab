#!/usr/bin/env bash
# Sobe o stack do winbooklab via Docker Compose:
#
#   mt5 (VNC :3000 + RPyC :8001) -> core (WebSocket :8765) -> db (TimescaleDB)
#   depois abre o app Electron no host (precisa de display nativo).
#
# O core espera o MT5 ficar healthy (healthcheck em 8001) e sobe mesmo com o
# banco fora: o Postgres e arquivo morto, nao esta no caminho do sinal.
#
# Uso:
#   ./scripts/start.sh            sobe mt5+db+core e abre o app
#   ./scripts/start.sh --status   so mostra o estado
#   ./scripts/start.sh --no-app   sobe o stack, sem Electron
set -uo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 1
DIR_LOG="$RAIZ/logs"
WS_PORT="${WBL_WS_PORT:-8765}"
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
  if porta_escutando "$WS_PORT"; then ok "WebSocket do core no host :$WS_PORT (ws://127.0.0.1:$WS_PORT)"; else falha "WebSocket :$WS_PORT nao publicado"; fi
  # DETECTOR POR CWD (corrigido 02/12/2026): a linha de comando do Electron é
  # `.../winbooklab/app/node_modules/electron -no-sandbox ...` — não tem a
  # palavra "winbooklab" antes de "electron", então o padrão antigo nunca casava
  # e o status dizia "Electron nao esta aberto" com a janela na tela.
  local vivo=0
  for pid in $(pgrep -x electron 2>/dev/null); do
    [ "$(readlink -f "/proc/$pid/cwd" 2>/dev/null)" = "$RAIZ/app" ] && vivo=1 && break
  done
  if [ "$vivo" = 1 ]; then ok "Electron"; else info "Electron nao esta aberto"; fi
  echo
}

if [ "$MODO_STATUS" = 1 ]; then estado; exit 0; fi

# --- pre-condicoes ------------------------------------------------------
command -v docker >/dev/null 2>&1 || { falha "docker nao encontrado"; exit 1; }
docker compose version >/dev/null 2>&1 || { falha "docker compose (plugin v2) nao encontrado"; exit 1; }

if [ ! -f "$RAIZ/.env" ]; then
  falha ".env nao existe"
  info "cp .env.example .env && chmod 600 .env   (e preencha MT5_PASSWORD/DB_PASSWORD)"
  exit 1
fi

# o compose valida variaveis obrigatorias antes de puxar imagem nenhuma
if ! docker compose config --quiet 2>/tmp/wbl-compose.err; then
  falha "docker-compose.yml invalido ou variavel faltando no .env:"
  sed 's/^/     /' /tmp/wbl-compose.err
  exit 1
fi

# Porta ocupada: distinguir "terceiro rodando" de "core do compose ja no ar".
# A pergunta certa e feita ao compose — se o core dele esta Running, a porta e nossa.
CORE_NO_AR=0
docker compose ps --status running --format '{{.Service}}' 2>/dev/null | grep -qx core && CORE_NO_AR=1
if porta_escutando "$WS_PORT" && [ "$CORE_NO_AR" = 0 ]; then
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

# O MT5 NÃO sobe por `docker compose up`: ele tem `profiles: [mt5]` e, no
# caminho padrão, o core fala com o MT5 do HOST (Wine) via MT5_HOST=127.0.0.1.
# Quando MT5_HOST=mt5, o container é obrigatório — e sem ele o core fica
# healthy com o WebSocket aberto e NENHUM dado chegando, que é exatamente o
# modo de falha que o vigia existe para pegar. (auditoria 01/12/2026)
if [ "${MT5_HOST:-127.0.0.1}" = "mt5" ]; then
  info "MT5_HOST=mt5: subindo o container do MT5 (profile mt5)"
  docker compose --profile mt5 up -d mt5 2>&1 | sed 's/^/     /'
fi

# --- MT5 do HOST (Wine) + ponte RPyC -------------------------------------
# O QUE MUDOU (01/12/2026)
#   Antes o caminho do host (MT5_HOST=127.0.0.1) subia o core e parava aí: o
#   MT5 e a ponte eram trabalho manual, e o core ficava em "Connection
#   refused" em 18812 até alguém perceber. Como o app agora faz esta mesma
#   sequência pelo painel da stack (app/lib/stack.js), o shell tem de saber
#   fazê-la também — senão "tudo pelo desktop" vira "quase tudo".
#   Ordem: MT5 -> ponte -> andaime. A ponte precisa do terminal vivo.
if [ "${MT5_HOST:-127.0.0.1}" != "mt5" ]; then
  info "MT5 no host: terminal + ponte RPyC + andaime"
  # O MT5 precisa de display: sem DISPLAY/XAUTHORITY o Wine morre com
  # nodrv_CreateWindow e exit 69 (medido 01/12/2026).
  if ( cd "$RAIZ/core/python" && python3 -m winbookcore.abrir_mt5 subir 2>&1 | sed 's/^/     /' ); then
    ok "MT5 + ponte no host"
  else
    falha "MT5/ponte no host não subiram — veja logs/ponte.log"
  fi
  # ANDAIME REMOVIDO (07/12/2026 — auditado antes de apagar)
  #
  #   O andaime encaminhava TCP entre o container e o loopback do host
  #   (0.0.0.0:18813 -> 127.0.0.1:18812), para o core em rede do compose
  #   alcançar o MT5. Ele NÃO tem função desde 03/12/2026, quando o core
  #   passou a `network_mode: host`: já está na pilha do host e fala
  #   127.0.0.1:18812 direto (medido: 35 ms).
  #
  #   EVIDÊNCIA DA AUDITORIA
  #     .env               MT5_HOST=127.0.0.1  MT5_PORT=18812 — nunca 18813
  #     :18813             NÃO escutava
  #     processo           não existia
  #     docker-compose.yml "O caminho 172.25.0.1:18813 NÃO responde mais"
  #
  #   ESTE BLOCO NUNCA FUNCIONOU DE QUALQUER JEITO: ele testava a porta com
  #   `grep -q`, e neste host `grep` é symlink para `rg`, que recusa `-q`.
  #   O `if` lia falha, tentava subir, e o segundo teste também falhava —
  #   então o `start.sh` anunciava "andaime não abriu" e seguia. Ninguém notou
  #   porque nada dependia dele.
  #
  #   Se algum dia o core voltar para a rede do compose, o escape precisa ser
  #   reconstruído (route_localnet e rp_filter barram o loopback). Registro
  #   aqui para não virar arqueologia: o código antigo está no git, em
  #   `winbookcore.abrir_mt5 andaime`.
fi

# --- espera o healthcheck do core --------------------------------------
# O core depende do mt5 healthy (start_period 90s), entao o prazo total e generoso.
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

if ! porta_escutando "$WS_PORT"; then
  falha "core subiu mas o WebSocket :$WS_PORT nao esta publicado"
  docker compose logs --tail=20 core | sed 's/^/     /'
  exit 1
fi
ok "WebSocket em ws://127.0.0.1:$WS_PORT"

# --- app no host --------------------------------------------------------
if [ "$SO_APP" = 0 ]; then
  info "--no-app: Electron nao sera aberto"
elif pgrep -f 'electron .*winbooklab' >/dev/null 2>&1; then
  ok "Electron ja esta rodando"
elif [ ! -f "$RAIZ/app/package.json" ]; then
  falha "app/package.json nao existe (o agente do app ainda nao entregou)"
elif [ ! -x "$RAIZ/app/node_modules/.bin/electron" ] && \
     [ ! -x "$RAIZ/node_modules/.bin/electron" ]; then
  # NODE_MODULES AUSENTE (auditoria 01/12/2026)
  #   Antes isto caía no `bun start`, que falhava com `electron: comando não
  #   encontrado` (código 127) e mesmo assim o script imprimia
  #   "[ok] Electron iniciado". O operador ficava com a tela do app ausente e
  #   nenhuma pista. `node_modules` é gitignored: uma instalação limpa nunca
  #   tem o Electron.
  falha "app/node_modules ausente — rode: bun install (na raiz do projeto)"
  info  "o stack (core + db) está no ar; só o app não abre"
else
  # BUILD ANTES DE ABRIR (descoberto 01/12/2026)
  #   O `main.js` carrega `dist/index.html` e só cai no `renderer/` legado se
  #   o `dist` não existir. Ninguém rodava `bun run build`, então o Electron
  #   abria SEMPRE o renderer vanilla (2.105 linhas, 24 testes) em vez do
  #   React (`src/`, 9.676 linhas, 188 testes) — que estava pronto e testado.
  #   O operador via o app antigo sem saber que existia o novo.
  #
  #   Build leva ~70 s (o Tailwind domina). Só roda quando o `dist` falta ou
  #   está mais velho que os fontes, para não pagar isso em todo start.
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
  # WAYLAND (auditoria 01/12/2026)
  #   Esta máquina roda KDE/Wayland (`XDG_SESSION_TYPE=wayland`). O `bun start`
  #   chama `electron .` sem hint de plataforma e o binário morre com SIGTERM
  #   antes de desenhar a janela, sem mensagem útil. `--ozone-platform-hint=auto`
  #   deixa o Electron escolher Wayland nativo e cair em XWayland sozinho.
  #
  #   E o binário NÃO fica em `app/node_modules/.bin`: é um workspace único,
  #   então o hoisting o deixa em `node_modules/.bin` na raiz.
  ELECTRON_BIN="$RAIZ/node_modules/.bin/electron"
  [ -x "$ELECTRON_BIN" ] || ELECTRON_BIN="$RAIZ/app/node_modules/.bin/electron"
  ( cd "$RAIZ/app" && nohup "$ELECTRON_BIN" . --ozone-platform-hint=auto \
      >>"$DIR_LOG/app.log" 2>&1 & )
  # Espera o processo existir em vez de dormir 2 s e declarar sucesso:
  # o `bun start` leva mais que isso quando o Vite ainda precisa subir.
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if pgrep -f 'electron .*winbooklab' >/dev/null 2>&1; then
      ok "Electron aberto"
      break
    fi
    sleep 1
  done
  if ! pgrep -f 'electron .*winbooklab' >/dev/null 2>&1; then
    falha "Electron nao subiu — veja logs/app.log"
  fi
fi

estado
echo "Painel do MT5 (VNC):  http://127.0.0.1:${VNC_PORT:-3000}"
echo "Para derrubar:        ./scripts/stop.sh"
