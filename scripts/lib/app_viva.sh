#!/usr/bin/env bash
# "O app está no ar?" numa definição só, usada por winbooklab.sh e stop.sh.
#
# O binário é sempre <raiz>/node_modules/electron/dist/electron, mas o argv
# varia com a forma do launch. O que é estável é o `comm` (electron) e o fato de
# o processo principal não ter --type= (zygote/gpu/renderer têm).
#
# A versão anterior checava `pgrep -x electron`: o .bin/electron é wrapper de
# node, então o comm nunca é "electron" na primeira checagem e o lançador
# concluía "já está aberto" e saía sem abrir nada.

WBL_BIN="node_modules/electron/dist/electron"

# Uso: app_viva <raiz_projeto>  -> 0 = app principal no ar
app_viva() {
  local raiz="$1" pid cmd
  for pid in $(pgrep -f -- "$WBL_BIN" 2>/dev/null); do
    [ "$(cat "/proc/$pid/comm" 2>/dev/null)" = electron ] || continue
    cmd="$(tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null)"
    case "$cmd" in
      *"--type="*) continue ;;
    esac
    return 0
  done
  return 1
}

# Uso: fecha_app <raiz_projeto>  ->  0 = sinal enviado ao app principal
# Fecha pelo sinal: SIGTERM no processo principal (que tem o handler de
# fechamento). Não use wmctrl: no XWayland desta sessão não há WM_CLOSE.
fecha_app() {
  local raiz="$1" pid cmd
  for pid in $(pgrep -f -- "$WBL_BIN" 2>/dev/null); do
    [ "$(cat "/proc/$pid/comm" 2>/dev/null)" = electron ] || continue
    cmd="$(tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null)"
    case "$cmd" in
      *"--type="*) continue ;;
    esac
    kill -TERM "$pid" 2>/dev/null && return 0
  done
  return 1
}
