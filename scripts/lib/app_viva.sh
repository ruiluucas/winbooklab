#!/usr/bin/env bash
# O app está no ar? O comm estável é `electron`; o principal não tem --type=
# (zygote/gpu/renderer têm). `pgrep -x electron` não serve: .bin/electron é
# wrapper de node.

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
