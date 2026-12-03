#!/usr/bin/env bash
# Segura a SUSPENSÃO e a TELA enquanto a coleta está de pé.
#
# POR QUE (03/12/2026 — 3.870 s perdidos no pregão)
#   O coletor roda no container, mas o HOST é que suspende. Quando o
#   computador entra em suspend, o container congela junto: a ponte no Wine
#   some, o laço trava, e a fita fica com um buraco que nenhum código dentro
#   do container pode evitar.
#
#   Medido: 12:03:00 -> 13:07:30 sem um único tick, 3.864 s de laço sem
#   batimento. Nenhum ajuste no cliente resolve — o processo estava pausado,
#   não lento.
#
# O QUE ESTE SCRIPT FAZ
#   `systemd-inhibit` com `sleep` e `idle`, no modo `block`:
#       sleep  -> suspensão e hibernação
#       idle   -> o que o KDE usa para a tela
#   `handle-lid-switch` NÃO é inibido: fechar a tampa deve continuar
#   funcionando como desligamento deliberado do usuário.
#
#   Também entra em `sleep:idle` o "ver a tela do monitor" — sem isso, o KDE
#   desliga o monitor e o PC segue acordado, que é o comportamento desejado.
#
# COMO SAI
#   `stop.sh` marca o arquivo de parada e o inibidor sai em até 5 s. Um
#   `pkill -f systemd-inhibit` NÃO serve: derrubaria a inibição de outros
#   programas (NetworkManager, UPower) junto.
set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$DIR")"
MARCA_PARADA="${ROOT}/.run/inibidor.parar"
mkdir -p "${ROOT}/.run"

rm -f "$MARCA_PARADA"

# O inibidor fica no mesmo processo do `systemd-inhibit`: ele segura o lock
# enquanto o comando abaixo rodar, e solta quando ele morrer.
systemd-inhibit \
    --what=sleep:idle \
    --who="winbooklab-coleta" \
    --why="Coleta de mercado ao vivo — suspender corrompe a fita" \
    --mode=block \
    bash -c '
        while [ ! -e "'"$MARCA_PARADA"'" ]; do sleep 5; done
    '
