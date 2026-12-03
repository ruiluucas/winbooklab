#!/usr/bin/env bash
# start_server.sh — a ponte RPyC do winbooklab, no lugar do mt5server.exe.
#
# POR QUE ESTE ARQUIVO EXISTE (01/12/2026)
#   abrir_mt5.py e o .env apontam para ~/Projetos/mt5-bridge/start_server.sh,
#   que NAO existe nesta maquina — nunca foi versionado com o repositorio. O
#   mt5server.exe (equivalente PyInstaller de bridge/server.py) tambem nao esta
#   em lugar nenhum: nem no prefixo Wine, nem no repo.
#
#   Resultado medido: abrir_ponte() fazia Popen de caminho inexistente, esperava
#   30 s e dizia "ponte nao subiu"; e o core, em network_mode: host, tomava
#   Connection refused em 127.0.0.1:18812 porque nada escutava no host.
#
#   Aqui a ponte sobe com o Python embeddable do Wine (~/.local/share/mt5/winpy,
#   que ja tem rpyc 6.0.2 e MetaTrader5 com o patch de IPC) rodando o
#   bridge/server.py do repo — o servico RESTRITO, sem eval/execute remoto.
#
# USO
#   scripts/start_server.sh [PORTA]     # default 18812
#   scripts/start_server.sh --status
#
# O MT5 precisa estar ABERTO: o initialize() conversa com o terminal.
#
# BIND EM LOOPBACK (03/12/2026 — achado de segurança)
#   Antes: `--host 0.0.0.0`. A ponte é RPyC com pickle e não tem autenticação
#   própria; escutando em TODAS as interfaces, qualquer máquina da rede local
#   alcançava o terminal logado. `ss -lntp` mostrava `0.0.0.0:18812`.
#
#   O core roda em `network_mode: host` e alcança `127.0.0.1:18812` direto
#   (medido de dentro do container: 35 ms). Loopback basta.
#
#   Override por `WBL_PONTE_BIND` para quem precisar expor de propósito —
#   nesse caso, ciente de que a ponte fica aberta sem autenticação.
set -uo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WINPY="${MT5_WINPY:-$HOME/.local/share/mt5/winpy}"
PREFIXO="${WINEPREFIX:-$HOME/.local/share/mt5/wineprefix}"
SERVIDOR="$RAIZ/bridge/server.py"
LOG="$RAIZ/logs/ponte.log"
PORTA="${1:-18812}"
#: Onde a ponte escuta. 127.0.0.1 é o padrão desde 03/12/2026: o core é
#: `network_mode: host` e fala por loopback. `WBL_PONTE_BIND=0.0.0.0` reabre
#: para a rede — decisão explícita, não default.
BIND="${WBL_PONTE_BIND:-127.0.0.1}"
mkdir -p "$RAIZ/logs"

if [ "$PORTA" = "--status" ]; then
  if ss -ltn 2>/dev/null | grep -q ":18812 "; then echo "ponte: ativa (:18812)"; else echo "ponte: parada"; fi
  exit 0
fi

if ss -ltn 2>/dev/null | grep -q ":${PORTA} "; then
  echo "ponte ja ativa em ${BIND}:${PORTA}"
  exit 0
fi

[ -f "$SERVIDOR" ] || { echo "ERRO: $SERVIDOR nao existe" >&2; exit 1; }
[ -f "$WINPY/python.exe" ] || { echo "ERRO: python do Wine ausente em $WINPY" >&2; exit 1; }

# Z: e o "/" do host dentro do prefixo; wine fala caminho Windows.
para_windows() { printf 'Z:%s' "$(printf '%s' "$1" | tr '/' '\\\\')"; }
SERVER_WIN="$(para_windows "$SERVIDOR")"
WINPY_WIN="$(para_windows "$WINPY")"

export WINEPREFIX="$PREFIXO"
export WINEDEBUG="${WBL_WINEDEBUG:--all}"
export WINEDLLOVERRIDES="mscoree,mshtml="
export DISPLAY="${DISPLAY:-:0}"
XAUTH="$(ls -t /run/user/$(id -u)/xauth_* 2>/dev/null | head -1)"
[ -n "${XAUTH:-}" ] && export XAUTHORITY="${XAUTHORITY:-$XAUTH}"

# -m em vez de exec(open(...)): o server.py tem guarda __main__ e usa argparse;
# exec() com sys.argv mexido funcionava mas escondia traceback com nome de
# arquivo "<string>", o que custava tempo ao depurar.
setsid nohup wine "$WINPY/python.exe" "$SERVER_WIN" -p "$PORTA" --host "$BIND" \
  >>"$LOG" 2>&1 </dev/null &

for _ in $(seq 1 40); do
  if ss -ltn 2>/dev/null | grep -q ":${PORTA} "; then
    echo "ponte ativa em ${BIND}:${PORTA} (log: $LOG)"
    exit 0
  fi
  sleep 0.5
done

echo "ERRO: ponte nao abriu :${PORTA} em 20s — veja $LOG" >&2
tail -5 "$LOG" >&2
exit 1
