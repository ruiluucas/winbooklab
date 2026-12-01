#!/usr/bin/env bash
# Abre o winbooklab: label do KDE + stack Docker + app Electron.
#
# POR QUE UM WRAPPER E NÃO SÓ O start.sh NO .desktop
#   O core leva ~30 s para o MT5 ficar healthy. Se o .desktop rodasse o
#   start.sh direto, o ícone ficaria "girando" sem nenhum retorno visível e o
#   operador não saberia se subiu ou se travou. Aqui abre um Konsole mostrando
#   o log ao vivo — o mesmo que rodar no terminal, com um clique.
#
# Uso: winbooklab.sh [--no-app]   (repassa para scripts/start.sh)
set -uo pipefail

RAIZ="/home/rui/Projetos/winbooklab"
LOG="$RAIZ/logs/launcher-$(date +%Y%m%d).log"
mkdir -p "$RAIZ/logs"

if [ ! -x "$RAIZ/scripts/start.sh" ]; then
  konsole -e bash -c "echo 'start.sh nao encontrado em $RAIZ'; read -r -p 'ENTER para fechar'; exit 1"
  exit 1
fi

# O Konsole fica aberto no fim (`exec bash`) para o operador ler o resultado:
# um erro de stack que some da tela é a mesma coisa que não ter erro.
exec konsole --title "winbooklab" -e bash -c "
  cd '$RAIZ'
  echo '=== winbooklab ==='
  echo 'subindo mt5 + db + core ...'
  ./scripts/start.sh $* 2>&1 | tee -a '$LOG'
  echo
  echo '--- log: $LOG'
  echo '--- ENTER para fechar (o stack continua rodando)'
  read -r _
"
