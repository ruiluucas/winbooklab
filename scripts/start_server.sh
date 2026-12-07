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

# PYTHON DESTA MÁQUINA (antes do --status: até o relatório usa o gate agora)
#   `.venv-audit` é o venv do repo; `python3` é o fallback. O `|| true` do
#   original escondia o caso "venv quebrado" e o gate nunca rodava.
PYTHON_GUARDA="$RAIZ/.venv-audit/bin/python"
[ -x "$PYTHON_GUARDA" ] || PYTHON_GUARDA="python3"
GATE=(-m winbookcore.mt5_unico)          # exige PYTHONPATH=core/python
export PYTHONPATH="$RAIZ/core/python${PYTHONPATH:+:$PYTHONPATH}"

if [ "$PORTA" = "--status" ]; then
  if ss -ltn 2>/dev/null | rg -q ':18812 '; then echo "ponte: ativa (:18812)"; else echo "ponte: parada"; fi
  exit 0
fi

# DOIS DONOS DO LOCK SÃO, NO FIM, UM SÓ DONO (07/12/2026)
#   Reescrito no dia do incidente. O que estava aqui era:
#
#       ss -ltn | rg ":${PORTA} " && exit 0      # check-then-act SEM lock
#       exec 9>...ponte.lock ; flock -w 120 9     # e um flock só desta script
#       ...só então Popen da ponte
#
#   Duas falhas provadas:
#     1. a checagem ficava FORA do lock — as 8 chamadas de 07/12 passaram
#        pela checagem antes de qualquer uma abrir a porta (Wine: 5-15 s) e
#        as 8 subiram. Foi assim que ficaram 7 `terminal64.exe`;
#     2. o lock era LOCAL a esta script. `start.sh` chama `abrir_mt5 subir`
#        (que não pegava lock nenhum) e o app chama esta script direto — o
#        lock não via nem o pai nem o irmão.
#
#   Agora a porta NÃO é checada aqui. Quem checa e decide é
#   `winbookcore.mt5_unico.ponte_viva`, DENTRO do lock único
#   (`mt5_unico.regiao_exclusiva`). Esta script só executa o lançamento
#   depois de o gate já ter decidido, e todo mundo que quer uma ponte passa
#   pelo mesmo gate. Manter um `flock` aqui também seria um SEGUNDO lock
#   sobre o mesmo arquivo: dois donos, uma espera que ninguém solta.
#
# FD HERDADO = JÁ TEMOS O LOCK, NÃO PEGAR DE NOVO
#   `abrir_mt5._lancar_ponte` e `stack.js` lançam esta script com o fd 9
#   aberto, apontando para o arquivo de lock. `flock` é por open file
#   description: herdar o fd herda a posse, mas abrir de novo (`exec 9>...`)
#   cria OUTRO dono e o `flock` da filha espera o pai para sempre — o pai
#   espera a filha e a filha espera o pai. É esse deadlock que o `timeout
#   124` de `teste_corrida_ponte.sh` registrou. Por isso a script PERGUNTA
#   ao gate se já existe fd herdado e nunca abre o arquivo por conta própria.
# LOCK NA MÃO é a única forma de esta script existir (07/12/2026).
#   Chamá-la direto — “aa, é só o script que abre a ponte” — passaria por
#   FORA do único ponto de decisão e recriaria a corrida com outro nome.
#   Falhar com a receita é melhor que subir uma ponte a mais.
#   A ORDEM IMPORTA: a recusa vem ANTES de qualquer `if [ -f ... ]`. Na
#   versão anterior o teste do python.exe do Wine vinha antes e chamar esta
#   script direto num host sem prefixo morria com "python do Wine ausente" —
#   o operador ia depurar Wine em vez da porta de entrada.
LOCK_SEGURADO=0
if "$PYTHON_GUARDA" "${GATE[@]}" lock-segurado >/dev/null 2>&1; then
  LOCK_SEGURADO=1
fi
if [ "$LOCK_SEGURADO" = 0 ]; then
  echo "ERRO: start_server.sh agora so nasce pelo gate; rode:" >&2
  echo "      PYTHONPATH=$RAIZ/core/python python -m winbookcore.mt5_unico" >&2
  echo "      ou scripts/start.sh" >&2
  exit 2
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
#
# `exec` (07/12/2026): antes era `setsid nohup wine ... &` seguido de um loop
# que esperava a porta e a script mudava de dono a cada chamada. Agora o
# processo desta script É a ponte: `exec` não recria processo (não herda fd
# de novo, não perde o lock herdado) e `wine` passa a segurar o mesmo fd. A
# ponte fica viva enquanto o Wine estiver, e o pai que espera vê a porta
# abrir — a ordem “lock -> espera -> decide” é exatamente a que o incidente
# provou faltar.
# FECHA O FD DO LOCK ANTES DO `wine` (07/12/2026 — deadlock MEDIDO)
#
#   O `exec` mantinha o fd 3 do flock aberto no processo do Wine. O Wine
#   REPLICA esse fd para os processos de sistema dele (`services.exe`,
#   `winedevice.exe`, `plugplay.exe`, `svchost.exe`), que são PERMANENTES.
#
#   Resultado medido: o flock ficava ocupado para sempre por processos que
#   nada têm a ver com a ponte, e toda subida seguinte travava:
#
#       $ ls /proc/*/fd | grep ponte.lock
#       205569 -> services.exe
#       205572 -> winedevice.exe
#       205581 -> plugplay.exe
#       ...
#       LOCK OCUPADO: BlockingIOError
#
#   A ponte não subia mais, nem depois de matar os `python.exe`. Só um
#   reboot — ou matar o wineserver inteiro — soltava.
#
#   O lock é do SCRIPT, não do Wine: o que precisa ser exclusivo é a decisão
#   "quem sobe a ponte", e ela já foi tomada antes do exec. A partir daqui o
#   Wine não é mais dono de nada deste lock.
exec 9>&- 2>/dev/null || true

exec setsid wine "$WINPY/python.exe" "$SERVER_WIN" -p "$PORTA" --host "$BIND" \
  >>"$LOG" 2>&1 </dev/null