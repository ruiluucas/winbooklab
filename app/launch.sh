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

# NODE E npx NO PATH — MESMO QUANDO O LAUNCHER NÃO OS TEM (07/12/2026)
#
#   O clique no ícone da área de trabalho roda este script por um launcher
#   que NÃO herda o PATH do shell do usuário. Neste host, `node`/`npx` vivem
#   em `~/.hermes/tools/node-*/bin` — não são pacote do sistema. Resultado
#   medido: pelo terminal o app abria; pelo ícone, `npx vite build` dava
#   "command not found", o `precisa_build` disparava, o build falhava e o
#   app simplesmente não aparecia. Nenhuma janela, nenhum erro visível: só
#   a notificação "o build do renderer falhou".
#
#   Consertar no `.desktop` resolveria um atalho e deixaria os outros; aqui
#   vale para qualquer launcher (ícone, menu, autostart, cron).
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

# NOTIFICAÇÕES INFORMATIVAS: REMOVIDAS (07/12/2026 — pedido do dono)
#   "não entendo o porquê de aparecer notificações quando o app abre… acho
#    inútil"
#
#   Eram dois `notify-send -u low` no caminho normal de abertura:
#
#       "Instalando Electron (primeira vez)…"   (primeira vez, raro)
#       "Reconstruindo o renderer…"             (TODA vez que src/ mudou)
#
#   O segundo dispara em qualquer edição de .ts/.tsx/.css — ou seja, o app
#   notificava sempre que alguém mexia no código. O operador abre o app para
#   operar, não para saber que houve build.
#
#   O que NÃO mudou: `fora()` acima continua notificando. Falha de abertura é
#   o caso em que a notificação tem função — se a janela não abre, o
#   `notify-send` é a única coisa que o operador vê. Diante de erro também vai
#   tudo para logs/app-launch.log.

# ---- Electron instalado? (oculto no lançador: instalar leva minutos) --------
ELECTRON="./node_modules/electron/dist/electron"
if [ ! -x "$ELECTRON" ]; then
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

# TOKEN DO HANDSHAKE (04/12/2026)
#   `politica_ws.py` recusa origem `file://`/`null` sem `?token=`, e é essa a
#   origem que o Electron manda em `loadFile()`. O preload lê
#   `process.env.WBL_WS_TOKEN` e repassa ao renderer. Sem carregar o .env
#   aqui, o Electron sobe SEM a variável e a tela fica em "core desconectado"
#   para sempre — 205 recusas medidas no log do core antes desta correção.
#
#   Carregado à mão (não `source`) porque o .env não é shell: valores podem
#   ter espaços e `#` que o bash interpretaria. Só a linha do token importa.
#
#   DOIS LUGARES (07/12/2026 — tela vazia medida)
#     A versão de 04/12 procurava SÓ em `app/.env`. Esse arquivo NUNCA existiu
#     neste repo: o `.env` do projeto fica na RAIZ (um nível acima de `app/`).
#     Resultado medido hoje: o Electron subia com `WBL_WS_TOKEN` AUSENTE do
#     ambiente (`/proc/<pid>/environ`), o preload expunha string vazia, o
#     renderer conectava sem `?token=` e o core recusava a cada 5 s —
#     75 conexões em 5 min, log:
#       "WebSocket recusado: origem opaca file:// sem token valido"
#     e a tela do desktop ficava vazia.
#
#     A correção de 04/12 estava CERTA no diagnóstico e errada no caminho: ela
#     descrevia "tela fica em core desconectado para sempre" e então olhava num
#     arquivo que não existe. Uma condição silenciosa (`[ -f ]`) num caminho
#     errado não falha — ela simplesmente não faz nada, e o defeito continua.
#
#   Agora procura em `app/.env` (se algum dia existir, para override local) e
#   depois na raiz. O primeiro que tiver a chave vence.
RAIZ_APP="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RAIZ_PROJ="$(cd "$RAIZ_APP/.." && pwd)"
if [ -z "${WBL_WS_TOKEN:-}" ]; then
  for _envf in "$RAIZ_APP/.env" "$RAIZ_PROJ/.env"; do
    [ -f "$_envf" ] || continue
    # `sed`, NÃO `grep -E` (07/12/2026)
    #   Neste host `/home/rui/.local/bin/grep` é symlink para `/usr/bin/rg`.
    #   O `rg` não aceita `-E` (flag do grep) e aborta com
    #   "error parsing flag -E: unknown encoding: -e" — ou seja, a versão
    #   anterior deste bloco falhava em runtime no shell do usuário, não só
    #   no meu.
    #   `sed -n 's/^WBL_WS_TOKEN=//p'` é POSIX, não depende de alias e faz
    #   exatamente a mesma coisa sem regex estendido.
    _tok=$(sed -n 's/^WBL_WS_TOKEN=//p' "$_envf" | tail -1)
    if [ -n "$_tok" ]; then
      export WBL_WS_TOKEN="$_tok"
      break
    fi
  done
  unset _tok
fi
if [ -z "${WBL_WS_TOKEN:-}" ]; then
  # Falha VISÍVEL, não silenciosa: sem token a janela abre vazia e ninguém
  # liga uma coisa à outra. Melhor gritar aqui.
  echo "AVISO: WBL_WS_TOKEN nao encontrado em app/.env nem na raiz —" \
       "o core vai RECUSAR o WebSocket e a tela ficara vazia." >&2
fi

# ---- renderer atualizado? (04/12/2026) --------------------------------------
#
#   `main.js` serve `app/dist/` ESTÁTICO quando não está em modo dev, e
#   `dist/` está no `.gitignore` (é artefato, não fonte). Este script nunca
#   buildava.
#
#   Consequência medida: editei a Titlebar, 5 testes passaram, commit feito —
#   e o app abriu o bundle de 01/12. SEM erro, sem aviso: só o código velho.
#   Quem abria o app via a UI de três dias atrás.
#
#   Agora builda quando algum fonte do renderer for mais novo que o
#   `dist/index.html`. Build é ~55 s (o Tailwind domina), então a checagem é
#   por mtime: sem fonte novo, o launcher abre em 1 s como antes.
#
#   `WBL_SKIP_BUILD=1` pula — para quando o build já foi feito à mão e não se
#   quer pagar a checagem.
DIST="$PWD/dist/index.html"
precisa_build() {
  [ "${WBL_SKIP_BUILD:-0}" = "1" ] && return 1
  [ -f "$DIST" ] || return 0                    # não há o que servir
  local mt_dist fonte
  mt_dist=$(stat -c '%Y' "$DIST")
  # Só `src/` e os arquivos de raiz que o Vite lê (index.html, config, css).
  while IFS= read -r fonte; do
    [ -n "$fonte" ] || continue
    [ "$(stat -c '%Y' "$fonte")" -gt "$mt_dist" ] && return 0
  done < <(find src -type f \( -name '*.ts' -o -name '*.tsx' -o -name '*.css' \
              -o -name '*.html' \) 2>/dev/null; ls index.html 2>/dev/null)
  return 1
}

if precisa_build; then
  echo "=== build do renderer ($(date -Is)) ===" >>"$ERROS"
  if ! npx vite build >>"$ERROS" 2>&1; then
    # Build quebrado NÃO abre a UI velha escondido: avisa e sai.
    fora "o build do renderer falhou — detalhes em logs/app-launch.log"
  fi
fi

# ---- display: Wayland do usuário quando não houver DISPLAY ----------------
# Mesma decisão do app/scripts/smoke.js: sem DISPLAY, o Wayland da sessão;
# com DISPLAY, X11. `--headless` não serve aqui: a janela é o ponto.
ARGS=(-no-sandbox)
# Debug remoto só sob demanda (inspeção). Sem WBL_DEBUG=1 a porta não abre —
# abrir sempre seria uma superfície a mais no terminal do operador.
[ -n "${WBL_DEBUG:-}" ] && ARGS+=(--remote-debugging-port=9333)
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
