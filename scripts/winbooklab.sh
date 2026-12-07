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

# UMA INSTÂNCIA POR VEZ? NÃO AQUI (corrigido 02/12/2026)
#
#   Havia um `flock` neste script para evitar "duas janelas por dois cliques".
#   Ele resolvia o sintoma errado: a instância única é trabalho do Electron
#   (`requestSingleInstanceLock` em app/main.js, que já existe). Como o Plasma
#   lança o `.desktop` duas vezes (o clique + o "StartupNotify" reenviado), o
#   segundo lançamento recebia `flock -n` ocupado, saía com código 0 e levava
#   junto o app que o primeiro tinha acabado de abrir — janela pisca e some.
#   `requestSingleInstanceLock` faz a coisa certa: a segunda cópia entrega os
#   argumentos e sai, sem tocar no processo da primeira.
#
# Tutor do app: este script fica vivo enquanto o app vive, para que o processo
# não fique órfão da sessão que o lançou (sem isso, no launcher do `.desktop` o
# Electron morre poucos segundos depois, sem mensagem).
# DETECTOR: `pgrep -f` casa com a própria linha deste script (o caminho
# `winbooklab/app/...` aparece no texto do `-f`), então usamos o NOME do
# processo — o binário do Electron se chama literalmente `electron` e vive em
# .../winbooklab/app/node_modules/electron/dist/. `pgrep -x electron` casaria
# outros Electrons do sistema; por isso checamos o cwd via /proc.
app_no_ar() {
  local pid
  for pid in $(/usr/bin/pgrep -x electron 2>/dev/null); do
    [ "$(readlink -f "/proc/$pid/cwd" 2>/dev/null)" = "$RAIZ/app" ] && return 0
  done
  return 1
}

# NOTIFICAÇÃO REMOVIDA (07/12/2026 — pedido do dono)
#   "as notificações do sistema operacional ainda estão funcionando, o que
#    não era pra acontecer"
#
#   Eu tinha removido os `notify-send` do `app/launch.sh` e dado o assunto por
#   encerrado — mas o ícone da ÁREA DE TRABALHO executa ESTE arquivo, que
#   avisava "Abrindo o app…" a cada clique. O `launch.sh` só é alcançado por
#   dentro deste script, então a notificação continuava aparecendo e a minha
#   correção anterior não tinha efeito visível nenhum.
#
#   LIÇÃO: procurar por `notify-send` em TODO o repositório, não só no arquivo
#   onde o sintoma parece nascer. O `.desktop` aponta para
#   `scripts/winbooklab.sh`, não para `app/launch.sh`.
#
#   `avisa()` continua existindo: o modo `--stack` o usa para o aviso de erro
#   do `start.sh` (caminho anômalo, que vale notificar). O caminho NORMAL —
#   abrir o app — agora é silencioso.
if app_no_ar; then
  exit 0   # já no ar (ou acabou de abrir por outro launcher): não mexe
fi

# `launch.sh` faz `exec electron` em segundo plano e RETORNA; o Electron segue
# como filho desta shell, então aqui esperamos ele terminar.
( cd "$RAIZ/app" && ./launch.sh ) >>"$LOG" 2>&1

espera_app() {
  while app_no_ar; do sleep 5; done
}
espera_app
exit 0