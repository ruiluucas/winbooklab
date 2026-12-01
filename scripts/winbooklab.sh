#!/usr/bin/env bash
# Win Book Map — atalho do desktop.
#
# O QUE MUDOU (01/12/2026)
#   O atalho subia TUDO antes de abrir o app: `start.sh` inteiro (docker compose,
#   build do renderer, MT5, ponte) e só no fim o Electron aparecia. O usuário
#   pediu o contrário: abrir a janela primeiro e ter, DENTRO dela, o controle
#   da stack (o painel "stack" da titlebar já sobe/derruba tudo por IPC).
#
#   Então o clique agora faz três coisas, nesta ordem:
#     1. abre o app (se ele não estiver aberto) — janela imediata;
#     2. espera o core publicar o WebSocket (até 120 s) enquanto o app mostra
#        "conectando";
#     3. avisa por notificação o resultado. SEM Konsole no caminho normal.
#
#   `--stack` (ou clique-direito → "Subir sem o app") mantém o comportamento
#   antigo para quem quer ver o log ao vivo no terminal.
#
# Uso: winbooklab.sh [--no-app | --stack]   (repassa para scripts/start.sh)
set -uo pipefail

RAIZ="/home/rui/Projetos/winbooklab"
LOG="$RAIZ/logs/launcher-$(date +%Y%m%d).log"
mkdir -p "$RAIZ/logs"

avisa() {
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -i "$RAIZ/app/build/icon.png" -a "Win Book Map" "${1:-Win Book Map}" "${2:-}" 2>/dev/null || true
  fi
}

# ---- modo terminal: log ao vivo (o comportamento antigo) -------------------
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

# ---- modo normal: janela primeiro ----------------------------------------
abre_app() {
  # Mesmo binário e mesma decisão de plataforma do app/launch.sh: X11 quando
  # há DISPLAY (inclusive XWayland), Wayland quando só há WAYLAND_DISPLAY.
  ( cd "$RAIZ/app" && ./launch.sh ) >>"$LOG" 2>&1
}

# UMA INSTÂNCIA DO LAUNCHER POR VEZ (corrigido 02/12/2026)
#
#   O BUG: este script NÃO espera o app sair. Ele abre a janela (`abre_app`
#   roda em subshell com `exec electron`) e segue para a espera do WebSocket
#   do core, que pode durar 120 s. Cada clique durante essa janela deixava
#   outro `winbooklab.sh` vivo — e, sem trava de instância única no Electron,
#   cada um abria OUTRA janela.
#
#   Sintoma relatado: "fecho e o app volta na minha cara". Não era a mesma
#   janela: era a próxima da fila abrindo.
#
#   Medido antes da correção: 5 processos `winbooklab.sh` e 3 do Electron.
#
#   Agora um lock com `flock` garante um launcher por vez. A trava do Electron
#   (`requestSingleInstanceLock` em app/main.js) é a segunda linha de defesa,
#   para quando alguém chamar `app/launch.sh` direto.
LOCK="${TMPDIR:-/tmp}/winbooklab-launcher.lock"
exec 9>"$LOCK"
if ! flock -n 9; then
  # Outro launcher já está no ar: ele abriu (ou vai abrir) a janela. Sair
  # calado é o comportamento certo — o usuário não quer duas janelas nem dois
  # avisos de notificação.
  avisa "Win Book Map" "Já abrindo…"
  exit 0
fi

if pgrep -f 'winbooklab/node_modules/electron' >/dev/null 2>&1; then
  : # app já aberto: só traz para a frente
else
  avisa "Win Book Map" "Abrindo o app…"
  abre_app || { avisa "Win Book Map" "Falhou ao abrir o app — veja logs/app-launch.log"; exit 1; }
fi

# Espera o WebSocket do core. Quem sobe a stack é o próprio app (painel da
# titlebar) ou este script, se o app estiver fechado.
for _ in $(seq 1 120); do
  ss -lnt 2>/dev/null | awk '{print $4}' | grep -q ':8765$' && exit 0
  sleep 1
done

# Sem core em 120 s: sobe pelo caminho de sempre, em segundo plano, e conta.
avisa "Win Book Map" "Core não subiu em 120 s — subindo a stack pela linha de comando"
( cd "$RAIZ" && ./scripts/start.sh --no-app >>"$LOG" 2>&1 ) &
exit 0
